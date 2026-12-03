"""Sığmayan SAVING satırları (fikir 4): apply_one'ın ürettiği tüm (rec2, sıra) adaylarını topla, taşmayı tavlamayla
en aza indir, sonra CP-SAT kesin zamanlayıcıyla (sched_exact) 48 register'da sıra ara.
Kullanım: python sav_exact.py puzzles.csv best.csv out.csv tl sav.txt..."""
import sys, csv, json, collections, random
sys.path.insert(0, '/home/user/santa--2026/cone'); sys.path.insert(0, '/home/user/santa--2026/recomb')
csv.field_size_limit(1 << 30)
import apply_sav as A
from sched_exact import exact, anneal_min
from validate import run
pz, bestf, outf, TL = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
P = {r["id"]: r for r in csv.DictReader(open(pz))}
best = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(bestf))}
S = collections.defaultdict(set)
for f in sys.argv[5:]:
    for l in open(f):
        w = l.split()
        if "SAVING" not in w: continue
        pid = w[0]
        if "@" in pid: continue          # yalnız mevcut programa ait olanlar
        S[pid].add((int(w[1]), tuple(map(int, w[w.index("new") + 1:]))))
def candidates(st, tg, L, rec, order, T, new):
    """apply_one'ın varyant üretimi; her (rec2, o) adayını döndür."""
    stset, tgset = set(st), set(tg)
    users = {}
    for r in order:
        op, a, b = rec[r]; users.setdefault(a, set()).add(r); users.setdefault(b, set()).add(r)
    idx = {v: i for i, v in enumerate(order)}
    if T not in rec: return []
    c = A.cone_of(T, rec, order, users, stset, tgset, idx)
    if len(new) + 1 >= len(c): return []
    d = A.desc_of(T, users)
    if any(v in d for v in new): return []
    kept = [v for v in order if v not in c]; base = (set(kept) | stset) - d
    last = {}
    for i, v in enumerate(order):
        if v in c: continue
        op, a, b = rec[v]; last[a] = i; last[b] = i
    pos = {v: idx[v] for v in kept}
    for v in stset: pos[v] = -1
    rng = random.Random(1); variants = []
    for mode in range(12):
        blk = {}; rem = [x for x in new if x not in base] + [T]
        while rem:
            prog = False
            for v in list(rem):
                D = A.derive_all(v, (base | set(blk)) - {T}, L)
                if not D: continue
                if mode == 0: r = min(D, key=lambda t: (max(pos.get(t[1], -1), pos.get(t[2], -1))))
                elif mode == 1: r = max(D, key=lambda t: (min(last.get(t[1], 10**9) if t[1] not in blk else 10**9, last.get(t[2], 10**9) if t[2] not in blk else 10**9)))
                else: r = rng.choice(D)
                blk[v] = r; rem.remove(v); prog = True
            if not prog: break
        if rem: continue
        if blk not in variants: variants.append(blk)
    out = []
    for blk in variants:
        rec2 = {v: rec[v] for v in kept}; rec2.update(blk)
        key = {v: idx[v] for v in kept}
        for j, v in enumerate(blk): key[v] = idx[T] - 0.5 + j * 1e-3
        o = A.topo(rec2, key)
        if o: out.append((rec2, o))
    return out
res = {}
for pid, savs in S.items():
    p = P[pid]; st = json.loads(p["starting_values"]); tg = json.loads(p["targets"]); L = int(p["value_limit"])
    rec, order, _ = A.dag(best[pid], st)
    cands = []
    for T, new in savs: cands += candidates(st, tg, L, rec, order, T, new)
    scored = []
    for i, (r2, o) in enumerate(cands):
        o2, ov = anneal_min(r2, o, st, 48, 6000, i)
        scored.append((ov, len(r2), i, r2, o2))
    scored.sort(key=lambda t: (t[0], t[1]))
    print(pid, "cur", len(best[pid]), "savs", len(savs), "cands", len(cands), "min overflow", [s[0] for s in scored[:6]], flush=True)
    for ov, n, i, r2, o2 in scored[:3]:
        if n >= len(best[pid]): continue
        prog, nm = exact(r2, st, tg, L, R=48, tl=TL, workers=2, hint=o2)
        print("  exact", n, "ov", ov, nm, len(prog) if prog else None, flush=True)
        if prog and len(prog) < len(best[pid]): res[pid] = prog; break
w = csv.writer(open(outf, "w", newline="")); w.writerow(["id", "program"])
for k in sorted(res): w.writerow([k, json.dumps(res[k], separators=(",", ":"))])
print("rescued", len(res))
