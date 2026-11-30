"""Havuzda daha kısa DAG'ı olan ama 48 register'a sığmayan bulmacalar için: hedef uzunluk cur-1..pool arasında,
ikincil amaç 'mevcut programdan en az yeni kenar' ile birden çok farklı DAG çıkar (no-good kesimleri), her birini
liste/ters zamanlayıcı + tavlama ile sığdırmayı dene.
Kullanım: python fix_unfit.py puzzles.csv best.csv archive.jsonl out.csv id1 id2 ..."""
import sys, csv, json, collections, random
sys.path.insert(0, '/home/user/santa--2026/cone')
csv.field_size_limit(1 << 30)
from multiprocessing import Pool
pz, bestf, arch, outf = sys.argv[1:5]; IDS = sys.argv[5:]
ALTS = 25; TL = 20
P = {r["id"]: r for r in csv.DictReader(open(pz))}
BEST = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(bestf))}
A = {}
for line in open(arch):
    if any(f'"k":"{k}"' in line[:40] for k in IDS): R = json.loads(line); A[R["k"]] = R

def work(k):
    from ortools.sat.python import cp_model
    from apply_sav import fit, anneal_fit
    from vio import allocate
    from validate import run
    p = P[k]; st = json.loads(p["starting_values"]); tg = json.loads(p["targets"]); L = int(p["value_limit"])
    stset = set(st); edges = [tuple(e) for e in A[k]["edges"] if e[3] not in stset]
    cur = len(BEST[k])
    reg = [None] * 48
    for i, v in enumerate(st): reg[i] = v
    inc = set()
    for op, a, b, d in BEST[k]:
        x, y = reg[a], reg[b]; r = {"+": x + y, "-": x - y, "*": x * y, "/": x // y if y else 0}[op]
        if op in "+*" and x > y: x, y = y, x
        inc.add((op, x, y, r)); reg[d] = r
    prod = collections.defaultdict(list); vals = set()
    for i, (op, a, b, v) in enumerate(edges): prod[v].append(i); vals.update((a, b, v))
    ns = [v for v in vals if v not in stset]
    log = []
    for target in range(cur - 1, 0, -1):
        m = cp_model.CpModel()
        use = {v: m.NewBoolVar("") for v in ns}; take = [m.NewBoolVar("") for _ in edges]
        N = len(ns) + 1; rank = {v: m.NewIntVar(1, N, "") for v in ns}
        for t in tg:
            if t not in stset: m.Add(use[t] == 1)
        for v in ns: m.Add(sum(take[i] for i in prod[v]) == use[v])
        for i, (op, a, b, v) in enumerate(edges):
            for x in {a, b}:
                if x in stset: continue
                m.AddImplication(take[i], use[x]); m.Add(rank[x] < rank[v]).OnlyEnforceIf(take[i])
        m.Add(sum(take) == target)
        newe = [take[i] for i, e in enumerate(edges) if e not in inc]
        m.Minimize(sum(newe))
        found_any = False
        for alt in range(ALTS):
            s = cp_model.CpSolver(); s.parameters.max_time_in_seconds = TL; s.parameters.num_workers = 1; s.parameters.random_seed = alt
            r = s.Solve(m)
            if r not in (cp_model.OPTIMAL, cp_model.FEASIBLE): break
            found_any = True
            T = [i for i in range(len(edges)) if s.Value(take[i])]
            rec = {edges[i][3]: edges[i][:3] for i in T}; rk = {edges[i][3]: s.Value(rank[edges[i][3]]) for i in T}
            order = sorted(rec, key=lambda v: rk[v])
            got = fit(rec, order, st, tg, L, tries=12)
            if not got:
                for sd in range(3):
                    o = anneal_fit(rec, order, st, iters=30000, seed=sd)
                    if o:
                        prog = allocate([(rec[v][0], rec[v][1], rec[v][2], v) for v in o], st)
                        if prog and run(prog, st, tg, L)[0]: got = (o, prog); break
            log.append((target, alt, int(s.ObjectiveValue()), bool(got)))
            if got and len(got[1]) < cur: return k, cur, got[1], log
            m.Add(sum(take[i] for i in T) <= len(T) - 1)   # no-good: a different DAG next time
        if not found_any: break
    return k, cur, None, log

if __name__ == "__main__":
    out = dict(BEST); gain = 0
    with Pool(4) as pl:
        for k, cur, prog, log in pl.imap_unordered(work, IDS):
            print(k, cur, len(prog) if prog else None, "tries", len(log), "newedges", [l[2] for l in log[:6]], flush=True)
            if prog and len(prog) < len(out[k]): gain += len(out[k]) - len(prog); out[k] = prog
    with open(outf, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for k in sorted(P): w.writerow([k, json.dumps(out[k], separators=(",", ":"))])
    print("gain", gain, "score", sum(map(len, out.values())))
