"""Santa 2026: fleongg's open-source (Apache-2.0) slow-cooling engine (grand-canonical annealing over value
sets, dataset fleongg/santa-2026-slow-cooling-engine-and-programs, gave 57 puzzles below the public frontier)
on puzzles where another team publishes a shorter length than ours (len_targets.csv from our dataset).
2026-12-17: triwalk found 0 of those in 2 rounds; this kernel tries a different engine on them.
SHARD/NSHARD: slice of the target list. Start program = fleongg's independent start (starts.csv) when there is one,
else our best. Output: submission.csv (our best + verified shorter programs), out.txt, log.txt."""
import csv, json, os, random, subprocess, time
from pathlib import Path
csv.field_size_limit(10**9)
SHARD = 0
NSHARD = 4
T0 = time.time(); BUDGET = float(os.environ.get("BUDGET", 2.6 * 3600))
INP = Path("/kaggle/input"); WORK = Path("/kaggle/working")

def pick(name, prefer=""):
    hits = sorted(INP.rglob(name))
    pref = [h for h in hits if prefer in str(h)]
    return (pref or hits)[0]

PUZ = pick("puzzles.csv", "santa-2026"); BEST = pick("best.csv", "santa2026-best-programs")
SRC = pick("gcg.cpp", "slow-cooling"); CFG = pick("anneal.cfg", "slow-cooling")
print("inputs:", PUZ, BEST, SRC, flush=True)
P = {r["id"]: r for r in csv.DictReader(open(PUZ))}
B = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(BEST))}
try: ST = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(pick("starts.csv", "slow-cooling")))}
except Exception: ST = {}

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

assert all(replay(P[k], B[k]) for k in P), "start programs invalid"
start_total = sum(len(B[k]) for k in P); print("start total", start_total, flush=True)

# targets: known-shorter puzzles (gap recomputed against our current best), biggest gap first
T = []
try:
    for r in csv.DictReader(open(pick("len_targets.csv", "santa2026-best-programs"))):
        k = r["id"]
        if k in B and len(B[k]) - int(r["known"]) > 0: T.append((-(len(B[k]) - int(r["known"])), -len(B[k]), k))
except Exception as e: print("no len_targets", e, flush=True)
T = [k for _, _, k in sorted(T)]
try: H24 = [k for k in sorted(P) if k in set(open(pick("hot24.txt", "santa2026-best-programs")).read().split()) and len(B[k]) >= 20]
except Exception: H24 = []
T += [k for k in H24 if k not in T]
threads = os.cpu_count() or 4
# 2026-12-20: least-tried first. Rounds 20-24 gave 0/160 while the 16 biggest gaps were re-run every round (start = end =
# record), so all jobs now go to the targets with the fewest past slow-cooling jobs (slow_tried.txt "id count", built by
# reseed.sh from the kernel logs); ties keep the biggest-gap-first order. Start = our best on even tries, fleongg's start on odd.
try: TRIED = {a: int(b) for a, b in (l.split() for l in open(pick("slow_tried.txt", "santa2026-best-programs")) if l.strip())}
except Exception: TRIED = {}
T = sorted(T, key=lambda k: TRIED.get(k, 0))   # stable: gap order inside each try count
# 2026-12-21 A/B: shards 0-1 (k1, k2) run 2 waves of ~4300 s jobs, shards 2-3 (k3, k4) 1 wave of ~8600 s jobs (slower cooling;
# fleongg ran 5760 s). Compare wins per job by kernel; the unused targets of k3/k4 stay untried for the next round.
WAVES = 2 if SHARD < 2 else 1
# 2026-12-29 A/B: shards 2-3 (k3, k4) run short reheats instead: 300 s jobs with fleongg's reheat settings (shi 0.3 -> slo 0.02,
# engine/reheat.cfg) from our best program, on the puzzles whose best program changed in the last 36 h (recent36.txt from
# reseed.sh, newest first), split between k3 and k4 and repeated with new seeds until the budget is used. Public measurement with
# the same engine (topic 773799): 31 finds per 100 CPU h on programs changed < 36 h ago, 8 at 36-60 h, 0 on older ones.
# k1/k2 keep the least-tried long cooling above, so the two modes can be compared per CPU hour. Fewer than 4 recent puzzles:
# k3/k4 fall back to long cooling. The log line says "reheat ... list" (not "mine"), so reseed.sh does not count these as tries.
RSECS = 300
try: RH = [k for k in open(pick("recent36.txt", "santa2026-best-programs")).read().split() if k in B and len(B[k]) >= 10]
except Exception: RH = []
# 2026-12-30: after 6 rounds reheat 5 wins / 1248 jobs vs long cooling 1 / 96 (same CPU time), k2 joins the reheats;
# k1 stays on long cooling as the control. The recent puzzles are split three ways (k2, k3, k4).
REHEAT = SHARD >= 1 and len(RH) >= 4
# 2026-12-30: k4 reheats start from alt36.csv (reseed.sh: the most different valid program of the same length found in the
# merge sources, e.g. k0's walk states or a teammate's file) instead of our best, where there is one. Topic 770774: about
# half of another team's wins came from such equal-length alternatives. A k4 GAIN on a puzzle listed in "alt seeds" is one.
try: ALT = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(pick("alt36.csv", "santa2026-best-programs")))}
except Exception: ALT = {}
ALTSEED = REHEAT and SHARD == 3
if REHEAT:
    mine = RH[SHARD - 1::3]
    print("reheat recent36", len(RH), "list", mine, flush=True)
    if ALTSEED:
        ALT = {k: p for k, p in ALT.items() if k in mine and len(p) == len(B[k]) and p != B[k] and replay(P[k], p)}
        print("alt seeds", sorted(ALT), flush=True)
else:
    mine = T[:2 * threads * NSHARD][SHARD::NSHARD][:WAVES * threads]
    print("targets", len(T), "tried", len(TRIED), "waves", WAVES, "mine", mine, flush=True)

exe = WORK / "anneal"
subprocess.run(["g++", "-O3", "-march=native", "-std=c++20", "-pthread", str(SRC), "-o", str(exe)], check=True)
print("compiled at", round(time.time() - T0), "s", flush=True)
secs = max(600.0, (BUDGET - (time.time() - T0) - WAVES * 200 - 300) / WAVES)   # WAVES waves of `threads` jobs; ~120 s repair per job
cfg = CFG
if REHEAT:
    secs = RSECS; cfg = WORK / "reheat.cfg"
    cfg.write_text("reheat deep=1 h=1 M=200 shi=0.3 slo=0.02 shr=0.03\n")   # = fleongg engine/reheat.cfg
    nj = threads * max(1, int((BUDGET - (time.time() - T0) - 600) / (RSECS + 30)))   # ~30 s end step per job
    mine = [mine[i % len(mine)] for i in range(nj)]
with open(WORK / "jobs.txt", "w") as f:
    for k in mine:
        prog = (ALT.get(k, B[k]) if ALTSEED else B[k]) if REHEAT else ST[k] if k in ST and TRIED.get(k, 0) % 2 == 1 and replay(P[k], ST[k]) else B[k]
        f.write(f"J {k} {secs:.0f} {random.randrange(1, 10**9)} {len(prog)}\n")
        for op, i, j, d in prog: f.write(f"{op} {i} {j} {d}\n")
print("secs per job", round(secs), "jobs", len(mine), flush=True)
with open(WORK / "log.txt", "w") as lf:
    try:
        subprocess.run([str(exe), "--puzzles", str(PUZ), "--best", str(BEST), "--jobs", str(WORK / "jobs.txt"),
                        "--threads", str(threads), "--secs", f"{secs:.0f}", "--cyc", f"{secs:.0f}", "--rb", "0.5",
                        "--cfg", str(cfg), "--out", str(WORK / "out.txt")], stdout=lf, stderr=subprocess.STDOUT,
                       timeout=max(60, BUDGET + 1500 - (time.time() - T0)))
    except subprocess.TimeoutExpired:
        print("engine timeout: keeping the jobs already written to out.txt", flush=True)   # out.txt is flushed per job
print(open(WORK / "log.txt").read()[-3000:], flush=True)

gain = 0
if (WORK / "out.txt").exists():
    L = open(WORK / "out.txt").read().split("\n"); i = 0
    while i < len(L):
        t = L[i].split()
        if len(t) == 4 and t[0] == "R":
            k, n = t[1], int(t[3]); prog = []
            for x in L[i + 1:i + 1 + n]:
                op, a, b, d = x.split(); prog.append([op, int(a), int(b), int(d)])
            i += 1 + n
            if k in P and replay(P[k], prog) and len(prog) < len(B[k]):
                print("GAIN", k, len(B[k]), "->", len(prog), flush=True); gain += len(B[k]) - len(prog); B[k] = prog
        else: i += 1
with open(WORK / "submission.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["id", "program"])
    for pid in sorted(P): w.writerow([pid, json.dumps(B[pid], separators=(",", ":"))])
print("total gain", gain, "end total", sum(len(B[k]) for k in P), "elapsed", round(time.time() - T0), flush=True)
