"""Sabit bir DAG'ı (rec: değer -> (op, a, b)) R register'a sığdıran KESİN sıralama (CP-SAT, kümülatif kısıt).
remat=k: en çok k değer ikinci kez hesaplanabilir (+1 komut her biri); her kullanıcı iki kopyadan birini seçer.
exact(rec, st, tg, L, R, tl, remat) -> (program | None, durum)."""
import collections, sys, random
sys.path.insert(0, '/mnt/project-files/santa2026')

def exact(rec, st, tg, L, R=48, tl=60, remat=0, workers=4, hint=None):
    from ortools.sat.python import cp_model
    from validate import run
    stset = set(st); vals = list(rec)
    nusers = collections.Counter()
    for v in vals:
        for x in set(rec[v][1:]): nusers[x] += 1
    cands = [v for v in vals if nusers[v] >= 2] if remat else []
    nodes = [(v, 0) for v in vals] + [(v, 1) for v in cands]
    n = len(nodes)
    m = cp_model.CpModel()
    d = {nd: m.NewIntVar(1, n, "") for nd in nodes}
    pres = {nd: (m.NewConstant(1) if nd[1] == 0 else m.NewBoolVar("")) for nd in nodes}
    if cands: m.Add(sum(pres[(v, 1)] for v in cands) <= remat)
    sel = {}
    cset = set(cands)
    for un in nodes:
        op, a, b = rec[un[0]]
        for x in {a, b}:
            if x in stset: continue
            if x in cset:
                s0, s1 = m.NewBoolVar(""), m.NewBoolVar("")
                if un[1] == 0: m.Add(s0 + s1 == 1)
                else:
                    m.Add(s0 + s1 == 1).OnlyEnforceIf(pres[un]); m.Add(s0 + s1 == 0).OnlyEnforceIf(pres[un].Not())
                m.AddImplication(s1, pres[(x, 1)])
                sel[(un, x, 0)] = s0; sel[(un, x, 1)] = s1
                m.Add(d[(x, 0)] < d[un]).OnlyEnforceIf(s0); m.Add(d[(x, 1)] < d[un]).OnlyEnforceIf(s1)
            else:
                s0 = pres[un]; sel[(un, x, 0)] = s0
                m.Add(d[(x, 0)] < d[un]).OnlyEnforceIf(s0)
    m.AddAllDifferent(list(d.values()))
    cons_of = collections.defaultdict(list)
    for (un, x, c), s in sel.items(): cons_of[(x, c)].append((un, s))
    def gated(un, s):
        if un[1] == 0 and (s is pres[un]): return d[un]
        t = m.NewIntVar(0, n, ""); m.Add(t == d[un]).OnlyEnforceIf(s); m.Add(t == 0).OnlyEnforceIf(s.Not()); return t
    ivs = []
    for nd in nodes:
        t0 = m.NewIntVar(2, n + 1, ""); m.Add(t0 == d[nd] + 1)
        z = [gated(un, s) for un, s in cons_of[nd]]
        e = m.NewIntVar(2, n + 1, ""); m.AddMaxEquality(e, z + [t0])
        sz = m.NewIntVar(1, n, ""); m.Add(sz == e - d[nd])
        ivs.append(m.NewIntervalVar(d[nd], sz, e, "") if nd[1] == 0 else m.NewOptionalIntervalVar(d[nd], sz, e, pres[nd], ""))
    for s_ in stset:
        z = []
        for un in nodes:
            if s_ in rec[un[0]][1:]: z.append(d[un] if un[1] == 0 else gated(un, pres[un]))
        if not z: continue
        e = m.NewIntVar(0, n, ""); m.AddMaxEquality(e, z)
        ivs.append(m.NewIntervalVar(0, e, e, ""))
    m.AddCumulative(ivs, [1] * len(ivs), R)
    if cands: m.Minimize(sum(pres[(v, 1)] for v in cands))
    if hint:
        for i, v in enumerate(hint):
            if (v, 0) in d: m.AddHint(d[(v, 0)], i + 1)
    s = cp_model.CpSolver(); s.parameters.max_time_in_seconds = tl; s.parameters.num_workers = workers
    r = s.Solve(m); name = s.StatusName(r)
    if r not in (cp_model.OPTIMAL, cp_model.FEASIBLE): return None, name
    live = sorted((nd for nd in nodes if s.Value(pres[nd])), key=lambda nd: s.Value(d[nd]))
    # adım dizisi: (düğüm, op, işlenen düğümleri)
    seq = []
    for nd in live:
        op, a, b = rec[nd[0]]
        def ref(x):
            if x in stset: return ("s", x)
            if x in cset: return (x, 1) if s.Value(sel[(nd, x, 1)]) else (x, 0)
            return (x, 0)
        seq.append((nd, op, ref(a), ref(b)))
    prog = alloc_nodes(seq, st, R)
    if prog is None: return None, name + "/alloc"
    ok = run(prog, st, tg, L)[0]
    return (prog if ok else None), name + ("" if ok else "/invalid")

def alloc_nodes(seq, st, R=48):
    last = {}
    for i, (nd, op, x, y) in enumerate(seq): last[x] = i; last[y] = i
    reg = {}; free = []
    for i, v in enumerate(st):
        if ("s", v) in last and ("s", v) not in reg: reg[("s", v)] = i
        else: free.append(i)
    free += list(range(len(st), R))
    prog = []
    for i, (nd, op, x, y) in enumerate(seq):
        if x not in reg or y not in reg: return None
        ra, rb = reg[x], reg[y]
        for z in {x, y}:
            if last.get(z) == i: free.append(reg.pop(z))
        if not free: return None
        r = free.pop()
        prog.append([op, ra, rb, r])
        if last.get(nd, -1) > i: reg[nd] = r
        else: free.append(r)
    return prog

def anneal_min(rec, order, st, R, iters, seed):
    from apply_sav import overflow
    rng = random.Random(seed); order = list(order); cur = overflow(rec, order, st, R); best = (cur, order)
    users = collections.defaultdict(set)
    for v in order:
        op, a, b = rec[v]; users[a].add(v); users[b].add(v)
    T = 1.0
    for it in range(iters):
        if cur == 0: return order, 0
        pos = {v: i for i, v in enumerate(order)}
        v = rng.choice(order); i = pos[v]; op, a, b = rec[v]
        lo = max([pos[x] for x in (a, b) if x in pos], default=-1) + 1
        hi = min([pos[u] for u in users[v]], default=len(order)) - 1
        if hi <= lo: continue
        j = rng.randint(lo, hi)
        if j == i: continue
        o2 = order[:i] + order[i + 1:]; o2.insert(j, v)
        new = overflow(rec, o2, st, R)
        if new <= cur or rng.random() < 0.03:
            order, cur = o2, new
            if cur < best[0]: best = (cur, list(order))
    return best[1], best[0]

