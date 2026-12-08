"""Farklı havza testi: Hcub planlayıcısının (yapısal olarak farklı) programlarından triwalk, açık sınıra iniyor mu?
Kullanım: python3 exp_basin.py build   -> hcub planları + 48 yazmaç zamanlama + doğrulama, hcub.csv
          python3 exp_basin.py walk ARM SEC -> ARM = hcub | best; her bulmaca SEC saniye triwalk (4 süreç), walk_<ARM>.csv
          python3 exp_basin.py report"""
import csv, json, os, subprocess, sys, random
sys.path.insert(0, "/home/user/santa--2026/sched"); sys.path.insert(0, "/mnt/project-files/santa2026")
os.environ.setdefault("COSTPOW", "2")
from sched import read_plans, schedule
from validate import run
csv.field_size_limit(10**9)
D = os.path.dirname(os.path.abspath(__file__))
P = {r["id"]: r for r in csv.DictReader(open("/mnt/project-files/santa2026/data/puzzles.csv"))}
BEST = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open("/mnt/project-files/santa2026/submission_best.csv"))}
IDS = sorted(P)[25::50]   # 20 bulmaca, düzenli örnek
if os.environ.get("ONLY"): IDS = [k for k in IDS if k in os.environ["ONLY"].split(",")]
TW = os.environ.get("TW", "/tmp/claude-0/-home-user/4cfe9922-a3a9-5bca-9e15-7b2e658f33d7/scratchpad/colabtest/working6/triwalk")
CFG = "--rb 0.85 --deep 0.4 --pu0 0.02 --pu1 0.0005"

def enc(pid, prog, g):
    p = P[pid]; st = json.loads(p["starting_values"]); T = json.loads(p["targets"])
    head = ["P", f"{pid}#{g}", str(len(st)), *map(str, st), str(len(T)), *map(str, T), p["value_limit"], os.environ.get("REGS", p["registers"]), str(len(prog))]
    return " ".join(head) + "\n" + "".join(f"{o} {i} {j} {d}\n" for o, i, j, d in prog)

def ok(pid, prog):
    p = P[pid]; R = int(os.environ.get("REGS", 48))
    if R == 48: return run(prog, json.loads(p["starting_values"]), json.loads(p["targets"]), int(p["value_limit"]))[0]
    reg = [None] * R; st = json.loads(p["starting_values"]); lim = int(p["value_limit"])   # gevşek çit: yalnız tanı için
    for i, v in enumerate(st): reg[i] = v
    need = set(json.loads(p["targets"])) - set(st)
    for op, a, b, d in prog:
        x, y = reg[a], reg[b]
        if x is None or y is None: return False
        if op == "/" and x % y: return False
        r = {"+": x + y, "-": x - y, "*": x * y, "/": x // y if y else 0}[op]
        if r <= 0 or r > lim: return False
        reg[d] = r; need.discard(r)
    return not need

def build():
    src = os.path.join(D, "hin.txt")
    with open(src, "w") as f:
        for pid in IDS:
            p = P[pid]; st = json.loads(p["starting_values"]); T = json.loads(p["targets"])
            f.write(f"{pid} {p['value_limit']} {len(st)} {len(T)} {' '.join(map(str, st))} {' '.join(map(str, T))}\n")
    out = {}
    # Kasım'ın en iyi ayarı (v2: paylaşım + tembel, K3) ve iki palet varyasyonu: bulmaca başına en kısası
    PA = ("1,2,3,4,5,6,7,8,10,12,16,20,24,32,40,48", "3,5,7,9,11,13,15,17,19,23,31")
    PB = ("1,2,3,4,5,6,7,8,9,10,11,12,14,16,18,20,24,28,32,36,40,48", "3,5,7,9,11,13,15,17,19,21,23,25,27,29,31,37,41,43,47")
    runs = [("3", "72", "88", PA, "0.18"), ("3", "90", "110", PB, "0.18"), ("4", "80", "96", PA, "0.18")]
    for n, (w, dn, lv, (pw, od), rk) in enumerate(runs):
        env = dict(os.environ, HK="3", HMODE="2", HLAZY="1")
        res = subprocess.run(["/home/user/santa--2026/hcub/hcub_solver2", w, dn, lv, pw, od, rk, "plan"], stdin=open(src), capture_output=True, text=True, env=env, timeout=3600)
        pf = os.path.join(D, f"plan{n}.txt"); open(pf, "w").write(res.stdout)
        for pid, lim, st, T, plan in read_plans(pf):
            prog = [list(x) for x in schedule(st, T, plan)]
            if ok(pid, prog) and (pid not in out or len(prog) < len(out[pid])): out[pid] = prog
        print("run", n, "done", len(out), flush=True)
    with open(os.path.join(D, "hcub.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for pid in IDS:
            if pid in out: w.writerow([pid, json.dumps(out[pid], separators=(",", ":"))])
    tb = sum(len(BEST[k]) for k in out); th = sum(len(v) for v in out.values())
    print(f"hcub {th} best {tb} gap {100 * (th - tb) / tb:+.1f}% over {len(out)}")

def walk(arm, sec):
    src = {"hcub": os.path.join(D, "hcub.csv")}.get(arm, arm if arm.endswith(".csv") else None)
    starts = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(src))} if src else {k: BEST[k] for k in IDS}
    arm = os.path.basename(arm).replace(".csv", "")
    tag = f"{arm}_{int(sec)}" + (f"_R{os.environ['REGS']}" if os.environ.get("REGS") else ""); wd = os.path.join(D, f"w_{tag}"); os.makedirs(wd, exist_ok=True)
    ids = [k for k in IDS if k in starts]; J = 4; procs = []
    for s in range(J):
        open(f"{wd}/in{s}.txt", "w").write("".join(enc(k, starts[k], "A") for k in ids[s::J]))
        procs.append(subprocess.Popen(f"{TW} --time {sec} --seed {random.randrange(1, 10**9)} --verbose {CFG} < {wd}/in{s}.txt > {wd}/out{s}.txt 2> {wd}/log{s}.txt", shell=True))
    for p in procs: p.wait()
    best = {}
    for s in range(J):
        L = open(f"{wd}/out{s}.txt").read().split("\n"); k = 0
        while k < len(L):
            t = L[k].split()
            if len(t) == 4 and t[0] in ("R", "V") and t[1].split("#")[0] in P:
                pid = t[1].split("#")[0]; n = int(t[3])
                prog = [[o, int(i), int(j), int(d)] for o, i, j, d in (L[k + 1 + q].split() for q in range(n))]; k += n + 1
                if ok(pid, prog) and (pid not in best or n < len(best[pid])): best[pid] = prog
            else: k += 1
    with open(os.path.join(D, f"ends_{tag}.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for k in ids: w.writerow([k, json.dumps(best.get(k, starts[k]), separators=(",", ":"))])
    with open(os.path.join(D, f"walk_{tag}.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "start", "end", "frontier"])
        for k in ids: w.writerow([k, len(starts[k]), len(best[k]) if k in best else "", len(BEST[k])])
    print(open(os.path.join(D, f"walk_{tag}.csv")).read())

if __name__ == "__main__":
    if sys.argv[1] == "build": build()
    elif sys.argv[1] == "walk": walk(sys.argv[2], float(sys.argv[3]))
