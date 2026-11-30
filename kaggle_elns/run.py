"""Santa 2026: kendi değer-grafı LNS motorumuz (elns.cpp: koni sil + küçük kesin onarım + plato yürüyüşü
+ 48 register'a yeniden sığdırma) bizim en iyi programlarımız üzerinde, turlar halinde.
SHARD/NSHARD: bu kernelin aldığı bulmaca dilimi. Çıktı: submission.csv (yalnız doğrulanmış kısalmalar), history.json."""
import csv, json, os, subprocess, random, time
from pathlib import Path
csv.field_size_limit(10**9)
SHARD = 0
NSHARD = 1
T0 = time.time(); BUDGET = float(os.environ.get("BUDGET", 10.5 * 3600))
TPER = 150.0
INP = Path("/kaggle/input"); WORK = Path("/kaggle/working")

def pick(name, prefer=""):
    hits = sorted(INP.rglob(name))
    pref = [h for h in hits if prefer in str(h)]
    return (pref or hits)[0]

PUZ = pick("puzzles.csv", "santa-2026"); SRC = pick("elns.cpp"); BEST = pick("best.csv", "santa2026-best-programs")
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

def to_values(prog, st):
    reg = [None] * 48
    for i, v in enumerate(st): reg[i] = v
    out = []
    for op, a, b, d in prog:
        x, y = reg[a], reg[b]
        r = {"+": x + y, "-": x - y, "*": x * y, "/": x // y if y else 0}[op]
        out.append((op, x, y, r)); reg[d] = r
    return out

def allocate(vops, start):
    last = {}
    for i, (op, a, b, r) in enumerate(vops): last[a] = i; last[b] = i
    where = {}; free = []
    for i, v in enumerate(start):
        if v in where: continue
        where[v] = i
    for i in range(len(start), 48): free.append(i)
    for v, r in list(where.items()):
        if v not in last: free.append(r); del where[v]
    prog = []
    for i, (op, a, b, r) in enumerate(vops):
        if a not in where or b not in where: return None
        ra, rb = where[a], where[b]
        for v in {a, b}:
            if last[v] == i and v in where: free.append(where.pop(v))
        if r in where: d = where[r]
        else:
            if not free: return None
            d = free.pop()
            if last.get(r, -1) > i: where[r] = d
            else: free.append(d)
        prog.append([op, ra, rb, d])
    return prog

assert all(replay(P[k], B[k]) for k in P), "başlangıç programları geçersiz"
def total(): return sum(len(B[k]) for k in P)
print("start total", total(), flush=True)
exe = WORK / "elns"
subprocess.run(["g++", "-O2", "-march=native", "-pthread", "-o", str(exe), str(SRC)], check=True)
jobs = os.cpu_count() or 4
mine = sorted(P)[SHARD::NSHARD]

def enc(pid):
    p = P[pid]; st = json.loads(p["starting_values"]); T = json.loads(p["targets"]); v = to_values(B[pid], st)
    return (f"{pid} {p['value_limit']} {len(st)} {len(T)} {len(v)}\n" + " ".join(map(str, st)) + "\n" + " ".join(map(str, T)) + "\n"
            + "".join(f"{o} {a} {b} {c}\n" for o, a, b, c in v))

def write_out():
    with open(WORK / "submission.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for pid in sorted(P): w.writerow([pid, json.dumps(B[pid], separators=(",", ":"))])

write_out(); hist = []; rnd = 0; tper = TPER
while True:
    remaining = BUDGET - (time.time() - T0)
    est = len(mine) * tper / jobs
    if est * 1.1 + 300 > remaining:
        tper = (remaining - 600) * jobs / len(mine) / 1.1
        if tper < 10: break
        est = len(mine) * tper / jobs
    random.shuffle(mine)
    d = WORK / f"r{rnd}"; d.mkdir(exist_ok=True); procs = []
    for s in range(jobs):
        (d / f"in{s}.txt").write_text("".join(enc(k) for k in mine[s::jobs]))
        seed = random.randrange(1, 10**9)
        cmd = f"{exe} {tper:.1f} {seed} 1 < {d}/in{s}.txt > {d}/out{s}.txt 2> {d}/log{s}.txt"
        procs.append(subprocess.Popen(cmd, shell=True, env=dict(os.environ, VERB="1", PW="0.02")))
    deadline = time.time() + est * 1.3 + 120
    for pr in procs:
        try: pr.wait(timeout=max(1, deadline - time.time()))
        except subprocess.TimeoutExpired: pr.kill()
    gain = imp = 0
    for s in range(jobs):
        L = (d / f"out{s}.txt").read_text().split("\n"); k = 0
        while k < len(L):
            t = L[k].split()
            if len(t) == 2 and t[0] in P:
                pid, n = t[0], int(t[1])
                if k + 1 + n > len(L): break
                try: vops = [(o, int(a), int(b), int(c)) for o, a, b, c in (L[k + 1 + q].split() for q in range(n))]
                except ValueError: vops = None
                k += n + 1
                if not vops: continue
                p = P[pid]; st = json.loads(p["starting_values"])
                prog = allocate(vops, st)
                if prog and len(prog) < len(B[pid]) and replay(p, prog):
                    gain += len(B[pid]) - len(prog); imp += 1; B[pid] = prog
                    print("improved", pid, len(prog), flush=True)
            else: k += 1
    write_out()
    hist.append({"round": rnd, "tper": round(tper, 1), "improved": imp, "gain": gain, "total": total(), "elapsed_h": round((time.time() - T0) / 3600, 2)})
    (WORK / "history.json").write_text(json.dumps(hist, indent=1))
    print(hist[-1], flush=True)
    for f in d.glob("in*.txt"): f.unlink()
    rnd += 1
print("final total", total(), flush=True)
