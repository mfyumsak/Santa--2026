"""collect.py'nin hızlı sürümü: dosya md5 + program metni tekilleştirme, dosyalar 4 süreçte paralel.
Kullanım: python -I collect2.py puzzles.csv best.csv out.jsonl MAXEX filelist.txt [procs]"""
import csv, json, sys, hashlib, collections, os
from multiprocessing import Pool
csv.field_size_limit(1 << 30)
pz, bestf, outf, maxex, flist = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
NP = int(sys.argv[6]) if len(sys.argv) > 6 else 4
P = {r["id"]: r for r in csv.DictReader(open(pz))}
INFO = {k: (json.loads(r["starting_values"]), set(json.loads(r["targets"])), int(r["value_limit"])) for k, r in P.items()}
BEST = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(bestf))}
BL = {k: len(v) for k, v in BEST.items()}

def edges_of(k, prog):
    st, T, L = INFO[k]
    reg = [None] * 48
    for i, v in enumerate(st): reg[i] = v
    need = set(T) - set(st); out = []
    for ins in prog:
        if not (isinstance(ins, list) and len(ins) == 4): return None
        op, a, b, d = ins
        if op not in ("+", "-", "*", "/") or not all(type(x) is int and 0 <= x < 48 for x in (a, b, d)): return None
        x, y = reg[a], reg[b]
        if x is None or y is None: return None
        if op == "+": r = x + y
        elif op == "-": r = x - y
        elif op == "*": r = x * y
        else:
            if y == 0 or x % y: return None
            r = x // y
        if r <= 0 or r > L: return None
        reg[d] = r; need.discard(r)
        if op in "+*" and x > y: x, y = y, x
        out.append((op, x, y, r))
    return None if need else out

def work(files):
    E = collections.defaultdict(set); SIG = collections.defaultdict(set); seenp = set(); nprog = 0
    for f in files:
        try:
            for r in csv.DictReader(open(f)):
                k = (r.get("id") or "").split("@")[0]
                if k not in P: continue
                s = r.get("program") or ""
                if s.count("[") - 1 > BL[k] + maxex: continue
                hp = hash((k, s))
                if hp in seenp: continue
                seenp.add(hp)
                try: prog = json.loads(s)
                except Exception: continue
                if not isinstance(prog, list) or len(prog) > BL[k] + maxex: continue
                e = edges_of(k, prog)
                if e is None: continue
                nprog += 1
                E[k].update(e); SIG[k].add(hashlib.md5(repr(sorted(set(x[3] for x in e))).encode()).hexdigest())
        except Exception as ex:
            print("skip", f, ex, file=sys.stderr)
    return dict(E), dict(SIG), nprog

if __name__ == "__main__":
    files = [l.strip() for l in open(flist) if l.strip()]
    seen = set(); uniq = []
    for f in files:
        try:
            st = os.stat(f); h = hashlib.md5(open(f, "rb").read()).hexdigest()
        except Exception: continue
        if h in seen: continue
        seen.add(h); uniq.append(f)
    print("files", len(files), "unique", len(uniq), file=sys.stderr, flush=True)
    chunks = [uniq[i::NP * 8] for i in range(NP * 8)]
    E = collections.defaultdict(set); SIG = collections.defaultdict(set); tot = 0
    for k, p in BEST.items():
        e = edges_of(k, p); E[k].update(e); SIG[k].add(hashlib.md5(repr(sorted(set(x[3] for x in e))).encode()).hexdigest())
    with Pool(NP) as pl:
        for e, s, n in pl.imap_unordered(work, chunks):
            tot += n
            for k, v in e.items(): E[k] |= v
            for k, v in s.items(): SIG[k] |= v
    with open(outf, "w") as o:
        for k in sorted(P):
            o.write(json.dumps({"k": k, "best": BL[k], "nsig": len(SIG[k]), "edges": sorted(E[k])}, separators=(",", ":")) + "\n")
    ns = [len(SIG[k]) for k in P]; ne = [len(E[k]) for k in P]
    print("programs parsed", tot, "distinct value-sets", sum(ns), "puzzles with >1", sum(1 for x in ns if x > 1), "edges total", sum(ne))
