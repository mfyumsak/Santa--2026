"""Arşiv: tüm CSV'lerden (public çıktılar, eski anlık görüntüler, bizim EQ alternatifleri) her bulmaca için
geçerli programların değer-etiketli üretici kenarlarını topla. Kullanım:
python -I collect.py puzzles.csv best.csv out.jsonl MAXEX file1.csv file2.csv ..."""
import csv, json, sys, hashlib, collections
csv.field_size_limit(1 << 30)
pz, bestf, outf, maxex = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
files = sys.argv[5:]
P = {r["id"]: r for r in csv.DictReader(open(pz))}
INFO = {k: (json.loads(r["starting_values"]), set(json.loads(r["targets"])), int(r["value_limit"])) for k, r in P.items()}
BEST = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(bestf))}
BL = {k: len(v) for k, v in BEST.items()}
E = collections.defaultdict(set); SIG = collections.defaultdict(set)

def edges_of(k, prog):
    st, T, L = INFO[k]
    if len(prog) > 4096: return None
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
            if x % y: return None
            r = x // y
        if r <= 0 or r > L: return None
        reg[d] = r; need.discard(r)
        if op in "+*" and x > y: x, y = y, x
        out.append((op, x, y, r))
    return None if need else out

def add(k, prog):
    if k not in P or len(prog) > BL[k] + maxex: return
    e = edges_of(k, prog)
    if e is None: return
    E[k].update(e); SIG[k].add(hashlib.md5(repr(sorted(set(r for *_, r in e))).encode()).hexdigest())

for k, p in BEST.items(): add(k, p)
seen = set(); nf = 0
for f in files:
    try: h = hashlib.md5(open(f, "rb").read()).hexdigest()
    except Exception: continue
    if h in seen: continue
    seen.add(h); nf += 1
    try:
        for r in csv.DictReader(open(f)):
            k = (r.get("id") or "").split("@")[0]
            if k not in P: continue
            try: prog = json.loads(r["program"])
            except Exception: continue
            add(k, prog)
    except Exception as ex:
        print("skip", f, ex, file=sys.stderr)
with open(outf, "w") as o:
    for k in sorted(P):
        o.write(json.dumps({"k": k, "best": BL[k], "nsig": len(SIG[k]), "edges": sorted(E[k])}, separators=(",", ":")) + "\n")
ns = [len(SIG[k]) for k in P]; ne = [len(E[k]) for k in P]
print("files", nf, "puzzles", len(P), "distinct programs total", sum(ns), "puzzles with >1", sum(1 for x in ns if x > 1), "edges total", sum(ne))
