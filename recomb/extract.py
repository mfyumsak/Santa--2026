"""Arşivdeki üretici kenarlarından (collect.py) her bulmaca için CP-SAT ile en kısa çok çıktılı DAG'ı seç,
48 register'a sığdır, doğrula. Kullanım: [FEAS=1] python extract.py puzzles.csv best.csv archive.jsonl out.csv [tlim] [procs]
Çıktı: out.csv (yalnız kısalanlar yerine konmuş tam submission) + stderr'de bulmaca başına: mevcut / havuz / sığan."""
import sys, csv, json, time, collections, os
sys.path.insert(0, '/home/user/santa--2026/cone'); sys.path.insert(0, '/mnt/project-files/santa2026')
from validate import run
csv.field_size_limit(1 << 30)
from multiprocessing import Pool
pz, bestf, arch, outf = sys.argv[1:5]
FEAS = os.environ.get("FEAS") == "1"
TL = float(sys.argv[5]) if len(sys.argv) > 5 else 10
NP = int(sys.argv[6]) if len(sys.argv) > 6 else 4
P = {r["id"]: r for r in csv.DictReader(open(pz))}
BEST = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(bestf))}

def work(line):
    from ortools.sat.python import cp_model
    from apply_sav import fit
    R = json.loads(line); k = R["k"]; p = P[k]
    st = json.loads(p["starting_values"]); tg = json.loads(p["targets"]); L = int(p["value_limit"])
    stset = set(st); edges = [tuple(e) for e in R["edges"] if e[3] not in stset]
    if R["nsig"] < 2: return k, len(BEST[k]), None, None, None
    prod = collections.defaultdict(list); vals = set()
    for i, (op, a, b, v) in enumerate(edges):
        prod[v].append(i); vals.update((a, b, v))
    ns = [v for v in vals if v not in stset]
    m = cp_model.CpModel()
    use = {v: m.NewBoolVar("") for v in ns}
    take = [m.NewBoolVar("") for _ in edges]
    N = len(ns) + 1
    rank = {v: m.NewIntVar(1, N, "") for v in ns}
    for t in tg:
        if t in stset: continue
        if t not in use: return k, len(BEST[k]), None, None, None
        m.Add(use[t] == 1)
    for v in ns: m.Add(sum(take[i] for i in prod[v]) == use[v])
    cons = collections.defaultdict(list)   # hedef olmayan kullanılan değer en az bir seçili kenarda girdi olmalı (israf yok; çözüm kaybetmez)
    for i, (op, a, b, v) in enumerate(edges):
        for x in {a, b}:
            if x not in stset: cons[x].append(i)
    tgs = set(tg)
    for v in ns:
        if v not in tgs: m.AddBoolOr([take[i] for i in cons[v]] + [use[v].Not()])
    for i, (op, a, b, v) in enumerate(edges):
        for x in {a, b}:
            if x in stset: continue
            m.AddImplication(take[i], use[x])
            m.Add(rank[x] < rank[v]).OnlyEnforceIf(take[i])
    if FEAS: m.Add(sum(take) <= len(BEST[k]) - 1)   # furkan 2026-12-04: uygunluk sorusu (I-1); INFEASIBLE = havuzda daha kısa DAG yok kanıtı
    else: m.Minimize(sum(take))
    # hint: incumbent
    reg = [None] * 48
    for i, v in enumerate(st): reg[i] = v
    inc = set(); pos = {}
    for n, (op, a, b, d) in enumerate(BEST[k]):
        x, y = reg[a], reg[b]
        r = {"+": x + y, "-": x - y, "*": x * y, "/": x // y if y else 0}[op]
        if op in "+*" and x > y: x, y = y, x
        if r not in pos: inc.add((op, x, y, r))
        reg[d] = r; pos.setdefault(r, n)
    for i, e in enumerate(edges): m.AddHint(take[i], 1 if e in inc else 0)
    for v in ns:
        m.AddHint(use[v], 1 if v in pos else 0); m.AddHint(rank[v], pos[v] + 1 if v in pos else N)
    s = cp_model.CpSolver(); s.parameters.max_time_in_seconds = TL; s.parameters.num_workers = 1
    st_ = s.Solve(m)
    if FEAS and st_ == cp_model.INFEASIBLE: return k, len(BEST[k]), None, None, "INFEASIBLE"
    if st_ not in (cp_model.OPTIMAL, cp_model.FEASIBLE): return k, len(BEST[k]), None, None, None
    obj = sum(s.Value(t) for t in take) if FEAS else int(round(s.ObjectiveValue())); opt = st_ == cp_model.OPTIMAL
    if obj >= len(BEST[k]): return k, len(BEST[k]), obj, None, opt
    rec = {}; rk = {}
    for i, (op, a, b, v) in enumerate(edges):
        if s.Value(take[i]): rec[v] = (op, a, b) if op in "+*" or True else None; rk[v] = s.Value(rank[v])
    # '-' and '/': edge stores (op, x, y, r) with r = x op y already in operand order
    order = sorted(rec, key=lambda v: rk[v])
    got = fit(rec, order, st, tg, L, tries=8)
    if not got and os.environ.get("DUMP"):
        with open(os.environ["DUMP"], "a") as f:
            f.write(json.dumps({"k": k, "cur": len(BEST[k]), "rec": {str(v): list(rec[v]) for v in rec}, "order": order}) + "\n")
    return k, len(BEST[k]), obj, (got[1] if got else None), opt

if __name__ == "__main__":
    lines = open(arch).read().splitlines()
    ONLY = set(os.environ.get("ONLY", "").split()) if os.environ.get("ONLY") else None
    if ONLY: lines = [l for l in lines if json.loads(l)["k"] in ONLY]
    t0 = time.time(); out = dict(BEST); gain = 0; pool_gain = 0; nopt = 0
    with Pool(NP) as pl:
        for k, cur, obj, prog, opt in pl.imap_unordered(work, lines, chunksize=1):
            if opt == "INFEASIBLE": print(f"INFEAS {k} cur={cur}", file=sys.stderr, flush=True); nopt += 1; continue
            if prog:   # 48 register'da çalıştırılıp tüm hedefleri ürettiği doğrulanmadan sayılmaz
                p = P[k]
                if not run(prog, json.loads(p["starting_values"]), json.loads(p["targets"]), int(p["value_limit"]))[0]:
                    print(f"BADFIT {k}", file=sys.stderr, flush=True); prog = None
            if obj is not None and not opt: print(f"NOOPT {k} cur={cur} pool={obj}", file=sys.stderr, flush=True)
            if obj is not None and opt is True and obj >= cur: print(f"OPT {k} cur={cur} pool={obj}", file=sys.stderr, flush=True)   # her bulmaca loga düşsün (yeniden başlatmada atlanır)
            if obj is None: print(f"{'UNKNOWN' if FEAS else 'NOSOL'} {k} cur={cur}", file=sys.stderr, flush=True)
            if obj is not None:
                if obj < cur: pool_gain += cur - obj
                if opt: nopt += 1
                if obj < cur: print(f"{k} cur={cur} pool={obj} fit={len(prog) if prog else None} opt={opt}", file=sys.stderr, flush=True)
            if prog and len(prog) < len(out[k]):
                gain += len(out[k]) - len(prog); out[k] = prog
                if os.environ.get("FOUND_OUT"):   # doğrulanmış kısalma hemen diske (süreç kesilirse kaybolmasın)
                    with open(os.environ["FOUND_OUT"], "a", newline="") as f: csv.writer(f).writerow([k, json.dumps(prog, separators=(",", ":"))])
    with open(outf, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for k in sorted(P): w.writerow([k, json.dumps(out[k], separators=(",", ":"))])
    print(f"pool_gain={pool_gain} fit_gain={gain} optimal={nopt} score={sum(map(len, out.values()))} ({time.time()-t0:.0f}s)", file=sys.stderr)
