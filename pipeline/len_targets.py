#!/usr/bin/env python3
"""Known-shorter targets from per-puzzle lengths other teams publish (2026-12-17).

Several teams near our score publish only their per-puzzle program LENGTHS (no programs) as public Kaggle datasets.
Where a published length is below ours, a shorter program provably exists, so those puzzles are the best place to spend
search. This script downloads every dataset listed in $ROOT/len_sources.txt (one "owner/slug" per line), reads any CSV
that has an id column and a length column (length / len / instructions / steps), and writes $ROOT/len_targets.csv:
id, ours, known (minimum published length), gap, src. reseed.sh puts the top gaps into hot24 (kernel focus) and all of
them into hot.txt (second slot for CPU kernels, x3 weight for the D2 driver).

Usage: python3 -I len_targets.py <WORK dir>     (downloads go to <WORK>/len_<owner>)
"""
import csv, json, os, shutil, subprocess, sys

ROOT = "/mnt/project-files/santa2026"
CACHE = os.path.join(ROOT, "len_cache")   # 2026-12-19: last good download per source (Kaggle 429 left all 5 empty once)
csv.field_size_limit(1 << 30)
W = sys.argv[1]
best = {r["id"]: len(json.loads(r["program"])) for r in csv.DictReader(open(os.path.join(ROOT, "submission_best.csv")))}
known, src = {}, {}
refs = [l.strip() for l in open(os.path.join(ROOT, "len_sources.txt")) if l.strip() and not l.startswith("#")]
for ref in refs:
    d = os.path.join(W, "len_" + ref.replace("/", "_"))
    os.makedirs(d, exist_ok=True)
    subprocess.run(["timeout", "120", "kaggle", "datasets", "download", "-d", ref, "-p", d, "--unzip", "-q"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    c = os.path.join(CACHE, ref.replace("/", "_"))
    got = [f for _, _, fs in os.walk(d) for f in fs if f.endswith(".csv")]
    if got:   # refresh the cache with this download
        if os.path.isdir(c): shutil.rmtree(c)
        shutil.copytree(d, c)
    elif os.path.isdir(c):   # download failed (rate limit, timeout): read the last good copy
        print("len source", ref, "download failed, using cache")
        d = c
    n = 0
    for root, _, files in os.walk(d):
        for fn in files:
            if not fn.endswith(".csv"): continue
            try:
                rows = csv.DictReader(open(os.path.join(root, fn)))
                col = next((c for c in (rows.fieldnames or []) if c.lower() in ("length", "len", "instructions", "steps", "n_instructions")), None)
                if not col or "id" not in (rows.fieldnames or []): continue
                for r in rows:
                    k, v = r["id"], r[col]
                    if k in best and v and v.strip().lstrip("-").isdigit() and int(v) > 0:
                        v = int(v); n += 1
                        if v < known.get(k, 10**9): known[k], src[k] = v, ref.split("/")[0]
            except Exception as e:
                print("skip", ref, fn, e)
    print("len source", ref, "rows", n)
T = sorted(((k, best[k], v, best[k] - v, src[k]) for k, v in known.items() if v < best[k]), key=lambda t: (-t[3], t[0]))
with open(os.path.join(ROOT, "len_targets.csv"), "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["id", "ours", "known", "gap", "src"]); w.writerows(T)
print("len_targets", len(T), "puzzles", sum(t[3] for t in T), "points")
