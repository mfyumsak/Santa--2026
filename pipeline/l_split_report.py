"""L adaylarını iki türe ayırıp karşılaştır (furkan, 2026-12-07): c = önceden CPU soyuna verilmiş (lin_walked.txt'de),
p = "önceki CPU ataması saptanamadı" (CPU programlarının bir kısmı elimizde olmadığından gerçekten taze olanların ÜST sınırı).
Yalnız iki türün de bulunduğu bulmacalarda, yalnız tamamlanmış işlerle (jobs.jsonl level=completed; kesik işler ayrı sayılır):
  - tamamlanan iş başına doğrulanmış net komut kazancı (I0 - bitiş uzunluğu, kernel her sonucu replay ile doğrular)
  - milyar adım başına yalnız o türün bulduğu yeni değer kümesi (events.jsonl new_vs; A, B, H ve diğer L türü bulmadıysa)
Girdi: tpu_sessions/<oturum>/{jobs,events}.jsonl ve tpu_inputs/<itme>/status.csv (tpu_unwalk.py yazar; done dosyası oturum adını tutar).
Kullanım: python3 -I l_split_report.py [oturum ...]   (varsayılan: jobs.jsonl'i olan bütün oturumlar)"""
import csv, json, glob, os, sys
from collections import defaultdict, Counter
ROOT = "/mnt/project-files/santa2026"
PUSH = {open(d + "done").read().strip(): d for d in glob.glob(f"{ROOT}/tpu_inputs/*/") if os.path.exists(d + "done")}
names = sys.argv[1:] or sorted(os.path.basename(os.path.dirname(f)) for f in glob.glob(f"{ROOT}/tpu_sessions/*/jobs.jsonl"))
for sn in names:
    sd = f"{ROOT}/tpu_sessions/{sn}"; inp = PUSH.get(sn)
    if not inp or not os.path.exists(inp + "status.csv") or not os.path.exists(f"{sd}/jobs.jsonl"): print(sn, "eksik girdi (status.csv / jobs.jsonl)"); continue
    typ = {}   # (id, grup, yuva) -> tür
    for r in csv.DictReader(open(inp + "status.csv")):
        if r["i"] != "": typ[(r["id"], r["g"], int(r["i"]))] = ("L" + (r["src"] or "?")) if r["g"] == "L" else r["g"]
    def T(pid, g, i): return typ.get((pid, g, int(i)), g) if g in "LB" else g
    jobs = [json.loads(l) for l in open(f"{sd}/jobs.jsonl")]
    both = defaultdict(set)
    for j in jobs:
        if j["g"] == "L" and j["level"] == "completed": both[j["id"]].add(T(j["id"], "L", j["i"]))
    common = {k for k, s in both.items() if {"Lc", "Lp"} <= s}
    st = defaultdict(lambda: {"jobs": 0, "steps": 0, "gain": 0, "gain_jobs": 0, "cut": 0})
    for j in jobs:
        if j["id"] not in common: continue
        t = T(j["id"], j["g"], j["i"]); x = st[t]
        if j["level"] != "completed": x["cut"] += 1; continue
        x["jobs"] += 1; x["steps"] += j["steps"] or 0
        if j["end_len"] is not None and j["end_len"] < j["I0"]: x["gain"] += j["I0"] - j["end_len"]; x["gain_jobs"] += 1
    who = defaultdict(set)
    for l in open(f"{sd}/events.jsonl"):
        e = json.loads(l)
        if e["id"] in common and e.get("new_vs"): who[(e["id"], e["vs"])].add(T(e["id"], e["g"], e["i"]))
    only = Counter(next(iter(s)) for s in who.values() if len(s) == 1)
    print(f"{sn}: iki L türünün de tamamlanmış işi olan bulmaca {len(common)}")
    for t in sorted(st):
        x = st[t]
        print(f"  {t:3s} tamamlanan iş {x['jobs']:5d}  kesik {x['cut']:4d}  adım {x['steps'] / 1e9:7.2f} milyar  net kazanç {x['gain']} ({x['gain_jobs']} iş)"
              f"  iş başına {x['gain'] / max(1, x['jobs']):.4f}  yalnız bu türün yeni kümesi {only[t]}  /1e9 adım {only[t] / max(1e-9, x['steps'] / 1e9):.1f}")
