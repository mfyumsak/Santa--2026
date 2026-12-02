"""Soy (lineage) havuzu: en iyi programla AYNI uzunlukta, değer kümesi farklı, geçerli alternatif programlar.
suyongan notları (125,303, 2026-11-30): yürüyüşü eşit uzunluktaki alternatiften yeniden başlatmak ilk koşuda %4,2 kazanıyor.
Kullanım: python3 -I lin_pool.py puzzles.csv best.csv out.csv [önceki_havuz.csv] kaynak1.csv kaynak2.csv ...
Kaynaklarda id sütunu "pid" ya da "pid@ek" olabilir. Bulmaca başına en fazla MAXK alternatif tutulur."""
import csv, json, sys, os
sys.path.insert(0, "/mnt/project-files/santa2026")
from validate import run
csv.field_size_limit(1 << 30)
MAXK = int(os.environ.get("MAXK", "12"))
P = {r["id"]: r for r in csv.DictReader(open(sys.argv[1]))}
B = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(sys.argv[2]))}

def values(p, prog):
    st = json.loads(p["starting_values"]); reg = list(st) + [None] * (48 - len(st)); out = set()
    for op, a, b, d in prog:
        x, y = reg[a], reg[b]
        v = x + y if op == "+" else x - y if op == "-" else x * y if op == "*" else x // y
        reg[d] = v; out.add(v)
    return frozenset(out)

sig = {k: {values(P[k], B[k])} for k in P}
pool = {k: [] for k in P}; n_in = 0
for f in sys.argv[4:]:
    try: rd = csv.DictReader(open(f, errors="replace"))
    except Exception: continue
    if not rd.fieldnames or "id" not in rd.fieldnames or "program" not in rd.fieldnames: continue
    for r in rd:
        k = (r["id"] or "").split("@")[0]
        if k not in P or len(pool[k]) >= MAXK: continue
        try: prog = json.loads(r["program"])
        except Exception: continue
        if not isinstance(prog, list) or len(prog) != len(B[k]): continue
        n_in += 1
        p = P[k]
        try:
            if not run(prog, json.loads(p["starting_values"]), json.loads(p["targets"]), int(p["value_limit"]))[0]: continue
            s = values(p, prog)
        except Exception: continue
        if s in sig[k]: continue
        sig[k].add(s); pool[k].append(prog)
with open(sys.argv[3], "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["id", "program"])
    for k in sorted(pool):
        for i, prog in enumerate(pool[k]): w.writerow([f"{k}@L{i}", json.dumps(prog, separators=(",", ":"))])
print("candidates", n_in, "alternatives", sum(map(len, pool.values())), "puzzles", sum(1 for v in pool.values() if v))
