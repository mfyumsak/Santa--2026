"""TPU A/L/B deneyi için başlangıçlar (furkan'ın 2026-12-04 önerisi). Bulmaca başına en fazla K (varsayılan 3), uzak-ilk seçim:
  B (out.csv, argv[3]): en iyi programdan BİR komut uzun, geçerli, ara değer kümesi en iyi programınkinden (ve birbirinden) en farklı.
  L (OUT0 env): en iyiyle AYNI uzunlukta, aynı ölçüte göre en farklı alternatifler (yalnız TPU kerneli okur).
SEEN_OUT env: arşivde görülmüş eşit uzunluktaki değer kümelerinin özeti ("bulmaca hash" satırları); kernel "arşive ilk kez giren
eşit uzunlukta değer kümesi" sayısını buna göre sayar. Değer kümesi = programın hesapladığı değerlerin kümesi, hash = vs_hash().
Kullanım: python3 -I lin_plus1.py puzzles.csv best.csv out.csv kaynak1.csv ...
  (WALKED / WALKED0 env: B / L için daha önce verilmişlerin hash listesi; WALKED_VS / WALKED0_VS: "bulmaca vs_hash" satırları)"""
import csv, json, sys, os, hashlib
sys.path.insert(0, "/mnt/project-files/santa2026")
from validate import run
csv.field_size_limit(1 << 30)
K = int(os.environ.get("K", "3"))
def rd_walked(v): return set(open(os.environ[v]).read().split()) if os.environ.get(v) and os.path.exists(os.environ[v]) else set()
WALKED, WALKED0 = rd_walked("WALKED"), rd_walked("WALKED0")
def rd_vs(v):   # (bulmaca, değer kümesi) kimliğiyle yürünmüşler (tpu_unwalk.py yazar): program metni farklı olsa da aynı aday
    return {tuple(l.split()) for l in open(os.environ[v]) if len(l.split()) == 2} if os.environ.get(v) and os.path.exists(os.environ[v]) else set()
WVS, WVS0 = rd_vs("WALKED_VS"), rd_vs("WALKED0_VS"); nvs = {0: 0, 1: 0}
CPUW = rd_walked("LINW")   # CPU soyuna verilmişler (lin_walked.txt): kimliğe @c yazılır, ölçüm için (furkan 12-07: "önceki CPU ataması saptanamadı" = @p)
def h(prog): return hashlib.md5(json.dumps(prog, separators=(",", ":")).encode()).hexdigest()[:16]
def vs_hash(vs): return hashlib.md5(",".join(map(str, sorted(vs))).encode()).hexdigest()[:12]   # kernelde aynı tanım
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
cand = {1: {k: {} for k in P}, 0: {k: {} for k in P}}; seen = set(); nin = {0: 0, 1: 0}
SEEN = {k: {vs_hash(BV[k])} for k in P}
for f in sys.argv[4:]:
    try: rd = csv.DictReader(open(f, errors="replace"))
    except Exception: continue
    if not rd.fieldnames or "id" not in rd.fieldnames or "program" not in rd.fieldnames: continue
    for r in rd:
        k = (r["id"] or "").split("@")[0]
        if k not in P: continue
        s = r["program"] or ""
        ex = s.count("[") - 1 - len(B[k])
        if ex not in (0, 1) or (k, s) in seen: continue
        seen.add((k, s))
        try: prog = json.loads(s)
        except Exception: continue
        if len(prog) != len(B[k]) + ex: continue
        p = P[k]
        try:
            if not run(prog, json.loads(p["starting_values"]), json.loads(p["targets"]), int(p["value_limit"]))[0]: continue
        except Exception: continue
        vs = values(p, prog)
        if ex == 0: SEEN[k].add(vs_hash(vs))
        if h(prog) in (WALKED if ex else WALKED0): continue
        if (k, vs_hash(vs)) in (WVS0 if ex == 0 else WVS): nvs[ex] += 1; continue
        if vs == BV[k] or vs in cand[ex][k]: continue
        cand[ex][k][vs] = prog; nin[ex] += 1
def dist(a, b): return 1 - len(a & b) / max(1, len(a | b))
def choose(c):
    out = []
    for k in sorted(P):
        chosen = [BV[k]]; pick = []
        pool = dict(c[k])
        while pool and len(pick) < K:
            vs = max(pool, key=lambda v: min(dist(v, c0) for c0 in chosen))
            pick.append(pool.pop(vs)); chosen.append(vs)
        out += [(f"{k}@{'c' if h(q) in CPUW else 'p'}{i}", q) for i, q in enumerate(pick)]
    return out
def write(path, out):
    with open(path, "w", newline="") as fo:
        w = csv.writer(fo); w.writerow(["id", "program"])
        for i, q in out: w.writerow([i, json.dumps(q, separators=(",", ":"))])
def npz(out): return len({i.split('@')[0] for i, _ in out})
o1 = choose(cand[1]); write(sys.argv[3], o1)
msg = f"plus1 candidates {nin[1]} chosen {len(o1)} puzzles {npz(o1)} (walked_vs skipped {nvs[1]})"
if os.environ.get("OUT0"):
    o0 = choose(cand[0]); write(os.environ["OUT0"], o0)
    msg += f" | equal candidates {nin[0]} chosen {len(o0)} puzzles {npz(o0)} (walked_vs skipped {nvs[0]})"
if os.environ.get("SEEN_OUT"):
    with open(os.environ["SEEN_OUT"], "w") as fo:
        for k in sorted(P):
            for x in sorted(SEEN[k]): fo.write(f"{k} {x}\n")
    msg += f" | seen equal value sets {sum(map(len, SEEN.values()))}"
print(msg)
