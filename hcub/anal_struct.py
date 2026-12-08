"""Program yapısı çözümlemesi: açık sınır (submission_best) ile Hcub programlarını karşılaştırır.
Kullanım: python3 anal_struct.py best.csv [other.csv] [ids_csv_or_all]"""
import csv, json, sys
from collections import Counter, defaultdict
csv.field_size_limit(1 << 30)
P = {r["id"]: r for r in csv.DictReader(open("/mnt/project-files/santa2026/data/puzzles.csv"))}

def analyse(pid, prog):
    p = P[pid]; st = json.loads(p["starting_values"]); T = set(json.loads(p["targets"])) - set(st)
    reg = [None] * 48; node = [None] * 48   # node: hangi komutun ürettiği (None = başlangıç)
    for i, v in enumerate(st): reg[i] = v
    first = {}            # değer -> ilk üreten komut no
    deps = []             # komut -> (sol komut, sağ komut) ya da None
    vals = []
    ops = Counter()
    for n, (o, a, b, d) in enumerate(prog):
        x, y = reg[a], reg[b]
        r = {"+": x + y, "-": x - y, "*": x * y, "/": x // y if y else 0}[o]
        deps.append((node[a], node[b])); vals.append(r); ops[o] += 1
        reg[d] = r; node[d] = n
        first.setdefault(r, n)
    L = len(prog)
    tgt_ins = {first[t] for t in T if t in first}
    # kullanım sayıları ve hedef konileri
    uses = Counter()
    for a, b in deps:
        for x in (a, b):
            if x is not None: uses[x] += 1
    cone_of = {}
    def cone(n):
        if n in cone_of: return cone_of[n]
        s = {n}; a, b = deps[n]
        if a is not None: s |= cone(a)
        if b is not None: s |= cone(b)
        cone_of[n] = frozenset(s); return cone_of[n]
    sys.setrecursionlimit(100000)
    cnt = Counter()       # komut -> kaç hedefin konisinde
    for t in tgt_ins:
        for n in cone(t): cnt[n] += 1
    inter = [n for n in range(L) if n not in tgt_ins]
    shared = sum(1 for n in inter if cnt[n] >= 2)
    excl = sum(1 for n in inter if cnt[n] == 1)
    dead = sum(1 for n in inter if cnt[n] == 0)
    tgt_used = sum(1 for n in tgt_ins if uses[n] > 0)   # hedef başka bir hesaba girdi mi
    # hedefin özel (yalnız ona ait) ara komut sayısı dağılımı
    own = Counter()
    for n in inter:
        if cnt[n] == 1:
            t = next(t for t in tgt_ins if n in cone(t)); own[t] += 1
    own_hist = Counter(own.get(t, 0) for t in tgt_ins)
    return dict(L=L, T=len(T), inter=len(inter), shared=shared, excl=excl, dead=dead, tgt_used=tgt_used,
                ops=ops, own_hist=own_hist, mean_cnt=sum(cnt[n] for n in inter) / max(1, len(inter)))

def summary(name, progs, ids):
    agg = Counter(); ops = Counter(); oh = Counter(); mc = 0
    for k in ids:
        a = analyse(k, progs[k])
        for f in ("L", "T", "inter", "shared", "excl", "dead", "tgt_used"): agg[f] += a[f]
        ops += a["ops"]; oh += a["own_hist"]; mc += a["mean_cnt"]
    T = agg["T"]
    print(f"[{name}] n={len(ids)} L={agg['L']} hedef={T} komut/hedef={agg['L']/T:.2f} | ara={agg['inter']} "
          f"(paylaşılan {agg['shared']} = {agg['shared']/T:.2f}/hedef, özel {agg['excl']} = {agg['excl']/T:.2f}/hedef, ölü {agg['dead']}) "
          f"| başka hesaba giren hedef {agg['tgt_used']} ({100*agg['tgt_used']/T:.0f}%) | ara başına ort. hedef sayısı {mc/len(ids):.1f}")
    tot = sum(ops.values()); print("   işlemler:", {o: f"{100*c/tot:.0f}%" for o, c in sorted(ops.items())})
    tt = sum(oh.values()); print("   hedef başına özel ara komut:", {k: f"{100*v/tt:.0f}%" for k, v in sorted(oh.items()) if k <= 8}, "| >8:", f"{100*sum(v for k,v in oh.items() if k>8)/tt:.0f}%")

if __name__ == "__main__":
    best = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(sys.argv[1]))}
    other = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(sys.argv[2]))} if len(sys.argv) > 2 and sys.argv[2] != "-" else None
    ids = sorted(other) if other else sorted(best)
    summary("sınır", best, ids)
    if other: summary("diğer", other, ids)
