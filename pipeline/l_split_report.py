"""L adaylarını iki türe ayırıp karşılaştır (furkan, 2026-12-07).
Tür: c = daha önce CPU soyuna başlangıç olarak verilmiş (lin_walked.txt); n = verilmemiş ("önceki CPU ataması saptanamadı").
n'nin ince kaynağı: f = açık kaynak, g = GPU EQ alternatifi, e = kendi CPU yürüyüş ucu, t = TPU uç noktası/girdisi (lin_plus1 tag()).
Çapraz düzen: hem c hem n adayı olan bulmacaların yarısı n ile, yarısı c ile başlar; kernel tur r'de r. yuvayı yürütür.
Rapor (yalnız tamamlanmış işler; kesik işler ayrı sayılır):
  1) ortak (planlı) bulmacaların kaçında iki türden de en az bir iş tamamlandı, kola (ilk yuvanın türü) göre
  2) iki türün EŞİT sayıda tamamlanmış işi olan bulmacalarda: iş başına doğrulanmış net komut kazancı (olay kaydındaki replay
     edilmiş en kısa program, oturum başı I0'a göre) ve milyar adım başına yalnız o türün bulduğu yeni değer kümesi
  3) n'nin ince kaynağa göre dökümü
Girdi: tpu_sessions/<oturum>/{jobs,events}.jsonl (kernel, def4284 sonrası) ve tpu_inputs/<itme>/status.csv (tpu_unwalk.py).
Kullanım: python3 -I l_split_report.py [oturum ...]   (varsayılan: jobs.jsonl'i olan bütün oturumlar)"""
import csv, json, glob, os, sys
from collections import defaultdict, Counter
ROOT = "/mnt/project-files/santa2026"
PUSH = {open(d + "done").read().strip(): d for d in glob.glob(f"{ROOT}/tpu_inputs/*/") if os.path.exists(d + "done")}
def kind(src): return "c" if src == "c" else "n"
names = sys.argv[1:] or sorted(os.path.basename(os.path.dirname(f)) for f in glob.glob(f"{ROOT}/tpu_sessions/*/jobs.jsonl"))
for sn in names:
    sd = f"{ROOT}/tpu_sessions/{sn}"; inp = PUSH.get(sn)
    if not os.path.exists(f"{sd}/jobs.jsonl"): print(sn, "jobs.jsonl yok"); continue
    slots = defaultdict(dict)   # bulmaca -> yuva -> etiket (lin0 L yuvaları; lin.csv havuz yuvaları hariç)
    if inp and os.path.exists(inp + "status.csv"):
        for r in csv.DictReader(open(inp + "status.csv")):
            if r["g"] == "L" and r["file"] == "lin0" and r["i"] != "": slots[r["id"]][int(r["i"])] = r.get("src", "")
    jobs = [json.loads(l) for l in open(f"{sd}/jobs.jsonl") if l.strip()]
    for j in jobs:   # kernel etiketi status.csv'den önce gelir
        if j["g"] == "L" and j.get("src") and j["src"] in "cfget": slots[j["id"]].setdefault(j["i"], j["src"])
    plan = {k: kind(v[0]) for k, v in slots.items() if 0 in v and {kind(x) for x in v.values() if x in "cfget"} == {"c", "n"}}
    done = defaultdict(Counter)   # bulmaca -> tür -> tamamlanan iş
    cut = Counter()
    for j in jobs:
        if j["g"] != "L" or j["id"] not in plan: continue
        t = slots[j["id"]].get(j["i"], "")
        if t not in "cfget" or not t: continue
        if j["level"] == "completed": done[j["id"]][kind(t)] += 1
        else: cut[kind(t)] += 1
    print(f"{sn}: çapraz düzenli bulmaca {len(plan)} (n önde {sum(1 for v in plan.values() if v == 'n')}, c önde {sum(1 for v in plan.values() if v == 'c')})")
    for arm in ("n", "c"):
        ks = [k for k, v in plan.items() if v == arm]
        both = sum(1 for k in ks if done[k]["c"] and done[k]["n"])
        print(f"  {arm} önde: {len(ks)} bulmaca, iki türden de en az bir iş tamamlanan {both}, yalnız önde olan tür {sum(1 for k in ks if done[k][arm] and not done[k]['c' if arm == 'n' else 'n'])},"
              f" hiç tamamlanan yok {sum(1 for k in ks if not done[k]['c'] and not done[k]['n'])}")
    print(f"  kesik L işleri (adımı bilinmiyor, sayılmaz): c {cut['c']}, n {cut['n']}")
    bal = {k for k in plan if done[k]["c"] and done[k]["c"] == done[k]["n"]}
    best = {}   # (r, id, i) -> replay edilmiş en kısa uzunluk (olay kaydı yalnız eşit/kısa sonuçları yazar)
    who = defaultdict(set)
    for l in open(f"{sd}/events.jsonl"):
        e = json.loads(l)
        if e["id"] not in bal: continue
        t = (e.get("src") or slots[e["id"]].get(e["i"], "")) if e["g"] == "L" else e["g"]
        if e["g"] == "L":
            key = (e["r"], e["id"], e["i"]); best[key] = min(best.get(key, e["len"]), e["len"])
        if e.get("new_vs"): who[(e["id"], e["vs"])].add(kind(t) if e["g"] == "L" else e["g"])
    only = Counter(next(iter(s)) for s in who.values() if len(s) == 1)
    st = defaultdict(lambda: {"jobs": 0, "steps": 0, "gain": 0, "gain_jobs": 0})
    fine = defaultdict(lambda: {"jobs": 0, "gain": 0})
    for j in jobs:
        if j["g"] != "L" or j["id"] not in bal or j["level"] != "completed": continue
        t = slots[j["id"]].get(j["i"], ""); x = st[kind(t)]
        x["jobs"] += 1; x["steps"] += j["steps"] or 0; fine[t]["jobs"] += 1
        m = best.get((j["r"], j["id"], j["i"]))
        if m is not None and m < j["I0"]: x["gain"] += j["I0"] - m; x["gain_jobs"] += 1; fine[t]["gain"] += j["I0"] - m
    print(f"  dengeli bulmaca (iki türün tamamlanan iş sayısı eşit): {len(bal)}")
    for t in ("c", "n"):
        x = st[t]
        print(f"    {t}: tamamlanan iş {x['jobs']}, adım {x['steps'] / 1e9:.2f} milyar, doğrulanmış net kazanç {x['gain']} ({x['gain_jobs']} iş),"
              f" iş başına {x['gain'] / max(1, x['jobs']):.4f}, yalnız bu türün yeni kümesi {only[t]} ({only[t] / max(1e-9, x['steps'] / 1e9):.1f} / milyar adım)")
    print("    n ince kaynak (iş, kazanç): " + ", ".join(f"{t} {fine[t]['jobs']}/{fine[t]['gain']}" for t in "fget" if fine[t]["jobs"]))
