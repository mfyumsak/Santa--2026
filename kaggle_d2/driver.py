"""Santa 2026: Nagi'nin açık GPU D2 Lateral Rebuild motoru (Apache-2.0) bizim en iyi programlarımızda, özel Kaggle T4 çekirdeğinde.
Kaynak: https://www.kaggle.com/code/nagendraadisesha/santa-2026-gpu-d2-lateral-rebuild-lb-125-190 (gpjw_engine_ts.hpp +
gpu_d2_triwalk.cu, değiştirilmeden). Fikir goodpjw2008'in "deep rebuild"i ile aynı aileden: büyük bir X değerini kümeye iki adım
uzaklıktaki değerlerden yeniden kurmak (GPU Bloom filtresiyle).
Bulmaca seçimi (goodpjw2008 Deep Rebuild Annealing panosu, 12-09: 100 koşu başına kazanç 150-179 boy 2,8; 100-149 1,3; 180+ ~0,2):
150-179 üç kat (oturum 1'den sonra; önce iki kat), 100-149 bir kat ağırlık; yakında değişenler (hot.txt) üç kat. Sıra her oturumda saatle değişir.
Çıktı (her parçadan sonra yazılır, oturum kesilse de kalır): submission.csv (en iyi + kısalmalar), found.csv, vsets.txt, d2_log.txt."""
import os, sys, csv, json, random, subprocess, time, hashlib
from pathlib import Path
csv.field_size_limit(1 << 30)
T0 = time.time(); BUDGET = float(os.environ.get("BUDGET", 3 * 3600)); TPER = float(os.environ.get("TPER", 150)); CHUNK = int(os.environ.get("CHUNK", 4))
INP = Path(os.environ.get("D2_INP", "/kaggle/input")); WORK = Path(os.environ.get("D2_WORK", "/kaggle/working"))   # Colab defteri (colab/) bunları değiştirir
ENG = WORK / "d2_engine"; ENG.mkdir(parents=True, exist_ok=True); HOOK = os.environ.get("D2_HOOK", "")   # her parçadan sonra (Colab: yükleme)
LOG = open(WORK / "d2_log.txt", "a")
def log(*a):
    s = " ".join(map(str, a)); print(s, flush=True); LOG.write(s + "\n"); LOG.flush()

def pick(name, prefer=""):
    hits = sorted(INP.rglob(name)); pref = [h for h in hits if prefer in str(h)]
    return (pref or hits)[0] if hits else None

PUZ = pick("puzzles.csv", "santa-2026"); BEST = pick("best.csv", "santa2026-best-programs"); HOTF = pick("hot.txt", "santa2026-best-programs")
log("inputs", PUZ, BEST, HOTF)
P = {r["id"]: r for r in csv.DictReader(open(PUZ))}
B = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(BEST))}
HOT = set(open(HOTF).read().split()) if HOTF else set()

def replay(pid, prog):
    p = P[pid]; st = json.loads(p["starting_values"]); R = int(p["registers"]); L = int(p["value_limit"])
    if len(prog) > 4096: return None
    reg = list(st) + [None] * (R - len(st)); need = set(json.loads(p["targets"])) - set(st)
    for ins in prog:
        if not (isinstance(ins, list) and len(ins) == 4): return None
        op, a, b, d = ins
        if op not in "+-*/" or not all(type(x) is int and 0 <= x < R for x in (a, b, d)): return None
        x, y = reg[a], reg[b]
        if x is None or y is None: return None
        if op == "+": v = x + y
        elif op == "-": v = x - y
        elif op == "*": v = x * y
        else:
            if y == 0 or x % y: return None
            v = x // y
        if v <= 0 or v > L: return None
        reg[d] = v; need.discard(v)
    return len(prog) if not need else None

# --- motor (Nagi, Apache-2.0): kaynaklar build.py ile gömülür ---
HPP_SRC = __HPP_SRC__
CU_SRC = __CU_SRC__
(ENG / "gpjw_engine_ts.hpp").write_text(HPP_SRC); (ENG / "gpu_d2_triwalk.cu").write_text(CU_SRC)
cc = subprocess.check_output(["nvidia-smi", "--query-gpu=name,compute_cap", "--format=csv,noheader"], text=True).strip().splitlines()
log("gpu", cc, "cpus", os.cpu_count())
ARCH = "sm_" + cc[0].split(",")[1].strip().replace(".", "")
BIN = ENG / "gpu_d2_triwalk"
subprocess.run(["nvcc", "-O3", f"-arch={ARCH}", "-std=c++20", "-Xcompiler", "-fopenmp", f"-I{ENG}", str(ENG / "gpu_d2_triwalk.cu"), "-o", str(BIN)], check=True)
log("compiled", round(time.time() - T0, 1), "s")

# --- bulmaca sırası ---
rng = random.Random(int(os.environ.get("D2_SEED", int(T0))))   # rent/: aynı tohum + D2_SHARD ile GPU başına ayrı dilim
cand = []
for k, prog in B.items():
    n = len(prog)
    if replay(k, prog) != n: continue
    w = 3.0 if 150 <= n < 180 else 1.0 if 100 <= n < 150 else 0.0   # oturum 1 (12-09): 150-179 26 koşu 2 kazanç, 100-149 38 koşu 0
    if w == 0: continue
    if k in HOT: w *= 3
    cand.append((rng.random() ** (1.0 / w), k))   # ağırlıklı karıştırma (Efraimidis-Spirakis)
order = [k for _, k in sorted(cand, reverse=True)]
SH, NSH = int(os.environ.get("D2_SHARD", 0)), int(os.environ.get("D2_NSHARD", 1)); order = order[SH::NSH]   # çok GPU'lu kiralık makine
SLOT = os.environ.get("D2_SLOT", "")   # Colab paralel oturumlar (furkan 2026-12-15): "2/2" = md5(id) % 2 == 1 olan bulmacalar;
if SLOT:                              # tohumdan bağımsız ayrık dilim, oturumlar farklı saatte başlasa da çakışmaz
    s_, n_ = map(int, SLOT.split("/")); order = [k for k in order if int(hashlib.md5(k.encode()).hexdigest(), 16) % n_ == s_ - 1]
    log("slot", SLOT)
log("candidates", len(order), "hot", sum(1 for k in order if k in HOT))

CUR = dict(B); found = []
def write_out():
    with open(WORK / "submission.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for k in P: w.writerow([k, json.dumps(CUR[k], separators=(",", ":"))])
    with open(WORK / "found.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "old", "new", "program"])
        for r in found: w.writerow(r)
write_out()

chains = int(os.environ.get("D2_CHAINS", 0)) or max(2, os.cpu_count() or 4); done = 0; ci = 0
# D2_BURST: CPU yürüyüş dilimi (sn) GPU çağrıları arasında; "0.28,0.12" gibi virgüllü verilirse parçalar sırayla dönüşümlü (A/B)
BURSTS = [float(x) for x in os.environ.get("D2_BURST", "0.28").split(",")]; AB = {}
while done < len(order):
    left = BUDGET - (time.time() - T0)
    n = min(CHUNK, len(order) - done)
    while n > 0 and n * TPER + 120 > left: n -= 1
    if n == 0: break
    ids = order[done:done + n]; done += n; ci += 1
    fin, fout, fv = ENG / f"in{ci}.txt", ENG / f"out{ci}.txt", ENG / f"vs{ci}.txt"
    with open(fin, "w") as f:
        for k in ids:
            p = P[k]; st = json.loads(p["starting_values"]); tg = json.loads(p["targets"]); prog = CUR[k]
            f.write(f"P {k} {len(st)}\n" + " ".join(map(str, st)) + f"\n{len(tg)}\n" + " ".join(map(str, tg)) + "\n")
            f.write(f"{p['value_limit']} {p['registers']} {len(prog)}\n" + "".join(f"{o} {a} {b} {d}\n" for o, a, b, d in prog))
    t1 = time.time(); burst = BURSTS[(ci - 1) % len(BURSTS)]
    try:
        pr = subprocess.run([str(BIN), "--in", str(fin), "--out", str(fout), "--vset", str(fv), "--time", str(TPER), "--chains", str(chains),
                             "--seed", str(rng.randrange(1, 10**9)), "--burst", str(burst)], text=True, capture_output=True, timeout=n * TPER * 1.5 + 300)
        err = pr.stderr
    except subprocess.TimeoutExpired as e:
        err = (e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); log("TIMEOUT chunk", ci)
    a = AB.setdefault(str(burst), {"puzzles": 0, "gpu": 0, "acc": 0, "drop": 0, "wins": 0})
    for l in err.splitlines():
        if "[GPUTW]" in l or "SUMMARY" in l: log(l)
        if "[GPUTW]" in l:
            a["puzzles"] += 1
            for kv in l.split():
                if "=" in kv and kv.split("=")[0] in ("gpu", "acc", "drop"): a[kv.split("=")[0]] += int(kv.split("=")[1])
    nwin0 = len(found)
    lines = fout.read_text().splitlines() if fout.exists() else []; i = 0
    while i < len(lines):
        parts = lines[i].split(); i += 1
        if not parts or parts[0] != "R": continue
        k, newl = parts[1], int(parts[3]); prog = []
        for _ in range(newl):
            o, x, y, d = lines[i].split(); i += 1; prog.append([o, int(x), int(y), int(d)])   # not a/b: a is the AB stats dict
        if replay(k, prog) == newl and newl < len(CUR[k]):
            found.append([k, len(B[k]), newl, json.dumps(prog, separators=(",", ":"))]); CUR[k] = prog
            log("WIN", k, len(B[k]), "->", newl)
    a["wins"] += len(found) - nwin0
    if len(BURSTS) > 1: json.dump(AB, open(WORK / "d2_ab.json", "w"))
    if fv.exists():
        with open(WORK / "vsets.txt", "a") as f: f.write(fv.read_text())
    write_out()
    log(f"chunk {ci} (burst {burst}): {n} puzzles in {time.time() - t1:.0f}s, total done {done}, wins {len(found)}, saved {sum(r[1] - r[2] for r in found)}")
    if HOOK: subprocess.Popen(HOOK, shell=True)
log("DONE puzzles", done, "wins", len(found), "saved", sum(r[1] - r[2] for r in found), "elapsed_min", round((time.time() - T0) / 60, 1))
json.dump({"puzzles": done, "wins": len(found), "saved": sum(r[1] - r[2] for r in found), "minutes": round((time.time() - T0) / 60, 1),
           "tper": TPER, "chains": chains}, open(WORK / "d2_summary.json", "w"))
