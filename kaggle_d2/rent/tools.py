"""Kiralık NVIDIA makinesinde D2 yardımcıları (loop.sh çağırır). Kaggle girişi ortam değişkenlerinden (KAGGLE_USERNAME/KAGGLE_KEY) gelir,
hiçbir dosyaya yazılmaz.
  python3 tools.py fetch            girdileri indir (puzzles.csv bir kez; best.csv + hot.txt her tur), önceki turların kazançlarını best.csv'ye taşı
  python3 tools.py collect [final]  w*/submission.csv'leri birleştir, out/'a yaz; yeni kazanç varsa, 30 dk geçtiyse ya da final ise yükle
Yükleme: özel dataset mfurkanyumsak/santa2026-d2rent-out (fast_merge.sh / update.sh own_d2rent/ olarak indirir)."""
import csv, glob, json, os, subprocess, sys, time, zipfile
from pathlib import Path
csv.field_size_limit(1 << 30)
R = Path(os.environ["D2_ROOT"]); INP = R / "input"; OUT = R / "out"
PZD, BPD = INP / "santa-2026", INP / "santa2026-best-programs"
DS = os.environ.get("D2_OUT_DATASET", "mfurkanyumsak/santa2026-d2rent-out")

def kaggle(*a, timeout=300):
    for t in range(4):
        r = subprocess.run(["kaggle", *a], capture_output=True, text=True, timeout=timeout)
        if r.returncode == 0 and "429" not in r.stdout + r.stderr: return r.stdout
        time.sleep(30 * (t + 1))
    raise RuntimeError(f"kaggle {' '.join(a[:3])}: {(r.stdout + r.stderr)[-300:]}")

def unzip_all(d):
    for z in d.glob("*.zip"):
        with zipfile.ZipFile(z) as f: f.extractall(d)
        z.unlink()

def puzzles():
    return {r["id"]: r for r in csv.DictReader(open(PZD / "puzzles.csv"))}

def load(path):
    if not Path(path).exists(): return {}
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path))}

def write(path, progs, P):
    tmp = Path(str(path) + ".tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for k in P: w.writerow([k, json.dumps(progs[k], separators=(",", ":"))])
    os.replace(tmp, path)

def valid(P, pid, prog):
    p = P[pid]; st = json.loads(p["starting_values"]); R_ = int(p["registers"]); L = int(p["value_limit"])
    if not isinstance(prog, list) or len(prog) > 4096: return False
    reg = list(st) + [None] * (R_ - len(st)); need = set(json.loads(p["targets"])) - set(st)
    for ins in prog:
        if not (isinstance(ins, list) and len(ins) == 4): return False
        op, a, b, d = ins
        if op not in ("+", "-", "*", "/") or not all(type(x) is int and 0 <= x < R_ for x in (a, b, d)): return False
        x, y = reg[a], reg[b]
        if x is None or y is None: return False
        if op == "+": v = x + y
        elif op == "-": v = x - y
        elif op == "*": v = x * y
        else:
            if y == 0 or x % y: return False
            v = x // y
        if v <= 0 or v > L: return False
        reg[d] = v; need.discard(v)
    return not need

def fetch():
    PZD.mkdir(parents=True, exist_ok=True); BPD.mkdir(parents=True, exist_ok=True); OUT.mkdir(exist_ok=True)
    if not (PZD / "puzzles.csv").exists():
        kaggle("competitions", "download", "-c", "santa-2026", "-f", "puzzles.csv", "-p", str(PZD)); unzip_all(PZD)
    try:
        for f in ("best.csv", "hot.txt"):
            kaggle("datasets", "download", "-d", "mfurkanyumsak/santa2026-best-programs", "-f", f, "-p", str(BPD), "--force")
        unzip_all(BPD); os.replace(BPD / "best.csv", R / "best_fresh.csv")
    except Exception as e:
        print("fetch: indirilemedi, önceki girdi kullanılıyor:", e, flush=True)
        if not (R / "best_fresh.csv").exists(): raise
    P = puzzles(); best = load(R / "best_fresh.csv"); prev = load(OUT / "submission.csv"); n = 0
    for k, prog in prev.items():   # önceki turların kazançları yeni tura taşınır (birleştirmemize girmeden önce kaybolmasın)
        if k in best and len(prog) < len(best[k]) and valid(P, k, prog): best[k] = prog; n += 1
    write(BPD / "best.csv", best, P)
    print(time.strftime("%H:%M:%S"), "fetch: best", sum(map(len, best.values())), "taşınan", n, flush=True)

def collect(final):
    P = puzzles(); fresh = load(R / "best_fresh.csv"); cur = load(OUT / "submission.csv") or dict(fresh)
    for k in fresh:
        if len(fresh[k]) < len(cur[k]): cur[k] = fresh[k]
    log = OUT / "wins_log.csv"; seen = set()
    if log.exists(): seen = {(r["id"], int(r["new"])) for r in csv.DictReader(open(log))}
    new = []
    for f in sorted(glob.glob(str(R / "w*" / "submission.csv"))):
        for k, prog in load(f).items():
            if len(prog) < len(cur[k]) and valid(P, k, prog):
                if (k, len(prog)) not in seen: new.append([time.strftime("%Y-%m-%d %H:%M"), k, len(cur[k]), len(prog)])
                cur[k] = prog
    write(OUT / "submission.csv", cur, P)
    if new:
        first = not log.exists()
        with open(log, "a", newline="") as f:
            w = csv.writer(f)
            if first: w.writerow(["utc", "id", "old", "new"])
            w.writerows(new)
    rows = [[k, len(fresh[k]), len(cur[k])] for k in P if len(cur[k]) < len(fresh[k])]
    with open(OUT / "found.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "base", "new"]); w.writerows(rows)
    tails = []
    for f in sorted(glob.glob(str(R / "w*" / "d2_log.txt"))):
        tails.append(f"== {Path(f).parent.name}\n" + "".join(open(f).readlines()[-25:]))
    (OUT / "d2_tail.txt").write_text("\n".join(tails))
    try: gpus = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout.strip().splitlines()
    except OSError: gpus = []
    nlog = sum(1 for _ in open(log)) - 1 if log.exists() else 0
    st_path = R / "upload_state.json"; st = json.load(open(st_path)) if st_path.exists() else {"t": 0, "wins": 0}
    status = {"utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "gpus": gpus, "cpus": os.cpu_count(), "wins_logged": nlog,
              "unmerged_saving": sum(r[1] - r[2] for r in rows), "score": sum(map(len, cur.values())), "final": final}
    json.dump(status, open(OUT / "status.json", "w"), indent=1)
    print(time.strftime("%H:%M:%S"), "collect:", json.dumps(status), flush=True)
    if final or nlog > st["wins"] or time.time() - st["t"] > 1800:
        (OUT / "dataset-metadata.json").write_text(json.dumps({"id": DS, "title": "santa2026 d2rent out", "licenses": [{"name": "other"}]}))
        try:
            kaggle("datasets", "version", "-p", str(OUT), "-m", f"wins {nlog} score {status['score']}", "-q")
            json.dump({"t": time.time(), "wins": nlog}, open(st_path, "w")); print("upload OK", flush=True)
        except Exception as e:
            print("upload FAIL", e, flush=True)

if __name__ == "__main__":
    {"fetch": lambda: fetch(), "collect": lambda: collect(len(sys.argv) > 2 and sys.argv[2] == "final")}[sys.argv[1]]()
