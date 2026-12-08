"""Hedefi üreten son komutun biçimi: işlem, işlenen türleri (başlangıç/hedef/paylaşılan/özel ara), büyüklük oranları."""
import csv, json, sys, math
from collections import Counter
csv.field_size_limit(1 << 30)
P = {r["id"]: r for r in csv.DictReader(open("/mnt/project-files/santa2026/data/puzzles.csv"))}
progs = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(sys.argv[1]))}
ids = sorted(progs)
F = Counter(); K = Counter(); R = Counter(); M = Counter(); D = Counter(); TL = Counter()
for pid in ids:
    p = P[pid]; st = json.loads(p["starting_values"]); T = set(json.loads(p["targets"])) - set(st)
    prog = progs[pid]; reg = [None]*48; node = [None]*48
    for i, v in enumerate(st): reg[i] = v
    vals = []; deps = []; first = {}
    for n, (o, a, b, d) in enumerate(prog):
        x, y = reg[a], reg[b]; r = {"+": x+y, "-": x-y, "*": x*y, "/": x//y if y else 0}[o]
        deps.append((node[a], node[b], x, y, o)); vals.append(r); reg[d] = r; node[d] = n; first.setdefault(r, n)
    tins = {first[t]: t for t in T}
    cnt = Counter()
    memo = {}
    def cone(n):
        if n in memo: return memo[n]
        s = {n}; a, b = deps[n][0], deps[n][1]
        if a is not None: s |= cone(a)
        if b is not None: s |= cone(b)
        memo[n] = s; return s
    sys.setrecursionlimit(100000)
    for t in tins:
        for n in cone(t): cnt[n] += 1
    def kind(nd):
        if nd is None: return "S"
        if nd in tins: return "T"
        return "P" if cnt[nd] >= 2 else "O"
    for n, t in tins.items():
        a, b, x, y, o = deps[n]
        F[o] += 1; K[(o, "".join(sorted(kind(a) + kind(b))))] += 1
        TL[int(math.log10(t))] += 1
        if o in "+-":
            sm = min(abs(x), abs(y)); R[math.floor(math.log10(max(sm, 1)) - math.log10(t))] += 1
        elif o == "*":
            M[int(math.log10(min(x, y)))] += 1
        else:
            D[int(math.log10(y))] += 1
tot = sum(F.values())
print("hedef son işlemi:", {o: f"{100*c/tot:.0f}%" for o, c in F.most_common()})
print("işlenen türleri (S başlangıç, T hedef, P paylaşılan, O özel):")
for (o, k), c in K.most_common(14): print(f"   {o} {k}: {100*c/tot:.1f}%")
tr = sum(R.values()); print("+/- : küçük işlenen / hedef, log10 tabanı:", [(k, f"{100*v/tr:.0f}%") for k, v in sorted(R.items())])
print("* : küçük çarpanın log10:", sorted(M.items()))
print("/ : bölenin log10:", sorted(D.items()))
print("hedef büyüklüğü log10:", sorted(TL.items()))
