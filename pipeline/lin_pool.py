"""Soy (lineage) havuzu: en iyi programla AYNI uzunlukta, değer kümesi farklı, geçerli alternatif programlar.
suyongan notları (125,303, 2026-11-30): yürüyüşü eşit uzunluktaki alternatiften yeniden başlatmak ilk koşuda %4,2 kazanıyor.
Kullanım: python3 -I lin_pool.py puzzles.csv best.csv out.csv [önceki_havuz.csv] kaynak1.csv kaynak2.csv ...
Kaynaklarda id sütunu "pid" ya da "pid@ek" olabilir. Bulmaca başına en fazla MAXK alternatif tutulur.
2026-12-02: ikinci soy turu (çoğu daha önce yürünmüş alternatif + kendi yürüyüş uç noktaları) 4.427 yürüyüşte 0 buldu,
ilk tur (taze, başkalarının soyundan gelen alternatifler) 3.524'te 6. Bu yüzden: WALKED dosyasındaki (daha önce yürünmüş)
programlar atlanır; adı "linv" içeren kaynaklardan (kendi uç noktalarımız) bulmaca başına en fazla MAXV alınır."""
import csv, json, sys, os, hashlib
sys.path.insert(0, "/mnt/project-files/santa2026")
from validate import run
csv.field_size_limit(1 << 30)
MAXK = int(os.environ.get("MAXK", "12")); MAXV = int(os.environ.get("MAXV", "3"))
def h(prog): return hashlib.md5(json.dumps(prog, separators=(",", ":")).encode()).hexdigest()[:16]
WALKED = set(open(os.environ["WALKED"]).read().split()) if os.environ.get("WALKED") and os.path.exists(os.environ["WALKED"]) else set()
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
pool = {k: [] for k in P}; n_in = 0; n_walked = 0; nv = {}
for f in sys.argv[4:]:
    own = "linv" in os.path.basename(f)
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
        if h(prog) in WALKED: n_walked += 1; continue
        if own:
            if nv.get(k, 0) >= MAXV: continue
            nv[k] = nv.get(k, 0) + 1
        sig[k].add(s); pool[k].append(prog)
with open(sys.argv[3], "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["id", "program"])
    for k in sorted(pool):
        for i, prog in enumerate(pool[k]): w.writerow([f"{k}@L{i}", json.dumps(prog, separators=(",", ":"))])
print("walked skipped", n_walked, "candidates", n_in, "alternatives", sum(map(len, pool.values())), "puzzles", sum(1 for v in pool.values() if v))
