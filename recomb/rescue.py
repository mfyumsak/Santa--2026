"""48 register'a sığmayan kısa DAG'ları kurtar (fikir 4): güçlü sığdırma + yeniden hesaplama (remat).
Girdi: extract.py DUMP jsonl satırları {k, cur, rec, order}. Remat kopyası anahtarı -v (değerler pozitif).
Kullanım: python rescue.py puzzles.csv dump.jsonl out_prog.csv [procs]"""
import sys, csv, json, random, collections, time
sys.path.insert(0, '/home/user/santa--2026/cone')
csv.field_size_limit(1 << 30)
from multiprocessing import Pool
sys.path.insert(0, '/home/user/santa--2026/recomb')
from sched_exact import anneal_min
pz, dump, outf = sys.argv[1:4]
NP = int(sys.argv[4]) if len(sys.argv) > 4 else 4
P = {r["id"]: r for r in csv.DictReader(open(pz))}

def try_fit(rec, order, st, tg, L):
    from apply_sav import fit
    from vio import allocate
    from validate import run
    got = fit(rec, order, st, tg, L, tries=30)
    if got: return got[1]
    o = order
    for sd in range(4):
        o2, ov = anneal_min(rec, o, st, 48, 15000, sd)
        if ov == 0:
            prog = allocate([(rec[v][0], rec[v][1], rec[v][2], v) for v in o2], st)
            if prog and run(prog, st, tg, L)[0]: return prog
        o = o2
    return None

def remat_moves(rec, order, st, R):
    """Her (değer, bölme noktası) için kopya ekleyip taşmayı ölç; en iyi birkaçını döndür."""
    from apply_sav import overflow
    pos = {v: i for i, v in enumerate(order)}
    users = collections.defaultdict(list)
    for v in order:
        op, a, b = rec[v]
        for x in {a, b}: users[x].append(v)
    res = []
    for v in order:
        if v < 0 or (-v) in rec: continue
        us = sorted(users[v], key=lambda u: pos[u])
        if len(us) < 2: continue
        for sp in range(1, len(us)):
            if pos[us[sp]] - pos[us[sp - 1]] < 3: continue
            late = us[sp:]
            rec2 = dict(rec); c = -v; rec2[c] = rec[v]
            for u in late:
                op, a, b = rec2[u]; rec2[u] = (op, c if a == v else a, c if b == v else b)
            o2 = [x for x in order]; o2.insert(pos[late[0]], c)
            res.append((overflow(rec2, o2, st, R), v, sp, rec2, o2))
    res.sort(key=lambda t: t[0])
    return res

def work(line):
    from apply_sav import overflow
    D = json.loads(line); k = D["k"]; cur = D["cur"]; p = P[k]
    st = json.loads(p["starting_values"]); tg = json.loads(p["targets"]); L = int(p["value_limit"])
    rec = {int(v): tuple(x) for v, x in D["rec"].items()}; order = D["order"]
    t0 = time.time(); log = []
    prog = try_fit(rec, order, st, tg, L)
    if prog: return k, cur, len(rec), prog, ["fit"]
    o, ov = anneal_min(rec, order, st, 48, 20000, 7); log.append(("ov0", ov))
    B = cur - len(rec) - 1
    beam = [(ov, rec, o)]
    for nr in range(1, B + 1):
        nxt = []
        for _, r, oo in beam:
            for ov2, v, sp, r2, o2 in remat_moves(r, oo, st, 48)[:6]:
                o3, ov3 = anneal_min(r2, o2, st, 48, 4000, nr)
                nxt.append((ov3, r2, o3))
        if not nxt: break
        nxt.sort(key=lambda t: t[0]); beam = nxt[:4]
        log.append((nr, beam[0][0]))
        for ovb, r, oo in beam:
            if ovb <= 2:
                prog = try_fit(r, oo, st, tg, L)
                if prog and len(prog) < cur: return k, cur, len(rec), prog, log
        if time.time() - t0 > 900: break
    return k, cur, len(rec), None, log

if __name__ == "__main__":
    lines = open(dump).read().splitlines()
    best = {}
    with Pool(NP) as pl:
        for k, cur, pool, prog, log in pl.imap_unordered(work, lines):
            print(k, "cur", cur, "pool", pool, "rescued", len(prog) if prog else None, log, flush=True)
            if prog and len(prog) < best.get(k, (cur + 1, None))[0]: best[k] = (len(prog), prog)
    with open(outf, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for k, (n, prog) in sorted(best.items()): w.writerow([k, json.dumps(prog, separators=(",", ":"))])
    print("rescued", len(best), "gain", sum(json.loads(l)["cur"] - best[json.loads(l)["k"]][0] for l in lines if json.loads(l)["k"] in best and True) if best else 0)
