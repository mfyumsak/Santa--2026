"""2026-12-30: alternative start programs for the short reheats (kaggle_tri/slow_run.py, k4).
For each puzzle in recent36.txt, picks the valid program of the same length as our best that shares the fewest
instructions with it, from every submission-style CSV this run downloaded (WORK: public sources, team files, own
kernel outputs incl. k0's walk states in cur.csv). Topic 770774 (Tuncay, 12-28): about half of their wins came from
reheating such equal-length alternatives instead of the best program.
Usage: python3 -I alt36.py WORK best.csv recent36.txt puzzles.csv out.csv
Downloaded files are only parsed as data (csv + json), never run."""
import csv, glob, json, os, sys
csv.field_size_limit(10**9)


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
            if b == 0 or a % b: return False
            v = a // b
        else: return False
        if not 1 <= v <= L: return False
        regs[d] = v; need.discard(v)
    return not need


def main(W, best_f, rec_f, puz_f, out_f):
    P = {r["id"]: r for r in csv.DictReader(open(puz_f))}
    B = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(best_f))}
    R = [k for k in open(rec_f).read().split() if k in B and k in P]
    BS = {k: set(map(tuple, B[k])) for k in R}
    cand = {k: {} for k in R}   # program json -> instructions not in best
    for f in glob.glob(os.path.join(W, "**", "*.csv"), recursive=True):
        try:
            rd = csv.DictReader(open(f, errors="replace"))
            if not rd.fieldnames or "id" not in rd.fieldnames or "program" not in rd.fieldnames: continue
            for r in rd:
                k = r.get("id")
                if k not in cand or not r.get("program"): continue
                try: p = json.loads(r["program"])
                except Exception: continue
                if not isinstance(p, list) or len(p) != len(B[k]): continue
                s = json.dumps(p, separators=(",", ":"))
                if s in cand[k]: continue
                try: diff = len(set(map(tuple, p)) - BS[k])
                except TypeError: continue
                if diff: cand[k][s] = diff
        except Exception:
            continue
    rows = []
    for k in R:
        for s, diff in sorted(cand[k].items(), key=lambda x: -x[1]):
            if replay(P[k], json.loads(s)): rows.append([k, s]); break
    with open(out_f, "w", newline="") as fo:
        w = csv.writer(fo); w.writerow(["id", "program"]); w.writerows(rows)
    print("alt36", len(rows), "of", len(R))


if __name__ == "__main__": main(*sys.argv[1:])
