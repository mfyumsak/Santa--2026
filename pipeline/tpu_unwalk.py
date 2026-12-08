"""TPU oturumuna verilip hiç yürünmemiş L/B başlangıçlarını yeniden seçilebilir yap (furkan, 2026-12-07).

tpu_push.sh bir oturuma verilen lin0.csv (L), lin1.csv (B) ve lin.csv (L'nin ikinci kısmı) programlarını itme anında
lin0_walked.txt / lin1_walked.txt'ye yazar ve girdinin kopyasını $ROOT/tpu_inputs/<itme>/ altına koyar (version = kernel sürümü).
Oturumlar dışarıdan kesildiği için bir kısmı hiç çalışmaz. Bu betik her başlangıç yuvası (bulmaca, grup, sıra no i) için kanıt düzeyini bulur:
  completed  tamamlanmış bir turda yürüdü (tur r'de yuva r % n yürür; tamamlanmış C turda i < C olan her yuva yürümüştür)
             ya da kesilen turda log'da bitiş satırı (prop/s) var
  stepped    kesilen turda işçinin o an yürüttüğü iş (adım attı, bitiş kaydı yok)
  assigned   kesilen turda sıraya konmuş ama başlamamış
  never      hiç atanmamış (kernel filtresine takıldı ya da sırası gelmedi)
Not: events.jsonl yalnız eşit/kısa sonuç bulan işleri yazar; sonuçsuz biten işler orada görünmez, kanıt olarak kullanılmaz.
Kesilen turun ham dosyaları (rN/in*.txt, log*.txt) kernel sürümünün çıktısında kalır; bir kez indirilip
tpu_sessions/<oturum>/cut_jobs.csv'ye (işçi, sıra, bulmaca, grup, i, düzey, başlangıç değer kümesi) özetlenir.
assigned/never olanların karması walked dosyasından silinir, programı $ROOT/tpu_unrun.csv'ye eklenir (reseed lin_plus1'e verir).
Her itmenin yuva tablosu tpu_inputs/<itme>/status.csv'ye yazılır. Aday kimliği (bulmaca, başlangıç değer kümesi): yürümüş ya da
henüz sonucu gelmemiş oturuma verilmiş adayların kümeleri lin{0,1}_walked_vs.txt'ye yazılır; lin_plus1 aynı kümeyi (program metni
farklı olsa da) yeniden seçmez.
Oturum eşlemesi: itme zamanından sonraki ilk tpu_sessions/<aagg_SSDD> arşivi; o arşiv bir sonraki itmeden (tpu_log.txt) sonraysa
oturumdan sonuç gelmemiştir ve itmenin tüm başlangıçları 'never' sayılır. İşlenen itme 'done' dosyasıyla işaretlenir.
Kullanım: python3 -I tpu_unwalk.py   (update.sh TPU arşivinden sonra çağırır)"""
import csv, json, hashlib, os, glob, sys, subprocess, tempfile, shutil
from collections import defaultdict, Counter
from datetime import datetime
csv.field_size_limit(1 << 30)
ROOT = "/mnt/project-files/santa2026"; KN = "mfurkanyumsak/santa2026-triwalk-private-tpu"
sys.path.insert(0, ROOT)
from validate import run
P = {r["id"]: r for r in csv.DictReader(open(f"{ROOT}/data/puzzles.csv"))}
def h(p): return hashlib.md5(json.dumps(p, separators=(",", ":")).encode()).hexdigest()[:16]
def vsh(pid, prog):   # kerneldeki ve lin_plus1'deki vs_hash ile aynı
    p = P[pid]; st = json.loads(p["starting_values"]); reg = list(st) + [None] * (int(p["registers"]) - len(st)); out = set()
    for op, a, b, d in prog:
        x, y = reg[a], reg[b]
        v = x + y if op == "+" else x - y if op == "-" else x * y if op == "*" else x // y
        reg[d] = v; out.add(v)
    return hashlib.md5(",".join(map(str, sorted(out))).encode()).hexdigest()[:12]
def valid(pid, prog):
    p = P[pid]
    try: return bool(run(prog, json.loads(p["starting_values"]), json.loads(p["targets"]), int(p["value_limit"]))[0])
    except Exception: return False

def sessions():   # aynı oturumun ikinci kez arşivlenmiş kopyası (events.jsonl aynı) sonraki itmeye eşlenmesin
    out, seen = [], set()
    for t, d in sorted((datetime.strptime("2026" + os.path.basename(d), "%Y%m%d_%H%M"), d) for d in glob.glob(f"{ROOT}/tpu_sessions/[0-9]*_[0-9]*")):
        e = f"{d}/events.jsonl"; m = hashlib.md5(open(e, "rb").read()).hexdigest() if os.path.exists(e) else d
        if m not in seen: seen.add(m); out.append((t, d))
    return out
SES = sessions()
PUSHES = []   # tpu_log.txt: "YYYY-MM-DD HH:MM push"
for line in open(f"{ROOT}/tpu_log.txt") if os.path.exists(f"{ROOT}/tpu_log.txt") else []:
    t = line.split()
    if len(t) >= 3 and t[2] == "push": PUSHES.append(datetime.strptime(t[0] + " " + t[1], "%Y-%m-%d %H:%M"))

def parse_rounds(d):
    """Kesilen turun işçi dosyalarından iş tablosu. İşçi işlerini sırayla yürütür; log'daki prop/s satırı = bitmiş iş."""
    rd = sorted(glob.glob(f"{d}/r[0-9]*/"), key=lambda x: int(os.path.basename(x.rstrip("/"))[1:]))
    if not rd: return []
    d = rd[-1]; rnd = int(os.path.basename(d.rstrip("/"))[1:]); rows = []
    for f in sorted(glob.glob(f"{d}in*.txt"), key=lambda x: int(os.path.basename(x)[2:-4])):
        s = int(os.path.basename(f)[2:-4]); lines = open(f).read().split("\n"); jobs = []; q = 0
        while q < len(lines):
            t = lines[q].split()
            if t and t[0] == "P":
                n = int(t[-1]); jobs.append((t[1], [[o, int(a), int(b), int(c)] for o, a, b, c in (lines[q + 1 + z].split() for z in range(n))])); q += n + 1
            else: q += 1
        lg = f"{d}log{s}.txt"; ndone = sum(1 for l in open(lg) if "prop/s" in l) if os.path.exists(lg) else 0
        for j, (tag, prog) in enumerate(jobs):
            pid, _, gi = tag.partition("#")
            if pid not in P or not gi: continue
            rows.append({"round": rnd, "worker": s, "pos": j, "id": pid, "g": gi[0], "i": int(gi[1:] or 0),
                         "level": "completed" if j < ndone else "stepped" if j == ndone else "assigned",
                         "start_len": len(prog), "start_vs": vsh(pid, prog), "start_hash": h(prog),
                         "program": json.dumps(prog, separators=(",", ":")) if j > ndone and gi[0] in "LB" else ""})   # başlamamış işin programı: geri verilebilsin
    return rows

CJ = ["round", "worker", "pos", "id", "g", "i", "level", "start_len", "start_vs", "start_hash", "program"]
def cut_jobs(ses, ver):
    f = f"{ses}/cut_jobs.csv"
    if not os.path.exists(f):
        if not ver: return None
        tmp = tempfile.mkdtemp(prefix="tpucut_")
        r = subprocess.run(["timeout", "1800", "kaggle", "kernels", "output", f"{KN}/{ver}", "-p", tmp, "--file-pattern",
                            r"^r[0-9]+/(in|log)[0-9]+\.txt$", "--page-size", "200", "-q"], capture_output=True, text=True)
        rows = parse_rounds(tmp) if r.returncode == 0 else None
        shutil.rmtree(tmp, ignore_errors=True)
        if rows is None: print("TPU UNWALK: kesilen tur dosyaları indirilemedi", ver, r.stderr[-200:]); return None
        with open(f, "w", newline="") as fo:
            w = csv.DictWriter(fo, fieldnames=CJ); w.writeheader(); w.writerows(rows)
    out = {}
    for r in csv.DictReader(open(f)):
        k = (r["id"], r["g"], int(r["i"])); lv = r["level"]
        if out.get(k) != "completed" and not (out.get(k) == "stepped" and lv == "assigned"): out[k] = lv
    return out

def slots(inp, I0, C, cut, CB=None):   # CB: B işi olan tamamlanmış tur sayısı (12-08'den beri B iki turda bir; eski oturumlarda = C)
    """Kernelin load_starts sırasıyla (lin0 + lin.csv = L, lin1 = B) her satıra yuva no ve kanıt düzeyi ver."""
    out = []
    for g, files, ex in (("B", ["lin1"], 1), ("L", ["lin0", "lin"], 0)):
        idx = defaultdict(int); seen = set()
        for f in files:
            if not os.path.exists(f"{inp}{f}.csv"): continue
            for r in csv.DictReader(open(f"{inp}{f}.csv")):
                k = r["id"].split("@")[0]; s = r["program"] or ""
                prog = json.loads(s) if s else None   # boş program = yeniden kurulmuş satır (program kayıp), yalnız sıra için
                sfx = r["id"].split("@")[1][:1] if "@" in r["id"] else ""   # lin_plus1: c = önceden CPU soyuna verilmiş, p = CPU ataması saptanamadı
                row = {"file": f, "id": k, "g": g, "i": "", "src": sfx, "status": "never", "len": len(prog) if prog else "", "vs": vsh(k, prog) if prog and k in P else "",
                       "hash": h(prog) if prog else "", "program": s}
                if k in I0 and (prog is None or (s not in seen and len(prog) == I0[k] + ex and valid(k, prog))):
                    i = idx[k]; idx[k] += 1; seen.add(s); row["i"] = i
                    row["status"] = "completed" if i < (C if g == "L" or CB is None else CB) else cut.get((k, g, i), "never") if cut is not None else "unknown"
                out.append(row)
    return out

UN = f"{ROOT}/tpu_unrun.csv"
have = set()
if os.path.exists(UN):
    for r in csv.DictReader(open(UN)): have.add(h(json.loads(r["program"])))
tot = Counter()
for inp in sorted(glob.glob(f"{ROOT}/tpu_inputs/*/")):
    name = os.path.basename(inp.rstrip("/"))
    if os.path.exists(inp + "done"): continue
    pushed = datetime.strptime(name, "%Y-%m-%d_%H%M")
    ver = open(inp + "version").read().strip() if os.path.exists(inp + "version") else ""
    nxt = next((t for t in PUSHES if t > pushed), None)
    ses = next(((t, d) for t, d in SES if t > pushed), None)
    if nxt and (not ses or ses[0] > nxt): sname, I0, C, CB, cut = "yok", {}, 0, 0, {}   # sonuç gelmedi: hepsi never
    elif not ses or not os.path.exists(f"{ses[1]}/history.json"): print("TPU UNWALK: bekliyor", name); continue
    else:
        sname = os.path.basename(ses[1]); HH = json.load(open(f"{ses[1]}/history.json")); C = len(HH)
        CB = sum(1 for r in HH if r.get("items_by_group", {"B": 1}).get("B", 0) > 0)   # eski oturumlar: alan yok -> her tur B
        I0 = {r["id"]: int(r["I0"]) for r in csv.DictReader(open(f"{ses[1]}/abpuz.csv"))}
        cut = cut_jobs(ses[1], ver)
        if cut is None and ver: continue   # indirme başarısız: sonraki çalıştırmada yeniden dene
    rows = slots(inp, I0, C, cut, CB)
    with open(inp + "status.csv", "w", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=["file", "id", "g", "i", "src", "status", "len", "vs", "hash"], extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    # programı yeniden kurulamamış satırlar: kesilen turda sıraya konup başlamamış ilk atamaların programı iş dosyasından alınır
    known = {r["hash"] for r in rows if r["hash"]}
    extra = {"lin1": [], "lin0": []}
    if sname != "yok" and os.path.exists(f"{ses[1]}/cut_jobs.csv"):
        for r in csv.DictReader(open(f"{ses[1]}/cut_jobs.csv")):
            if r.get("program") and r["level"] == "assigned" and r["g"] in "LB" and int(r["i"]) >= C and r["start_hash"] not in known:
                extra["lin1" if r["g"] == "B" else "lin0"].append({"id": r["id"], "hash": r["start_hash"], "program": r["program"]})
    for f in ("lin1", "lin0"):   # lin.csv satırları CPU havuzunun; onların walked listesine dokunulmaz
        wf = f"{ROOT}/{f}_walked.txt"; wl = set(open(wf).read().split()) if os.path.exists(wf) else set()
        rel = [r for r in rows if r["file"] == f and r["status"] in ("assigned", "never") and r["program"]] + [r for r in extra[f] if r["hash"] in wl]
        hs = {r["hash"] for r in rel}
        if hs and os.path.exists(wf):
            keep = [x for x in open(wf).read().split() if x not in hs]
            tmp = wf + ".tmp"; open(tmp, "w").write("".join(x + "\n" for x in keep)); os.replace(tmp, wf)
        new = not os.path.exists(UN)
        with open(UN, "a", newline="") as fo:
            w = csv.writer(fo)
            if new: w.writerow(["id", "program"])
            for r in rel:
                if r["hash"] in have: continue
                have.add(r["hash"]); w.writerow([f"{r['id']}@u{r['hash'][:6]}", r["program"]])
        c = Counter(r["status"] for r in rows if r["file"] == f); tot[f] += len(rel)
        print(f"TPU UNWALK {name} -> {sname} (tamamlanan tur {C}) {f}: " + " ".join(f"{k} {c[k]}" for k in ("completed", "stepped", "assigned", "never", "unknown") if c[k]) + f" | yeniden seçilebilir {len(rel)}" + (f" (iş dosyasından {len(rel) - sum(1 for r in rel if 'file' in r)})" if any('file' not in r for r in rel) else ""))
    open(inp + "done", "w").write(sname + "\n")

# (bulmaca, değer kümesi) kimliğiyle walked: yürümüş + sonucu beklenen oturumlara verilmiş adaylar
WV = {"B": set(), "L": set()}
for inp in sorted(glob.glob(f"{ROOT}/tpu_inputs/*/")):
    if os.path.exists(inp + "status.csv"):
        for r in csv.DictReader(open(inp + "status.csv")):
            if r["vs"] and r["status"] in ("completed", "stepped", "unknown"): WV[r["g"]].add((r["id"], r["vs"]))
    else:   # sonucu beklenen itme: hepsi
        for f, g in (("lin1", "B"), ("lin0", "L"), ("lin", "L")):
            if not os.path.exists(f"{inp}{f}.csv"): continue
            for r in csv.DictReader(open(f"{inp}{f}.csv")):
                k = r["id"].split("@")[0]
                if r["program"] and k in P: WV[g].add((k, vsh(k, json.loads(r["program"]))))
for f in glob.glob(f"{ROOT}/tpu_sessions/*/cut_jobs.csv"):   # kesilen turda yürüyen her başlangıç (program metni walked'da olmasa da)
    for r in csv.DictReader(open(f)):
        if r["g"] in "LB" and r["level"] in ("completed", "stepped"): WV[r["g"]].add((r["id"], r["start_vs"]))
for g, f in (("B", "lin1"), ("L", "lin0")):
    tmp = f"{ROOT}/{f}_walked_vs.txt.tmp"; open(tmp, "w").write("".join(f"{k} {v}\n" for k, v in sorted(WV[g]))); os.replace(tmp, f"{ROOT}/{f}_walked_vs.txt")
print("TPU UNWALK toplam yeniden seçilebilir", dict(tot), "| walked_vs B", len(WV["B"]), "L", len(WV["L"]))
