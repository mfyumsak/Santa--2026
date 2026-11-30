"""Register-wall değer kümeleri (yusuketogashi dataset, Apache-2.0): bilinen en iyiden 1 kısa tam değer kümeleri,
48 register'a sıralanamamış. Üretici seçimi + sıralama ile sığdırmayı dene.
Kullanım: python wall.py puzzles.csv register_wall.csv out.jsonl [secs_per_puzzle] [ids...]"""
import sys, csv, json, random, collections, time
sys.path.insert(0, '/home/user/santa--2026/cone'); sys.path.insert(0, '/home/user/santa--2026/opt')
sys.path.insert(0, '/mnt/project-files/santa2026')
csv.field_size_limit(1 << 30)
from multiprocessing import Pool
pz, wf, outf = sys.argv[1:4]
SECS = float(sys.argv[4]) if len(sys.argv) > 4 else 300
IDS = sys.argv[5:]
P = {r["id"]: r for r in csv.DictReader(open(pz))}
W = {r["id"]: json.loads(r["values"]) for r in csv.DictReader(open(wf))}

def work(k):
    from apply_sav import derive_all, fit, anneal_fit, overflow, list_sched, rev_sched
    from vio import allocate
    from validate import run
    p = P[k]; st = json.loads(p["starting_values"]); tg = json.loads(p["targets"]); L = int(p["value_limit"])
    stset = set(st); vals = [v for v in W[k] if v not in stset]
    S = set(vals) | stset
    D = {v: derive_all(v, S - {v}, L) for v in vals}
    info = {"k": k, "n": len(vals), "inst": len(W[k]), "noprod": sum(1 for v in vals if not D[v]),
            "tmiss": sum(1 for t in tg if t not in S)}
    rng = random.Random(hash(k) & 0xffff); t0 = time.time(); best = None; tries = 0
    while time.time() - t0 < SECS:
        tries += 1
        # rastgele ileri kapanış: her adımda türetilebilir bir değer ekle, üreticisini seç
        C = set(stset); rec = {}; order = []; rem = set(vals); mode = tries % 3
        use = collections.Counter()
        while rem:
            cand = [(v, [d for d in D[v] if d[1] in C and d[2] in C]) for v in rem]
            cand = [(v, ds) for v, ds in cand if ds]
            if not cand: break
            v, ds = rng.choice(cand) if mode != 2 else min(cand, key=lambda c: (len(c[1]), rng.random()))
            if mode == 0: d = rng.choice(ds)
            else: d = max(ds, key=lambda d: (use[d[1]] + use[d[2]], rng.random()))
            rec[v] = d; order.append(v); C.add(v); rem.discard(v); use[d[1]] += 1; use[d[2]] += 1
        if rem: info["stuck"] = len(rem); break
        ov = overflow(rec, order, st)
        got = fit(rec, order, st, tg, L, tries=6)
        if not got:
            o = order
            for alt in (list_sched(rec, order, st, slack=3), rev_sched(rec, order, st, slack=3)):
                if alt: o = alt
            o2 = anneal_fit(rec, o, st, iters=20000, seed=tries)
            if o2:
                prog = allocate([(rec[v][0], rec[v][1], rec[v][2], v) for v in o2], st)
                if prog and run(prog, st, tg, L)[0]: got = (o2, prog)
            ov = min(ov, overflow(rec, o, st))
        if best is None or ov < best: best = ov
        if got:
            info.update(ok=True, prog=got[1], tries=tries, secs=round(time.time() - t0)); return info
    info.update(ok=False, tries=tries, best_ov=best); return info

if __name__ == "__main__":
    ids = IDS or sorted(W)
    with Pool(min(4, len(ids))) as pl, open(outf, "a") as f:
        for r in pl.imap_unordered(work, ids):
            print({k: v for k, v in r.items() if k != "prog"}, flush=True)
            f.write(json.dumps(r) + "\n"); f.flush()
