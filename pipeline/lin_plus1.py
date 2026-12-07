"""TPU A/L/B deneyi için başlangıçlar (furkan'ın 2026-12-04 önerisi). Bulmaca başına en fazla K (varsayılan 3), uzak-ilk seçim:
  B (out.csv, argv[3]): en iyi programdan BİR komut uzun, geçerli, ara değer kümesi en iyi programınkinden (ve birbirinden) en farklı.
  L (OUT0 env): en iyiyle AYNI uzunlukta, aynı ölçüte göre en farklı alternatifler (yalnız TPU kerneli okur).
SEEN_OUT env: arşivde görülmüş eşit uzunluktaki değer kümelerinin özeti ("bulmaca hash" satırları); kernel "arşive ilk kez giren
eşit uzunlukta değer kümesi" sayısını buna göre sayar. Değer kümesi = programın hesapladığı değerlerin kümesi, hash = vs_hash().
Kullanım: python3 -I lin_plus1.py puzzles.csv best.csv out.csv kaynak1.csv ...
  (WALKED / WALKED0 env: B / L için daha önce verilmişlerin hash listesi; WALKED_VS / WALKED0_VS: "bulmaca vs_hash" satırları)"""
import csv, json, sys, os, hashlib
from collections import Counter
sys.path.insert(0, "/mnt/project-files/santa2026")
from validate import run
csv.field_size_limit(1 << 30)
K = int(os.environ.get("K", "3"))
def rd_walked(v): return set(open(os.environ[v]).read().split()) if os.environ.get(v) and os.path.exists(os.environ[v]) else set()
WALKED, WALKED0 = rd_walked("WALKED"), rd_walked("WALKED0")
def rd_vs(v):   # (bulmaca, değer kümesi) kimliğiyle yürünmüşler (tpu_unwalk.py yazar): program metni farklı olsa da aynı aday
    return {tuple(l.split()) for l in open(os.environ[v]) if len(l.split()) == 2} if os.environ.get(v) and os.path.exists(os.environ[v]) else set()
WVS, WVS0 = rd_vs("WALKED_VS"), rd_vs("WALKED0_VS"); nvs = {0: 0, 1: 0}
CPUW = rd_walked("LINW")   # CPU soyuna verilmişler (lin_walked.txt): kimliğe @c yazılır; diğerleri kaynağına göre @f/@g/@e/@t (tag())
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
def fclass(f):   # aday kaynağı: t = TPU uç noktası/girdisi, e = CPU (kendi kernel) uç noktası, g = GPU EQ alternatifi, f = açık kaynak/diğer
    b = os.path.basename(f)
    if "triwalk-private-tpu" in f or "/tpu_sessions/" in f or b == "tpu_unrun.csv": return "t"
    if "triwalk-private-" in f or b == "local_linv.csv": return "e"
    if b.startswith("eq_alts"): return "g"
    return "f"
SRC = {}
for f in sys.argv[4:]:
    FC = fclass(f)
    try: rd = csv.DictReader(open(f, errors="replace"))
    except Exception: continue
    if not rd.fieldnames or "id" not in rd.fieldnames or "program" not in rd.fieldnames: continue
    for r in rd:
        k = (r["id"] or "").split("@")[0]
        if k not in P: continue
        s = r["program"] or ""
        ex = s.count("[") - 1 - len(B[k])
        if ex not in (0, 1): continue
        ks = (k, s.replace(" ", "")); SRC.setdefault(ks, set()).add(FC)
        if ks in seen: continue
        seen.add(ks)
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
def tag(k, q):   # c = daha önce CPU soyuna başlangıç olarak verilmiş (lin_walked.txt); değilse kaynağı (f > g > e > t)
    if h(q) in CPUW: return "c"
    s = SRC.get((k, json.dumps(q, separators=(",", ":"))), set())
    return next((x for x in "fget" if x in s), "f")
NCROSS = {}
def choose(c, cross=False):
    """cross (L, furkan 12-07): hem c hem c-dışı adayı olan bulmacalarda (kimlik sırasıyla) yarısı c-dışı, yarısı c ile başlar ve
    türler sırayla dizilir; kernel tur r'de r. yuvayı yürüttüğü için sonraki tur sırayı ters çevirir (erken kesinti iki türü eşit etkiler)."""
    picks = {}
    for k in sorted(P):
        chosen = [BV[k]]; pick = []
        pool = dict(c[k])
        while pool and len(pick) < K:
            vs = max(pool, key=lambda v: min(dist(v, c0) for c0 in chosen))
            pick.append(pool.pop(vs)); chosen.append(vs)
        picks[k] = [(tag(k, q), q) for q in pick]
    if cross:
        common = [k for k in sorted(picks) if {t == "c" for t, _ in picks[k]} == {True, False}]
        for n, k in enumerate(common):
            first_c = n % 2 == 1   # 0., 2., ... c-dışı ile başlar (297 ise 149 c-dışı önde, 148 c önde)
            X = [x for x in picks[k] if (x[0] == "c") == first_c]; Y = [x for x in picks[k] if (x[0] == "c") != first_c]
            picks[k] = [z for pair in zip(X, Y) for z in pair] + X[len(Y):] + Y[len(X):]
        NCROSS.update(common=len(common), nonc_first=sum(1 for n in range(len(common)) if n % 2 == 0))
    out = []
    for k in sorted(picks): out += [(f"{k}@{t}{i}", q) for i, (t, q) in enumerate(picks[k])]
    return out
def write(path, out):
    with open(path, "w", newline="") as fo:
        w = csv.writer(fo); w.writerow(["id", "program"])
        for i, q in out: w.writerow([i, json.dumps(q, separators=(",", ":"))])
def npz(out): return len({i.split('@')[0] for i, _ in out})
o1 = choose(cand[1]); write(sys.argv[3], o1)
msg = f"plus1 candidates {nin[1]} chosen {len(o1)} puzzles {npz(o1)} (walked_vs skipped {nvs[1]})"
if os.environ.get("OUT0"):
    o0 = choose(cand[0], cross=True); write(os.environ["OUT0"], o0)
    tg = Counter(i.split("@")[1][0] for i, _ in o0)
    msg += (f" | equal candidates {nin[0]} chosen {len(o0)} puzzles {npz(o0)} (walked_vs skipped {nvs[0]}; tags {dict(sorted(tg.items()))};"
            f" crossover puzzles {NCROSS.get('common', 0)}, non-c first {NCROSS.get('nonc_first', 0)})")
if os.environ.get("SEEN_OUT"):
    with open(os.environ["SEEN_OUT"], "w") as fo:
        for k in sorted(P):
            for x in sorted(SEEN[k]): fo.write(f"{k} {x}\n")
    msg += f" | seen equal value sets {sum(map(len, SEEN.values()))}"
print(msg)
