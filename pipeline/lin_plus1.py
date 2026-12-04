"""TPU A/B deneyi için B başlangıçları: en iyi programdan BİR komut uzun, geçerli, ara değer kümesi en iyi programınkinden
(ve birbirinden) en farklı programlar (furkan'ın 2026-12-04 önerisi). Bulmaca başına en fazla K (varsayılan 3), uzak-ilk seçim.
Kullanım: python3 -I lin_plus1.py puzzles.csv best.csv out.csv kaynak1.csv ...  (WALKED env: daha önce verilmişlerin hash listesi)"""
import csv, json, sys, os, hashlib
sys.path.insert(0, "/mnt/project-files/santa2026")
from validate import run
csv.field_size_limit(1 << 30)
K = int(os.environ.get("K", "3"))
WALKED = set(open(os.environ["WALKED"]).read().split()) if os.environ.get("WALKED") and os.path.exists(os.environ["WALKED"]) else set()
def h(prog): return hashlib.md5(json.dumps(prog, separators=(",", ":")).encode()).hexdigest()[:16]
P = {r["id"]: r for r in csv.DictReader(open(sys.argv[1]))}
B = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(sys.argv[2]))}
def values(p, prog):
    st = json.loads(p["starting_values"]); reg = list(st) + [None] * (48 - len(st)); out = set()
    for op, a, b, d in prog:
        x, y = reg[a], reg[b]
        v = x + y if op == "+" else x - y if op == "-" else x * y if op == "*" else x // y
        reg[d] = v; out.add(v)
    return frozenset(out)
BV = {k: values(P[k], B[k]) for k in P}
cand = {k: {} for k in P}; seen = set(); nin = 0
for f in sys.argv[4:]:
    try: rd = csv.DictReader(open(f, errors="replace"))
    except Exception: continue
    if not rd.fieldnames or "id" not in rd.fieldnames or "program" not in rd.fieldnames: continue
    for r in rd:
        k = (r["id"] or "").split("@")[0]
        if k not in P: continue
        s = r["program"] or ""
        if s.count("[") - 1 != len(B[k]) + 1 or (k, s) in seen: continue
        seen.add((k, s))
        try: prog = json.loads(s)
        except Exception: continue
        if len(prog) != len(B[k]) + 1 or h(prog) in WALKED: continue
        p = P[k]
        try:
            if not run(prog, json.loads(p["starting_values"]), json.loads(p["targets"]), int(p["value_limit"]))[0]: continue
        except Exception: continue
        vs = values(p, prog)
        if vs == BV[k] or vs in cand[k]: continue
        cand[k][vs] = prog; nin += 1
def dist(a, b): return 1 - len(a & b) / max(1, len(a | b))
out = []
for k in sorted(P):
    chosen = [BV[k]]; pick = []
    pool = dict(cand[k])
    while pool and len(pick) < K:
        vs = max(pool, key=lambda v: min(dist(v, c) for c in chosen))
        pick.append(pool.pop(vs)); chosen.append(vs)
    out += [(f"{k}@p{i}", q) for i, q in enumerate(pick)]
with open(sys.argv[3], "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["id", "program"])
    for i, q in out: w.writerow([i, json.dumps(q, separators=(",", ":"))])
print("plus1 candidates", nin, "chosen", len(out), "puzzles", len({i.split('@')[0] for i, _ in out}))
