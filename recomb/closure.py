"""Çift kapanışı: arşivdeki (ve başlangıçtaki) değerlerden x op y = arşivdeki başka bir değer olan TÜM kenarları ekle.
Kullanım: python -I closure.py puzzles.csv in.jsonl out.jsonl"""
import sys, csv, json
csv.field_size_limit(1 << 30)
pz, inf, outf = sys.argv[1:4]
P = {r["id"]: r for r in csv.DictReader(open(pz))}
tot0 = tot1 = 0
with open(outf, "w") as o:
    for line in open(inf):
        R = json.loads(line); k = R["k"]; p = P[k]
        st = json.loads(p["starting_values"]); L = int(p["value_limit"])
        E = set(tuple(e) for e in R["edges"]); tot0 += len(E)
        vals = set(st)
        for op, a, b, r in E: vals.update((a, b, r))
        S = set(vals); Vl = sorted(vals)
        for i, x in enumerate(Vl):
            for y in Vl[i:]:
                s = x + y
                if s in S: E.add(("+", x, y, s))
                if x * y <= L and x * y in S: E.add(("*", x, y, x * y))
                if y - x > 0 and (y - x) in S: E.add(("-", y, x, y - x))
                if x != y and y % x == 0 and (y // x) in S: E.add(("/", y, x, y // x))
        R["edges"] = sorted(E); tot1 += len(E)
        o.write(json.dumps(R, separators=(",", ":")) + "\n")
print("edges", tot0, "->", tot1)
