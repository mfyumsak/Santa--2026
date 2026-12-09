"""TPU v5e-8 VM sürümü (224 vCPU, 2026-12-04 ölçümü): tüm bulmacalar tek kernelde. Santa 2026: goodpjw2008'in açık kaynak (Apache-2.0)
triwalk motoru (değer kümesi üzerinde tavlama, goodpjw2008/santa-2026-dag-lns-programs) bizim programlarımız üzerinde, turlar halinde.
Oturum başında ölçüm (bench.json): sabit bulmacada 1..222 işçi ve 112/222 işçi karışık bulmaca (Kaggle hız çarpanı için).
A/L/B deneyi (furkan, 2026-12-04): A = en iyiden yeni tohumlar, L = eşit uzunlukta en farklı alternatifler, B = 1 uzun en farklı programlar;
turda bulmaca başına her gruba bir iş. Çıktı: submission.csv (yalnız doğrulanmış kısalmalar), history.json, abstats.json (ortak kümelerde
grup başına adım, I0'a göre kazanç, yeni değer kümesi / 1e9 adım, L+B'nin A'ya eklediği benzersiz kazanç), abpuz.csv, events.jsonl, linv.csv, cur.csv."""
import csv, json, os, subprocess, random, time, hashlib
from pathlib import Path
csv.field_size_limit(10**9)
SHARD = 0
NSHARD = int(os.environ.get("NSHARD", 1))   # >1 yalnız yerel kısa denemede
T0 = time.time(); BUDGET = float(os.environ.get("BUDGET", 8.3 * 3600))
TPER = float(os.environ.get("TPER", 120.0))   # 2026-12-06: iki oturum da ~1,8 saatte dışarıdan kesildi; 240 sn ile tur 52 dk sürüyordu, kesilen tur boşa gidiyordu. 120 sn = ~24 dk tur
CFG = ["--rb 0.85 --deep 0.4 --pu0 0.02 --pu1 0.0005",
       "--cap 2 --T 0.2 --rb 0.85 --deep 0.4 --pu0 0.02 --pu1 0.0005",
       "--cap 1 --T 0.2 --rb 0.85 --deep 0.4",
       "--cap 3 --T 0.2 --rb 0.85 --deep 0.2 --pu0 0.01 --pu1 0.0005"]
# Colab (furkan 2026-12-08): aynı sürücü SANTA_INP/SANTA_WORK, NOBENCH, TRI_GROUPS, JOBS, CHUNK, ROUND_HOOK ile Colab Pro çalışma ortamında da koşar;
# Kaggle'da hiçbiri tanımlı değil, davranış aynı.
INP = Path(os.environ.get("SANTA_INP", "/kaggle/input")); WORK = Path(os.environ.get("SANTA_WORK", "/kaggle/working")); WORK.mkdir(parents=True, exist_ok=True)
GROUPS = os.environ.get("TRI_GROUPS", "AHL")   # bash GROUPS değişkenini yok sayar: TRI_GROUPS. furkan 2026-12-09: B kaldırıldı (6 oturumda 0 kazanç, A&B yeni küme 6,8 / 1e9 adım vs L 139); kısalan turlar A/H/L'ye gider

def pick(name, prefer=""):
    hits = sorted(INP.rglob(name))
    pref = [h for h in hits if prefer in str(h)]
    return (pref or hits)[0]

PUZ = pick("puzzles.csv", "santa-2026"); SRC = next(iter(sorted(INP.rglob("triwalk.cpp"))), None); BEST = pick("best.csv", "santa2026-best-programs")
print("inputs:", PUZ, SRC, BEST, flush=True)
P = {r["id"]: r for r in csv.DictReader(open(PUZ))}
B = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(BEST))}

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
            if a % b: return False
            v = a // b
        else: return False
        if not 1 <= v <= L: return False
        regs[d] = v; need.discard(v)
    return not need

assert all(replay(P[k], B[k]) for k in P), "başlangıç programları geçersiz"
def total(): return sum(len(B[k]) for k in P)
print("start total", total(), flush=True)
exe = WORK / "triwalk"
try:
    if SRC is None: raise FileNotFoundError("triwalk.cpp yok")
    subprocess.run(["g++", "-std=c++20", "-O3", "-march=native", "-o", str(exe), str(SRC)], check=True)
except Exception as e:   # TPU imajında derleyici yoksa: aynı kaynaktan derlenmiş statik ikili (özel dataset)
    import shutil
    print("g++ yok, statik ikili", e, flush=True)
    shutil.copy(pick("triwalk_static", "santa2026-best-programs"), exe); os.chmod(exe, 0o755)
jobs = int(os.environ.get("JOBS", 0)) or max(4, (os.cpu_count() or 4) - 2)
print("jobs", jobs, flush=True)
mine = [k for k in sorted(P)[SHARD::NSHARD] if len(B[k]) >= 20]
try:
    HOT = set(open(pick("hot.txt", "santa2026-best-programs")).read().split())
except Exception:
    HOT = set()
try:   # 2026-11-30: whole-set rounds gave ~0 (2 in 10.6 h x 4 kernels) while hot puzzles gave 2 in 2.4 h on one kernel:
    H24 = [k for k in sorted(P) if k in set(open(pick("hot24.txt", "santa2026-best-programs")).read().split()) and len(B[k]) >= 20]
    if False and len(H24) >= 2 * NSHARD:   # TPU: tüm bulmacalar
        mine = H24[SHARD::NSHARD]   # only puzzles that changed in the last 24 h, sharded
        TPER = 600.0   # 2026-11-30: 150 s on hot puzzles gave 0 in two rounds; try longer anneals
        print("hot24 mode", len(H24), flush=True)
except Exception as e:
    print("no hot24.txt", e, flush=True)
print("puzzles", len(mine), "hot", len(HOT), flush=True)
CUR = {k: B[k] for k in mine}   # walking state (equal-length variants continue the walk)
try:   # walking state saved by the previous run (cur.csv), used only if it is valid and as short as best
    nc = 0
    for r in csv.DictReader(open(pick("cur.csv", "santa2026-best-programs"))):
        k = r["id"]
        if k in CUR:
            prog = json.loads(r["program"])
            if len(prog) == len(B[k]) and prog != B[k] and replay(P[k], prog): CUR[k] = prog; nc += 1
    print("cur.csv variants", nc, flush=True)
except Exception as e:
    print("no cur.csv", e, flush=True)
if os.environ.get("CUR_EXTRA") and Path(os.environ["CUR_EXTRA"]).exists():   # Colab: önceki Colab koşusunun kendi yürüyüş durumu (yeniden başlatınca kaldığı yerden)
    nc = 0
    for r in csv.DictReader(open(os.environ["CUR_EXTRA"])):
        k = r["id"]
        if k in CUR:
            prog = json.loads(r["program"])
            if len(prog) == len(B[k]) and prog != CUR[k] and replay(P[k], prog): CUR[k] = prog; nc += 1
    print("CUR_EXTRA variants", nc, flush=True)

def enc(pid, prog, g="A"):
    p = P[pid]; st = json.loads(p["starting_values"]); T = json.loads(p["targets"])
    head = ["P", f"{pid}#{g}", str(len(st)), *map(str, st), str(len(T)), *map(str, T), p["value_limit"], p["registers"], str(len(prog))]
    return " ".join(head) + "\n" + "".join(f"{o} {i} {j} {d}\n" for o, i, j, d in prog)

def write_out():
    with open(WORK / "submission.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for pid in sorted(P): w.writerow([pid, json.dumps(B[pid], separators=(",", ":"))])
    with open(WORK / "linv.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for i, (pid, prog) in enumerate(LINV): w.writerow([f"{pid}@v{i}", json.dumps(prog, separators=(",", ":"))])
    with open(WORK / "cur.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "program"])
        for pid in sorted(CUR): w.writerow([pid, json.dumps(CUR[pid], separators=(",", ":"))])

BENCH_PID = "scored_0242"   # sabit ölçüm bulmacası (150 komut, 2026-12-04); 5 CPU kerneli de aynısını ölçer -> Kaggle hız çarpanı
def run_bench(tag, W, inputs):
    """W süreç, 40 sn; süreç s, inputs[s] bulmacasını işler. Süreç başı prop/s (triwalk öneri adımı/sn) listesi döner."""
    d = WORK / f"bench_{tag}{W}"; d.mkdir(exist_ok=True)
    for s in range(W): (d / f"in{s}.txt").write_text(enc(inputs[s], B[inputs[s]], "Z0"))
    t = time.time()
    procs = [subprocess.Popen(f"{exe} --time 40 --seed {s + 1} --verbose {CFG[0]} < {d}/in{s}.txt > {d}/out{s}.txt 2> {d}/log{s}.txt", shell=True) for s in range(W)]
    for pr in procs: pr.wait()
    props = []
    for s in range(W):
        v = None
        for line in open(d / f"log{s}.txt"):
            if "prop/s" in line:
                try: v = int(line.split("prop/s")[1].split()[0])
                except Exception: pass
        props.append(v)
    for f in d.glob("*.txt"): f.unlink()
    return props, round(time.time() - t, 1)
def bench():
    """Ölçekleme ölçümü (furkan 2026-12-04). 1) aynı bulmaca, W = 1/28/56/112/jobs: toplam ve süreç başı prop/s.
    2) gerçek kuyruğa benzer karışım: W = 112 ve jobs, her süreç farklı bulmaca; ilk 112 bulmaca iki koşuda ortak."""
    res = {"same": [], "mixed": []}
    for W in sorted({1, 28, 56, 112, jobs}):
        pr, wall = run_bench("same", W, [BENCH_PID] * W); ok = [x for x in pr if x is not None]
        res["same"].append({"puzzle": BENCH_PID, "len": len(B[BENCH_PID]), "workers": W, "wall_s": wall, "per_proc_prop_s": round(sum(ok) / max(1, len(ok))), "total_prop_s": sum(ok), "n": len(ok)})
        print("bench same", res["same"][-1], flush=True)
    pool = sorted(k for k in mine if len(B[k]) >= 40); random.Random(7).shuffle(pool)
    for W in sorted({112, jobs}):
        if W > len(pool): continue
        pr, wall = run_bench("mixed", W, pool[:W]); c = [x for x in pr[:112] if x is not None]
        res["mixed"].append({"workers": W, "wall_s": wall, "total_prop_s": sum(x for x in pr if x is not None), "first112_total_prop_s": sum(c),
                             "extra_total_prop_s": sum(x for x in pr[112:] if x is not None), "first112_mean_prop_s": round(sum(c) / max(1, len(c))),
                             "per_puzzle": dict(zip(pool[:W], pr))})
        print("bench mixed", {k: v for k, v in res["mixed"][-1].items() if k != "per_puzzle"}, flush=True)
    if len(res["mixed"]) == 2:   # aynı 112 bulmacadaki süreç başı yavaşlamayla tahmini toplam hız oranı (jobs / 112)
        a, b = res["mixed"]; res["mixed_ratio_est"] = round(b["workers"] * b["first112_mean_prop_s"] / max(1, a["workers"] * a["first112_mean_prop_s"]), 3)
        # furkan 12-04: yan yana oku: tüm kuyruğun toplamı ve ortak 112 bulmacanın toplam hızı (ek 110 işçi devreye girince ne değişti)
        res["mixed_summary"] = {"total_at_112": a["total_prop_s"], "total_at_jobs": b["total_prop_s"], "common112_at_112": a["first112_total_prop_s"],
                                "common112_at_jobs": b["first112_total_prop_s"], "extra_procs_at_jobs": b["extra_total_prop_s"],
                                # net getiri = ek işçilerin ürettiği - ortak 112 işçinin kaybettiği
                                "net_gain_jobs_vs_112": b["extra_total_prop_s"] - (a["first112_total_prop_s"] - b["first112_total_prop_s"])}
    (WORK / "bench.json").write_text(json.dumps(res, indent=1))
try:
    if os.environ.get("NOBENCH") != "1": bench()
except Exception as e: print("bench failed", e, flush=True)

LINV = []
# 2026-12-04 A/L/B deneyi (furkan). Her bulmacada ortak başlangıç uzunluğu I0 = oturum başındaki en iyi uzunluk.
#  A: en iyi programdan (yürüyüş durumu CUR) yeni tohumlarla.   L: aynı uzunlukta, ara değer kümesi en farklı alternatifler (lin0.csv).
#  B: 1 komut uzun, ara değer kümesi en farklı programlar (lin1.csv).   H: hot.txt bulmacalarına A'nın ikinci yuvası (karşılaştırmaya girmez).
# Eşit bütçe: her turda bulmaca başına A 1 iş, L 1 iş (adaylar arasında sırayla), B 1 iş; süre ve ayar karışımı aynı.
I0 = {k: len(B[k]) for k in P}
TAGS = {}   # (bulmaca, grup) -> yuva sırasıyla kaynak etiketleri; yuva programı yürüyüşle değişse de etiket başlangıcınındır
def tagof(k, g, i):
    t = TAGS.get((k, g), [])
    return t[i] if i < len(t) else ""
def load_starts(name, ex):
    out, seen = {}, set()
    for nm in name:
        try:
            for r in csv.DictReader(open(pick(nm, "santa2026-best-programs"))):
                k = r["id"].split("@")[0]
                if k not in P or k not in MINE or r["program"] in seen: continue
                prog = json.loads(r["program"])
                if len(prog) == len(B[k]) + ex and prog != B[k] and replay(P[k], prog):
                    out.setdefault(k, []).append(prog); seen.add(r["program"])
                    TAGS.setdefault((k, "B" if ex else "L"), []).append(r["id"].split("@")[1][:1] if "@" in r["id"] else "")   # lin_plus1 kaynak etiketi (c/f/g/e/t)
        except Exception as e:
            print("no", nm, e, flush=True)
    return out
MINE = set(mine)
SL = load_starts(["lin0.csv", "lin.csv"], 0)   # lin.csv: CPU soy havuzunun taze dış alternatifleri (varsa)
SB = load_starts(["lin1.csv"], 1)
if "L" not in GROUPS: SL = {}
if "B" not in GROUPS: SB = {}
print("L starts", sum(map(len, SL.values())), "puzzles", len(SL), "| B starts", sum(map(len, SB.values())), "puzzles", len(SB), flush=True)

def values(pid, prog):
    p = P[pid]; st = json.loads(p["starting_values"]); reg = list(st) + [None] * (int(p["registers"]) - len(st)); out = set()
    for op, a, b, d in prog:
        x, y = reg[a], reg[b]
        v = x + y if op == "+" else x - y if op == "-" else x * y if op == "*" else x // y
        reg[d] = v; out.add(v)
    return out
def vs_hash(vs): return hashlib.md5(",".join(map(str, sorted(vs))).encode()).hexdigest()[:12]   # pipeline/lin_plus1.py ile aynı
SEEN = {k: set() for k in P}   # oturum başı referansı (sabit): arşivde görülmüş eşit uzunlukta değer kümeleri (vs_seen.txt) + girdiler
try:
    for line in open(pick("vs_seen.txt", "santa2026-best-programs")):
        t = line.split()
        if len(t) == 2 and t[0] in SEEN: SEEN[t[0]].add(t[1])
except Exception as e:
    print("no vs_seen.txt", e, flush=True)
for k in P: SEEN[k].add(vs_hash(values(k, B[k])))
for k in CUR: SEEN[k].add(vs_hash(values(k, CUR[k])))
for k, qs in SL.items():
    for q in qs: SEEN[k].add(vs_hash(values(k, q)))
print("seen value sets", sum(map(len, SEEN.values())), flush=True)

GR = ("A", "L", "B", "H")
ST = {}    # (pid, grup) -> {"items", "steps", "min", "eq", "newvs"}
def acc(pid, g): return ST.setdefault((pid, g), {"items": 0, "steps": 0, "min": None, "eq": 0, "newvs": 0})
ORIG = {k: "A" for k in P}   # CUR'un (A'nın yürüyüş durumunun) hangi gruptan geldiği: L/B kısaltmasından devam eden A işinin kazancı L/B'ye yazılır
CRED = {}  # (pid, grup) -> bu grubun soyundan bulunan en kısa uzunluk
REACHED = {}  # (pid, değer kümesi hash) -> ulaşan gruplar: bilinen kümelere yeniden ulaşmalar DAHİL (oturumlar arası birleştirme için)
FOUND = {}  # (pid, değer kümesi hash) -> {"len", "groups": bulan gruplar, bulma sırasıyla}; yalnız oturum başı arşivde olmayanlar
EV = open(WORK / "events.jsonl", "a")
# furkan 12-07: her deneme oturum/tur/işçi/sıra kimliğiyle; olay kaydı (events.jsonl) yalnız eşit/kısa sonuç bulan işleri yazar,
# jobs.jsonl ise HER işi yazar: level = completed (log'da bitiş satırı) / stepped (süre dolunca öldürülen o anki iş) / assigned (başlamadı)
JOBS = open(WORK / "jobs.jsonl", "a")
SETS = {"all": set(P), "A": MINE, "A&L": MINE & set(SL), "A&B": MINE & set(SB), "A&L&B": MINE & set(SL) & set(SB)}

def abstats():
    out = {"I0_total": sum(I0[k] for k in P), "total": total(), "set_sizes": {n: len(s) for n, s in SETS.items()}, "sets": {}}
    for n, S in SETS.items():
        row = {}
        for g in GR:
            it = sp = gi = gp = eq0 = nv = 0
            for k in S:
                x = ST.get((k, g))
                if not x: continue
                it += x["items"]; sp += x["steps"]; nv += x["newvs"]
                if x["min"] is not None:
                    if x["min"] < I0[k]: gi += I0[k] - x["min"]; gp += 1
                    if x["min"] <= I0[k]: eq0 += 1
            row[g] = {"items": it, "steps_G": round(sp / 1e9, 2), "gain_vs_I0": gi, "gain_puzzles": gp, "reached_I0_puzzles": eq0, "new_value_sets": nv,
                      "new_vs_per_1e9_steps": round(nv / (sp / 1e9), 2) if sp else None}
        # skora katkı: A soyunun tek başına ulaştığı en iyi vs. hepsinin birleşimi (bulmaca başına)
        a_alone = sum(min([I0[k]] + [CRED[(k, g)] for g in ("A", "H") if (k, g) in CRED]) for k in S)
        merged = sum(min(len(B[k]), I0[k]) for k in S)
        fs = [set(v["groups"]) for (k, _), v in FOUND.items() if k in S]
        row["new_sets"] = {"total": len(fs), "found_by_A": sum(1 for g in fs if g & {"A", "H"}), "found_by_L": sum(1 for g in fs if "L" in g),
                           "found_by_B": sum(1 for g in fs if "B" in g), "LB_not_A": sum(1 for g in fs if g & {"L", "B"} and not g & {"A", "H"}),
                           "only_L": sum(1 for g in fs if g == {"L"}), "only_B": sum(1 for g in fs if g == {"B"}), "A_not_LB": sum(1 for g in fs if g <= {"A", "H"})}
        row["score"] = {"I0": sum(I0[k] for k in S), "A_alone": a_alone, "merged": merged, "LB_unique_gain": a_alone - merged,
                        "gain_by_lineage": {g: sum(I0[k] - CRED[(k, g)] for k in S if (k, g) in CRED and CRED[(k, g)] < I0[k]) for g in GR}}
        out["sets"][n] = row
    (WORK / "abstats.json").write_text(json.dumps(out, indent=1))
    with open(WORK / "abpuz.csv", "w", newline="") as f:   # oturumlar arası birleştirme için ham tablo
        w = csv.writer(f); w.writerow(["id", "I0", "final", "group", "items", "steps", "min", "eq", "newvs", "lineage_min"])
        for (k, g), x in sorted(ST.items()): w.writerow([k, I0[k], len(B[k]), g, x["items"], x["steps"], x["min"], x["eq"], x["newvs"], CRED.get((k, g))])
    with open(WORK / "found_sets.csv", "w", newline="") as f:   # oturumlar arası: hangi yeni küme hangi gruplarca bulundu
        w = csv.writer(f); w.writerow(["id", "vs", "len", "groups"])
        for (k, vh), v in sorted(FOUND.items()): w.writerow([k, vh, v["len"], "".join(v["groups"])])
    with open(WORK / "reached_sets.csv", "w", newline="") as f:   # yeni + bilinen: pipeline/ab_report.py oturumları bununla birleştirir
        w = csv.writer(f); w.writerow(["id", "vs", "len", "groups", "new"])
        for (k, vh), v in sorted(REACHED.items()): w.writerow([k, vh, v["len"], "".join(v["groups"]), int((k, vh) in FOUND)])
    return out

write_out(); hist = []; rnd = 0; tper = TPER
while True:
    remaining = BUDGET - (time.time() - T0)
    items = [(k, CUR[k], "A", 0) for k in mine if len(CUR[k]) == len(B[k])]
    CH = int(os.environ.get("CHUNK", 0))   # Colab (az çekirdek): A işleri turda dönen CH bulmacalık dilim, tur ~1,5 sa kalsın (Kaggle: 0 = hepsi)
    if CH and len(items) > CH: o = ((int(T0 // float(os.environ.get("CHUNK_SLOT", 5760))) + rnd) * CH) % len(items); items = (items + items)[o:o + CH]   # dilim saatle döner: yeniden başlatma aynı dilimi baştan yürümesin
    items += [(k, CUR[k], "H", 0) for k in sorted(MINE & HOT)] if "H" in GROUPS else []
    for k, qs in SL.items():   # L: hâlâ en iyiyle aynı uzunluktaki adaylar, turda bir tane (sırayla)
        act = [i for i, q in enumerate(qs) if len(q) == len(B[k])]
        if act: i = act[rnd % len(act)]; items.append((k, qs[i], "L", i))
    for k, qs in SB.items():   # B: en iyiden en fazla 1 uzun adaylar, İKİ TURDA bir tane (sırayla)
        # furkan 12-07 kuralı: genişletilmiş B listesinin ilk gerçek koşusunda (oturum 5) yalnız-B 18,5 / 1e9 adım < yalnız-L 29,5 ve
        # B kısaltma getirmedi -> B'nin payının bir kısmı A/L/H'ye: B yalnız çift turlarda (turlar kısalır, aynı sürede daha çok tur)
        act = [i for i, q in enumerate(qs) if len(q) <= len(B[k]) + 1]
        if act and rnd % 2 == 0: i = act[(rnd // 2) % len(act)]; items.append((k, qs[i], "B", i))
    if not items: break
    est = len(items) * tper / jobs
    if est * 1.12 + 300 > remaining:
        tper = (remaining - 600) * jobs / len(items) / 1.12
        if tper < 15: break
        est = len(items) * tper / jobs
    random.shuffle(items)
    d = WORK / f"r{rnd}"; d.mkdir(exist_ok=True); procs = []
    for s in range(jobs):
        (d / f"in{s}.txt").write_text("".join(enc(k, q, f"{g}{i}") for k, q, g, i in items[s::jobs]))
        cfg = CFG[(s + rnd) % len(CFG)]
        cmd = f"{exe} --time {tper:.1f} --seed {random.randrange(1, 10**9)} --verbose {cfg} < {d}/in{s}.txt > {d}/out{s}.txt 2> {d}/log{s}.txt"
        procs.append(subprocess.Popen(cmd, shell=True))
    deadline = time.time() + est * 1.4 + 120
    for pr in procs:
        try: pr.wait(timeout=max(1, deadline - time.time()))
        except subprocess.TimeoutExpired: pr.kill()
    gain = imp = var = 0; gg = {g: 0 for g in GR}; ge = {g: 0 for g in GR}; nvr = {g: 0 for g in GR}
    for s in range(jobs):
        try: logl = (d / f"log{s}.txt").read_text().split("\n")
        except Exception: logl = []
        js = items[s::jobs]; nd = 0
        for line in logl:   # iş başına adım: prop/s x süre (verbose satırı yalnız tamamlanan işler için yazılır)
            if "prop/s" not in line: continue
            t = line.split()
            pid, _, gi = t[0].partition("#")
            if pid not in P or not gi: continue
            try:
                st = int(line.split("prop/s")[1].split()[0]) * tper; x = acc(pid, gi[0]); x["items"] += 1; x["steps"] += st
                if nd < len(js):
                    k0, q0, g0, i0 = js[nd]
                    JOBS.write(json.dumps({"r": rnd, "w": s, "pos": nd, "id": k0, "g": g0, "i": i0, "start_len": len(q0), "start_vs": vs_hash(values(k0, q0)),
                                           "I0": I0[k0], "level": "completed", "steps": int(st), "end_len": int(t[-1]), "tag_ok": t[0] == f"{k0}#{g0}{i0}", "src": tagof(k0, g0, i0)}) + "\n")
                nd += 1
            except Exception: pass
        for j in range(nd, len(js)):
            k0, q0, g0, i0 = js[j]
            JOBS.write(json.dumps({"r": rnd, "w": s, "pos": j, "id": k0, "g": g0, "i": i0, "start_len": len(q0), "start_vs": vs_hash(values(k0, q0)),
                                   "I0": I0[k0], "level": "stepped" if j == nd else "assigned", "steps": None, "end_len": None, "src": tagof(k0, g0, i0)}) + "\n")
        L = (d / f"out{s}.txt").read_text().split("\n"); k = 0
        while k < len(L):
            t = L[k].split()
            if len(t) == 4 and t[0] in ("R", "V") and t[1].split("#")[0] in P:
                pid, _, gi = t[1].partition("#"); n = int(t[3]); grp = gi[:1] or "A"; idx = int(gi[1:] or 0)
                if k + 1 + n > len(L): break
                try: prog = [[o, int(i), int(j), int(dd)] for o, i, j, dd in (L[k + 1 + q].split() for q in range(n))]
                except ValueError: prog = None
                k += n + 1
                if not prog or not replay(P[pid], prog): continue
                x = acc(pid, grp); x["min"] = n if x["min"] is None else min(x["min"], n)
                lin = ORIG[pid] if grp in ("A", "H") else grp
                CRED[(pid, lin)] = min(CRED.get((pid, lin), n), n)
                # oturum başı arşivde olmayan eşit (ya da kısa) değer kümesi. Sıra bağımsız (furkan 12-04): aynı yeni kümeyi bulan HER grup
                # bir kez sayılır; hangi grupların bulduğu FOUND'da tutulur (L/B'nin bulup A'nın bulamadığı kümeler abstats'ta).
                vh = vs_hash(values(pid, prog)); new = len(prog) <= len(B[pid]) and vh not in SEEN[pid]
                if len(prog) <= len(B[pid]):
                    rg = REACHED.setdefault((pid, vh), {"len": n, "groups": []})
                    if grp not in rg["groups"]: rg["groups"].append(grp)
                if new:
                    fg = FOUND.setdefault((pid, vh), {"len": n, "groups": []})
                    if grp not in fg["groups"]: fg["groups"].append(grp); x["newvs"] += 1; nvr[grp] += 1
                EV.write(json.dumps({"r": rnd, "id": pid, "g": grp, "i": idx, "start": int(t[2]), "len": n, "I0": I0[pid], "best": len(B[pid]), "lineage": lin, "vs": vh, "new_vs": new, "src": tagof(pid, grp, idx)}) + "\n")
                if len(prog) < len(B[pid]):
                    gg[grp] += len(B[pid]) - len(prog)
                    gain += len(B[pid]) - len(prog); imp += 1; B[pid] = prog; CUR[pid] = prog; ORIG[pid] = lin
                    if grp == "L": SL[pid][idx] = prog
                    if grp == "B": SB[pid][idx] = prog
                    print("improved", pid, len(prog), "group", grp, "lineage", lin, flush=True)
                elif len(prog) == len(B[pid]):
                    ge[grp] += 1; x["eq"] += 1
                    if grp in ("L", "B"): LINV.append((pid, prog)); (SL if grp == "L" else SB)[pid][idx] = prog   # yürüyüş kendi ucundan sürer
                    elif pid in CUR: CUR[pid] = prog; var += 1
                elif grp == "B" and len(prog) == len(B[pid]) + 1: SB[pid][idx] = prog
            else: k += 1
    EV.flush(); JOBS.flush(); write_out(); ab = abstats()
    hist.append({"round": rnd, "tper": round(tper, 1), "items": len(items), "items_by_group": {g: sum(1 for it in items if it[2] == g) for g in "AHLB"}, "improved": imp, "gain": gain, "variants": var, "gain_by_group": gg, "equal_by_group": ge,
                 "new_vs_by_group": nvr, "LB_unique_gain_common": ab["sets"]["A&B"]["score"]["LB_unique_gain"], "total": total(), "elapsed_h": round((time.time() - T0) / 3600, 2)})
    (WORK / "history.json").write_text(json.dumps(hist, indent=1))
    print(hist[-1], flush=True)
    if os.environ.get("ROUND_HOOK"): subprocess.Popen(os.environ["ROUND_HOOK"], shell=True)   # Colab: tur sonuçlarını özel veri setine yükle
    for f in d.glob("*.txt"): f.unlink()   # 222 işçinin tur dosyaları çıktıyı şişirmesin (sonuçlar events.jsonl'de)
    rnd += 1
print("final total", total(), flush=True)
