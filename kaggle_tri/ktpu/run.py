"""TPU v5e-8 VM sürümü (224 vCPU, 2026-12-04 ölçümü): tüm bulmacalar tek kernelde, hot24 modu kapalı,
soy alternatifleri bulmaca yürüyüşlerine EKLENİR. Santa 2026: goodpjw2008'in açık kaynak (Apache-2.0) triwalk motoru (değer kümesi üzerinde tavlama,
goodpjw2008/santa-2026-dag-lns-programs) bizim en iyi programlarımız üzerinde, turlar halinde.
SHARD/NSHARD: bu kernelin aldığı bulmaca dilimi. Eşit uzunlukta farklı son durumlar (V) sonraki turda
yürüyüşe oradan devam etmek için tutulur. Çıktı: submission.csv (yalnız doğrulanmış kısalmalar), history.json."""
import csv, json, os, subprocess, random, time
from pathlib import Path
csv.field_size_limit(10**9)
SHARD = 0
NSHARD = 1
T0 = time.time(); BUDGET = float(os.environ.get("BUDGET", 8.3 * 3600))
TPER = 240.0
CFG = ["--rb 0.85 --deep 0.4 --pu0 0.02 --pu1 0.0005",
       "--cap 2 --T 0.2 --rb 0.85 --deep 0.4 --pu0 0.02 --pu1 0.0005",
       "--cap 1 --T 0.2 --rb 0.85 --deep 0.4",
       "--cap 3 --T 0.2 --rb 0.85 --deep 0.2 --pu0 0.01 --pu1 0.0005"]
INP = Path("/kaggle/input"); WORK = Path("/kaggle/working")

def pick(name, prefer=""):
    hits = sorted(INP.rglob(name))
    pref = [h for h in hits if prefer in str(h)]
    return (pref or hits)[0]

PUZ = pick("puzzles.csv", "santa-2026"); SRC = pick("triwalk.cpp"); BEST = pick("best.csv", "santa2026-best-programs")
print("inputs:", PUZ, SRC, BEST, flush=True)
P = {r["id"]: r for r in csv.DictReader(open(PUZ))}
B = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(BEST))}

def replay(p, prog):
    R = int(p["registers"]); st = json.loads(p["starting_values"]); L = int(p["value_limit"])
    if len(prog) > 4096: return False
    regs = list(st) + [None] * (R - len(st)); need = set(json.loads(p["targets"])) - set(st)
    for ins in prog:
        if not (isinstance(ins, list) and len(ins) == 4): return False
        op, i, j, d = ins
        if not all(type(r) is int and 0 <= r < R for r in (i, j, d)): return False
        a, b = regs[i], regs[j]
        if a is None or b is None: return False
        if op == "+": v = a + b
        elif op == "-": v = a - b
        elif op == "*": v = a * b
        elif op == "/":
            if a % b: return False
            v = a // b
        else: return False
        if not 1 <= v <= L: return False
        regs[d] = v; need.discard(v)
    return not need

assert all(replay(P[k], B[k]) for k in P), "başlangıç programları geçersiz"
def total(): return sum(len(B[k]) for k in P)
print("start total", total(), flush=True)
exe = WORK / "triwalk"
try:
    subprocess.run(["g++", "-std=c++20", "-O3", "-march=native", "-o", str(exe), str(SRC)], check=True)
except Exception as e:   # TPU imajında derleyici yoksa: aynı kaynaktan derlenmiş statik ikili (özel dataset)
    import shutil
    print("g++ yok, statik ikili", e, flush=True)
    shutil.copy(pick("triwalk_static", "santa2026-best-programs"), exe); os.chmod(exe, 0o755)
jobs = max(4, (os.cpu_count() or 4) - 2)
print("jobs", jobs, flush=True)
mine = [k for k in sorted(P)[SHARD::NSHARD] if len(B[k]) >= 20]
try:
    HOT = set(open(pick("hot.txt", "santa2026-best-programs")).read().split())
except Exception:
    HOT = set()
mine += [k for k in mine if k in HOT]   # programs that changed recently get a second slot per round
try:   # 2026-11-30: whole-set rounds gave ~0 (2 in 10.6 h x 4 kernels) while hot puzzles gave 2 in 2.4 h on one kernel:
    H24 = [k for k in sorted(P) if k in set(open(pick("hot24.txt", "santa2026-best-programs")).read().split()) and len(B[k]) >= 20]
    if False and len(H24) >= 2 * NSHARD:   # TPU: tüm bulmacalar
        mine = H24[SHARD::NSHARD]   # only puzzles that changed in the last 24 h, sharded
        TPER = 600.0   # 2026-11-30: 150 s on hot puzzles gave 0 in two rounds; try longer anneals
        print("hot24 mode", len(H24), flush=True)
except Exception as e:
    print("no hot24.txt", e, flush=True)
print("puzzles", len(mine), "hot", len(HOT), flush=True)
CUR = {k: B[k] for k in mine}   # walking state (equal-length variants continue the walk)
try:   # walking state saved by the previous run (cur.csv), used only if it is valid and as short as best
    nc = 0
    for r in csv.DictReader(open(pick("cur.csv", "santa2026-best-programs"))):
        k = r["id"]
        if k in CUR:
            prog = json.loads(r["program"])
            if len(prog) == len(B[k]) and prog != B[k] and replay(P[k], prog): CUR[k] = prog; nc += 1
    print("cur.csv variants", nc, flush=True)
except Exception as e:
    print("no cur.csv", e, flush=True)

ITEMS = None; LINV = []; PLUS1 = []
try:   # 2026-12-02 lineage runs (suyongan notes, 125,303: restarting the walk from a stored equal-length alternative
       # wins 1.14% per run and 4.2% on its first run; excess >= 2 never won). lin.csv = pipeline/lin_pool.py output.
    LIN, seenL = [], set()
    for r in csv.DictReader(open(pick("lin.csv", "santa2026-best-programs"))):
        k = r["id"].split("@")[0]
        if k not in P or len(B[k]) < 20 or r["program"] in seenL: continue
        prog = json.loads(r["program"])
        if len(prog) == len(B[k]) and prog != B[k] and replay(P[k], prog): LIN.append((k, prog)); seenL.add(r["program"])
    print("lineage alternatives", len(LIN), flush=True)
    if LIN:
        ITEMS = LIN
        print("lineage items added", len(ITEMS), flush=True)
except Exception as e:
    print("no lin.csv", e, flush=True)

try:   # 2026-12-04 A/B (furkan): B = en iyiden 1 komut uzun, ara değer kümesi en farklı başlangıçlar (pipeline/lin_plus1.py)
    seen1 = set()
    for r in csv.DictReader(open(pick("lin1.csv", "santa2026-best-programs"))):
        k = r["id"].split("@")[0]
        if k not in P or len(B[k]) < 20 or r["program"] in seen1: continue
        prog = json.loads(r["program"])
        if len(prog) == len(B[k]) + 1 and replay(P[k], prog): PLUS1.append((k, prog)); seen1.add(r["program"])
    print("plus1 (B) starts", len(PLUS1), flush=True)
except Exception as e:
    print("no lin1.csv", e, flush=True)

def enc(pid, prog, g="A"):
    p = P[pid]; st = json.loads(p["starting_values"]); T = json.loads(p["targets"])
    head = ["P", f"{pid}#{g}", str(len(st)), *map(str, st), str(len(T)), *map(str, T), p["value_limit"], p["registers"], str(len(prog))]
    return " ".join(head) + "\n" + "".join(f"{o} {i} {j} {d}\n" for o, i, j, d in prog)

def write_out():
    with open(WORK / "submission.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for pid in sorted(P): w.writerow([pid, json.dumps(B[pid], separators=(",", ":"))])
    with open(WORK / "linv.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for i, (pid, prog) in enumerate(LINV): w.writerow([f"{pid}@v{i}", json.dumps(prog, separators=(",", ":"))])
    with open(WORK / "cur.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for pid in sorted(CUR): w.writerow([pid, json.dumps(CUR[pid], separators=(",", ":"))])

def bench():
    """Ölçekleme ölçümü (furkan 2026-12-04): aynı bulmaca, aynı süre, W süreç; süreç başı ve toplam prop/s."""
    k0 = min((k for k in mine if len(B[k]) >= 100), key=lambda k: abs(len(B[k]) - 150), default=mine[0])
    res = []
    for W in sorted({1, 28, 56, 112, jobs}):
        d = WORK / f"bench{W}"; d.mkdir(exist_ok=True); (d / "in.txt").write_text(enc(k0, B[k0], "Z"))
        t = time.time()
        procs = [subprocess.Popen(f"{exe} --time 40 --seed {s + 1} --verbose {CFG[0]} < {d}/in.txt > {d}/out{s}.txt 2> {d}/log{s}.txt", shell=True) for s in range(W)]
        for pr in procs: pr.wait()
        props = []
        for s in range(W):
            for line in open(d / f"log{s}.txt"):
                if "prop/s" in line:
                    try: props.append(int(line.split("prop/s")[1].split()[0]))
                    except Exception: pass
        res.append({"puzzle": k0, "workers": W, "wall_s": round(time.time() - t, 1), "per_proc_prop_s": round(sum(props) / max(1, len(props))), "total_prop_s": sum(props), "n": len(props)})
        print("bench", res[-1], flush=True)
        for f in d.glob("out*.txt"): f.unlink()
    (WORK / "bench.json").write_text(json.dumps(res, indent=1))
try: bench()
except Exception as e: print("bench failed", e, flush=True)

write_out(); hist = []; rnd = 0; tper = TPER
while True:
    remaining = BUDGET - (time.time() - T0)
    items = [(k, CUR[k], "A") for k in mine]
    if ITEMS is not None: items += [(k, q, "L") for k, q in ITEMS if len(q) == len(B[k])]   # lineage: alternatives still at excess 0
    items += [(k, q, "B") for k, q in PLUS1 if len(q) == len(B[k]) + 1]                    # B: excess-1 diverse starts
    if not items: break
    est = len(items) * tper / jobs
    if est * 1.12 + 300 > remaining:
        tper = (remaining - 600) * jobs / len(items) / 1.12
        if tper < 15: break
        est = len(items) * tper / jobs
    random.shuffle(items)
    d = WORK / f"r{rnd}"; d.mkdir(exist_ok=True); procs = []
    for s in range(jobs):
        (d / f"in{s}.txt").write_text("".join(enc(k, q, g) for k, q, g in items[s::jobs]))
        cfg = CFG[(s + rnd) % len(CFG)]
        cmd = f"{exe} --time {tper:.1f} --seed {random.randrange(1, 10**9)} --verbose {cfg} < {d}/in{s}.txt > {d}/out{s}.txt 2> {d}/log{s}.txt"
        procs.append(subprocess.Popen(cmd, shell=True))
    deadline = time.time() + est * 1.4 + 120
    for pr in procs:
        try: pr.wait(timeout=max(1, deadline - time.time()))
        except subprocess.TimeoutExpired: pr.kill()
    gain = imp = var = 0; gg = {"A": 0, "L": 0, "B": 0}; ge = {"A": 0, "L": 0, "B": 0}
    for s in range(jobs):
        L = (d / f"out{s}.txt").read_text().split("\n"); k = 0
        while k < len(L):
            t = L[k].split()
            if len(t) == 4 and t[0] in ("R", "V") and t[1].split("#")[0] in P:
                pid, _, grp = t[1].partition("#"); n = int(t[3])
                if k + 1 + n > len(L): break
                try: prog = [[o, int(i), int(j), int(dd)] for o, i, j, dd in (L[k + 1 + q].split() for q in range(n))]
                except ValueError: prog = None
                k += n + 1
                if not prog or not replay(P[pid], prog): continue
                if len(prog) < len(B[pid]):
                    gg[grp] = gg.get(grp, 0) + len(B[pid]) - len(prog)
                    gain += len(B[pid]) - len(prog); imp += 1; B[pid] = prog; CUR[pid] = prog
                    print("improved", pid, len(prog), "group", grp, flush=True)
                elif len(prog) == len(B[pid]):
                    ge[grp] = ge.get(grp, 0) + 1
                    if grp in ("L", "B"): LINV.append((pid, prog))   # walked alternatives: next lineage generation
                    elif pid in CUR: CUR[pid] = prog; var += 1
            else: k += 1
    write_out()
    hist.append({"round": rnd, "tper": round(tper, 1), "improved": imp, "gain": gain, "variants": var, "gain_by_group": gg, "equal_by_group": ge, "total": total(), "elapsed_h": round((time.time() - T0) / 3600, 2)})
    (WORK / "history.json").write_text(json.dumps(hist, indent=1))
    print(hist[-1], flush=True)
    for f in d.glob("in*.txt"): f.unlink()
    rnd += 1
print("final total", total(), flush=True)
