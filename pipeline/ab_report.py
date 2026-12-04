"""TPU A/L/B deneyi ve Kaggle hız çarpanı raporu (furkan'ın 2026-12-04 ölçüm tasarımı).
Kullanım: python3 -I ab_report.py [tpu_sessions_dir] [cpu_bench_dir]
  tpu_sessions_dir: /mnt/project-files/santa2026/tpu_sessions (update.sh her TPU oturumunun özetini buraya arşivler)
  cpu_bench_dir:    /mnt/project-files/santa2026/cpu_bench (5 CPU kernelinin 0242 ölçümleri, k<i>_*.json)
Çıktı (stdout):
  1) Hız: TPU sabit bulmaca (1..222 işçi) toplam adım/s; 5 CPU kernelinin 4 işçili toplamı; çarpan = TPU en iyi / CPU toplamı.
     Karışık kuyruk: 222'nin net getirisi = ek işçilerin toplamı - ortak 112 işçinin kaybı.
  2) Oturum başına: ortak kümelerde grup başına adım, I0'a göre kazanç, yeni küme / 1e9 adım, L+B'nin A'ya eklediği benzersiz kazanç.
  3) Oturumlar arası: her (bulmaca, değer kümesi) için bütün oturumlarda ona ulaşan gruplar birleştirilir (bilinen kümelere yeniden
     ulaşmalar dahil); en az bir oturumda arşive yeni girmiş kümeler arasında "L veya B buldu, A hiç bulmadı" sayısı."""
import csv, json, sys, glob, os, collections
TS = sys.argv[1] if len(sys.argv) > 1 else "/mnt/project-files/santa2026/tpu_sessions"
CB = sys.argv[2] if len(sys.argv) > 2 else "/mnt/project-files/santa2026/cpu_bench"
sess = sorted(d for d in glob.glob(os.path.join(TS, "*")) if os.path.isdir(d))
print(f"TPU oturumları: {len(sess)}")

# 1) hız
cpu = {}
for f in sorted(glob.glob(os.path.join(CB, "k*_*.json"))):   # kernel başına en son ölçüm
    k = os.path.basename(f).split("_")[0]
    try: cpu[k] = json.load(open(f))
    except Exception: pass
cpu_total = sum(max((r["total_prop_s"] for r in v if r["workers"] > 1), default=0) for v in cpu.values())
print(f"\n== Hız ==\nCPU kernelleri: {len(cpu)} ölçüm, 4 işçili toplam = {cpu_total:,} adım/s")
for d in sess:
    try: b = json.load(open(os.path.join(d, "bench.json")))
    except Exception: continue
    same = b["same"] if isinstance(b, dict) else b
    best = max(same, key=lambda r: r["total_prop_s"])
    print(f"[{os.path.basename(d)}] sabit bulmaca: " + ", ".join(f"W={r['workers']}: {r['total_prop_s']:,} ({r['per_proc_prop_s']:,}/süreç)" for r in same))
    if cpu_total: print(f"  çarpan = {best['total_prop_s']:,} / {cpu_total:,} = {best['total_prop_s'] / cpu_total:.1f}x (en iyi W={best['workers']})")
    if isinstance(b, dict) and b.get("mixed_summary"):
        m = b["mixed_summary"]
        print(f"  karışık: toplam 112={m['total_at_112']:,}, toplam {b['mixed'][-1]['workers']}={m['total_at_jobs']:,}; ortak 112: {m['common112_at_112']:,} -> {m['common112_at_jobs']:,}; "
              f"ek işçiler {m['extra_procs_at_jobs']:,}; net getiri {m.get('net_gain_jobs_vs_112', m['extra_procs_at_jobs'] - (m['common112_at_112'] - m['common112_at_jobs'])):,} adım/s")

# 2) oturum başına
print("\n== Oturum başına (ortak kümeler) ==")
for d in sess:
    try: ab = json.load(open(os.path.join(d, "abstats.json")))
    except Exception: continue
    print(f"[{os.path.basename(d)}] I0 toplam {ab['I0_total']:,} -> {ab['total']:,}; küme boyları {ab['set_sizes']}")
    for n in ("A&B", "A&L", "A&L&B"):
        row = ab["sets"].get(n)
        if not row: continue
        sc = row["score"]
        print(f"  {n}: A tek başına {sc['A_alone']:,}, birleşik {sc['merged']:,}, L+B benzersiz kazanç {sc['LB_unique_gain']}, soy kazancı {sc['gain_by_lineage']}")
        for g in ("A", "L", "B"):
            x = row[g]
            print(f"    {g}: iş {x['items']}, adım {x['steps_G']}G, I0'a göre kazanç {x['gain_vs_I0']} ({x['gain_puzzles']} bulmaca), I0'a ulaşan {x['reached_I0_puzzles']}, "
                  f"yeni küme {x['new_value_sets']} ({x['new_vs_per_1e9_steps']}/1e9 adım)")
        if row.get("new_sets"): print(f"    yeni kümeler: {row['new_sets']}")

# 3) oturumlar arası küme birleştirme
G = collections.defaultdict(set); NEW = set()
for d in sess:
    f = os.path.join(d, "reached_sets.csv")
    if not os.path.exists(f): continue
    for r in csv.DictReader(open(f)):
        key = (r["id"], r["vs"]); G[key] |= set(r["groups"])
        if r.get("new") == "1": NEW.add(key)
if G:
    def cnt(keys):
        gs = [G[k] for k in keys]
        return {"yeni küme": len(gs), "A buldu": sum(1 for g in gs if g & {"A", "H"}), "L buldu": sum(1 for g in gs if "L" in g),
                "B buldu": sum(1 for g in gs if "B" in g), "L/B buldu, A hiç bulmadı": sum(1 for g in gs if g & {"L", "B"} and not g & {"A", "H"}),
                "yalnız L": sum(1 for g in gs if g == {"L"}), "yalnız B": sum(1 for g in gs if g == {"B"})}
    print("\n== Oturumlar arası (en az bir oturumda arşive yeni giren kümeler, ulaşan gruplar birleşik) ==")
    print(" ", cnt(NEW))
    # ilk keşif (furkan 12-04): kümeye en erken (oturum, tur) anında ulaşan gruplar. Aynı turda birden çok grup = berabere.
    # "L/B önce, A sonra" ile "L/B buldu, A hiç bulmadı" ayrı okunur; ikincisinin zamanla azalması A'nın sonradan yetiştiğini gösterir.
    first = {}
    for si, d in enumerate(sess):
        f = os.path.join(d, "events.jsonl")
        if not os.path.exists(f): continue
        for line in open(f):
            try: e = json.loads(line)
            except Exception: continue
            key = (e["id"], e.get("vs"))
            if key not in NEW or e["len"] > e["best"]: continue
            t = (si, e["r"]); g = "A" if e["g"] in ("A", "H") else e["g"]
            if key not in first or t < first[key][0]: first[key] = (t, {g})
            elif t == first[key][0]: first[key][1].add(g)
    c = collections.Counter()
    for key, (t, gs) in first.items():
        lb, a = bool(gs & {"L", "B"}), "A" in gs
        if lb and a: c["aynı turda A ve L/B"] += 1
        elif a: c["ilk A"] += 1
        elif lb: c["ilk L/B, A sonra ulaştı" if G[key] & {"A", "H"} else "ilk L/B, A hiç ulaşmadı"] += 1
    print("  ilk keşif:", dict(c))
