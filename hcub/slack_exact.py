"""Açık sınırda hedef tamamlama boşluğu: paylaşılan havuz sabit, her hedefin özel komutları atılıp
en az kaç komutla yeniden kurulabildiği kesin olarak (3 komuta kadar, ortada buluşma) aranır.
Yazmaç ve sıra kısıtı yok sayılır (iyimser sınır). Kullanım: python3 slack_exact.py best.csv [ids]"""
import csv, json, sys
from collections import Counter
csv.field_size_limit(1 << 30)
P = {r["id"]: r for r in csv.DictReader(open("/mnt/project-files/santa2026/data/puzzles.csv"))}
progs = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(sys.argv[1]))}
ids = sys.argv[2].split(",") if len(sys.argv) > 2 else sorted(P)[25::50]

def ops(x, y, lim):
    out = []
    for r in (x + y, x - y, y - x, x * y):
        if 0 < r <= lim: out.append(r)
    if y and x % y == 0 and 0 < x // y <= lim: out.append(x // y)
    if x and y % x == 0 and 0 < y // x <= lim: out.append(y // x)
    return out

def inv(t, c, lim):
    """t = z op c  ya da  t = c op z olacak z adayları."""
    z = {t - c, t + c, c - t}
    if c and t % 1 == 0: z.add(t * c)
    if c and t % c == 0: z.add(t // c)
    if t and c % t == 0: z.add(c // t)
    return {v for v in z if 0 < v <= lim}

tot_cur = tot_new = 0; hist = Counter()
for pid in ids:
    p = P[pid]; st = json.loads(p["starting_values"]); T = set(json.loads(p["targets"])) - set(st); lim = int(p["value_limit"])
    prog = progs[pid]; reg = [None] * 48; node = [None] * 48; deps = []; vals = []; first = {}
    for i, v in enumerate(st): reg[i] = v
    for n, (o, a, b, d) in enumerate(prog):
        x, y = reg[a], reg[b]; r = {"+": x + y, "-": x - y, "*": x * y, "/": x // y if y else 0}[o]
        deps.append((node[a], node[b])); vals.append(r); reg[d] = r; node[d] = n; first.setdefault(r, n)
    tins = {first[t]: t for t in T}
    memo = {}
    def cone(n):
        if n in memo: return memo[n]
        s = {n}
        for x in deps[n]:
            if x is not None: s |= cone(x)
        memo[n] = s; return s
    sys.setrecursionlimit(100000)
    cnt = Counter()
    for t in tins:
        for n in cone(t): cnt[n] += 1
    pool = set(st) | {vals[n] for n in range(len(prog)) if n not in tins and cnt[n] >= 2}
    own = Counter()
    for n in range(len(prog)):
        if n not in tins and cnt[n] == 1:
            own[next(t for t in tins if n in cone(t))] += 1
    shared_ins = sum(1 for n in range(len(prog)) if n not in tins and cnt[n] >= 2)
    for n, t in tins.items():
        cur = 1 + own[n]
        avail = (pool | set(T)) - {t}
        A = list(avail)
        # 1 komut
        S1 = set()
        for i, x in enumerate(A):
            for y in A[i:]:
                S1.update(ops(x, y, lim))
        if t in S1: best = 1
        else:
            best = None
            for c in A:   # 2 komut: t = z op c, z ∈ S1
                if inv(t, c, lim) & S1: best = 2; break
            if best is None and cur > 3:
                for z in S1:   # 3 komut, iki bağımsız çift: t = z op w, z, w ∈ S1
                    if inv(t, z, lim) & S1: best = 3; break
                if best is None:   # 3 komut, zincir: t = (z op c) op d, z ∈ S1
                    for d in A:
                        for w in inv(t, d, lim):
                            if any(inv(w, c, lim) & S1 for c in A): best = 3; break
                        if best: break
            best = best or cur
        best = min(best, cur)
        hist[(cur, best)] += 1; tot_cur += cur; tot_new += best
    print(pid, "len", len(prog), "shared", shared_ins, "targets", len(tins), "cum cur", tot_cur, "cum exact", tot_new, flush=True)
print("toplam hedef komutu: şimdiki", tot_cur, "kesin en az", tot_new, "boşluk", tot_cur - tot_new)
print("(şimdiki, kesin) dağılımı:", sorted(hist.items()))
