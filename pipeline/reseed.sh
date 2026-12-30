#!/bin/bash
# update.sh'den SONRA: 4 triwalk kerneli bittiyse (COMPLETE/ERROR), en güncel submission_best.csv + hot.txt + cur.csv
# (önceki çalışmanın yürüyüş durumu) ile private dataset'i güncelle ve kernelleri yeniden başlat. Çalışıyorlarsa çık.
# Gereken: WORK = update.sh'nin aynı çalışmadaki WORK dizini (own_santa2026-triwalk-private-k/cur.csv oradan okunur).
set -e
ROOT=/mnt/project-files/santa2026
REPO=$(cd "$(dirname "$0")/.." && pwd)
DS=$REPO/kaggle_tri/ds; W=${WORK:?WORK gerekli}
[ "${RESEED_FORCE:-0}" = 1 ] || for k in 0 1 2 3 4; do
  for try in 1 2 3 4 5 6 7 8 9 10; do
    s=$(timeout 60 kaggle kernels status mfurkanyumsak/santa2026-triwalk-private-$k 2>&1 | tail -1)
    case "$s" in *"rate limited"*) sleep 60;; *) break;; esac
  done
  case "$s" in *COMPLETE*|*ERROR*|*CANCEL*) ;; *) echo "RESEED SKIP: k$k $s"; exit 0;; esac
done
# hot: son tohumdan beri değişen bulmacalar + kendi hot_log.csv geçmişimizde son 12 saatte değişenler (yusuketogashi havuzu 403, yine de denenir)
mkdir -p $W/yh; timeout 120 kaggle datasets download -d yusuketogashi/santa-2026-frontier-history-pool -f history_changes.csv -p $W/yh >/dev/null 2>&1 || true
python3 -I "$(cd "$(dirname "$0")" && pwd)/len_targets.py" $W 2>&1 | tail -1 || true   # 2026-12-17: $ROOT/len_targets.csv (see below)
python3 -I - "$DS/best.csv" "$ROOT/submission_best.csv" "$W/yh/history_changes.csv" "$DS/hot.txt" "$W" "$DS/cur.csv" "$ROOT/hot_log.csv" <<'PY'
import csv, json, sys, os, glob, datetime
csv.field_size_limit(1 << 30)
old, new, hist, hotf, W, curf, hlog = sys.argv[1:8]
O = {r["id"]: r["program"] for r in csv.DictReader(open(old))}
N = {r["id"]: r["program"] for r in csv.DictReader(open(new))}
hot = {k for k in N if O.get(k) != N[k]}
# 2026-12-10: yusuketogashi geçmiş havuzu en geç 12-05'ten beri 403 (kaldırıldı), hot24 yalnız son tohumdan beri değişenlerdi.
# Yerine kendi geçmişimiz: her tohumda değişen bulmacalar hot_log.csv'ye (ts,id) yazılır; son 12/24 saattekiler hot/hot24'e girer.
now = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M")
new_log = not os.path.exists(hlog)
with open(hlog, "a", newline="") as fo:
    w = csv.writer(fo)
    if new_log: w.writerow(["ts", "id"])
    w.writerows([(now, k) for k in sorted(hot)])
LOG = [(r["ts"], r["id"]) for r in csv.DictReader(open(hlog))]
cut12 = (datetime.datetime.utcnow() - datetime.timedelta(hours=12)).strftime("%Y-%m-%d %H:%M")
hot |= {k for t, k in LOG if t >= cut12 and k in N}
try:
    cut = (datetime.datetime.utcnow() - datetime.timedelta(hours=12)).strftime("%Y-%m-%d %H:%M")
    hot |= {r["id"] for r in csv.DictReader(open(hist)) if r["snapshot_utc"] >= cut and r["id"] in N}
except Exception as e: print("history yok", e)
open(hotf, "w").write("\n".join(sorted(hot)) + "\n"); print("hot", len(hot))
hot24 = set(hot)
cut24l = (datetime.datetime.utcnow() - datetime.timedelta(hours=24)).strftime("%Y-%m-%d %H:%M")
hot24 |= {k for t, k in LOG if t >= cut24l and k in N}
try:
    cut24 = (datetime.datetime.utcnow() - datetime.timedelta(hours=24)).strftime("%Y-%m-%d %H:%M")
    hot24 |= {r["id"] for r in csv.DictReader(open(hist)) if r["snapshot_utc"] >= cut24 and r["id"] in N}
except Exception as e: print("history yok", e)
# 2026-12-29: recent36.txt = puzzles whose best program changed in the last 36 h, newest first (k3/k4 short reheats, slow_run.py)
cut36 = (datetime.datetime.utcnow() - datetime.timedelta(hours=36)).strftime("%Y-%m-%d %H:%M")
last = {}
for t, k in LOG:
    if t >= cut36 and k in N: last[k] = max(t, last.get(k, ""))
open(os.path.join(os.path.dirname(hotf), "recent36.txt"), "w").write("".join(k + "\n" for k in sorted(last, key=lambda k: (last[k], k), reverse=True)))
print("recent36", len(last))
# 2026-12-17: known-shorter puzzles from per-puzzle lengths other teams publish (pipeline/len_targets.py -> len_targets.csv):
# a shorter program provably exists there. The LEN_TOP largest gaps join hot24 (kernel focus), all of them join hot.txt
# (second slot for CPU kernels, x3 weight in the D2 driver). Gaps are recomputed against the new best, so solved ones drop out.
try:
    LT = []
    for r in csv.DictReader(open("/mnt/project-files/santa2026/len_targets.csv")):
        k = r["id"]
        if k in N:
            L = len(json.loads(N[k])); g = L - int(r["known"])
            if g > 0 and L >= 20: LT.append((-g, k))
    LT = [k for _, k in sorted(LT)]
    top = LT[:int(os.environ.get("LEN_TOP", "30"))]
    hot24 |= set(top); hot |= set(LT); open(hotf, "w").write("\n".join(sorted(hot)) + "\n")
    print("len_targets", len(LT), "hot24 +", len(top), "hot", len(hot))
except Exception as e: print("len_targets yok", e)
open(os.path.join(os.path.dirname(hotf), "hot24.txt"), "w").write("\n".join(sorted(hot24)) + "\n"); print("hot24", len(hot24))
# furkan 2026-12-04 ("Evet"): georgymamarin/santa-2026-two-program-lineages open_targets.csv (herkese açık; bulmacaları aile
# tipine göre fazlalığa göre sıralar) ilk 100 bulmaca kernellerde ikinci yuva alır. Yalnız hot.txt'ye eklenir, hot24'e değil
# (hot24 dolarsa k0-k3 yalnız o bulmacalara geçer).
try:
    ot = sorted(glob.glob(os.path.join(W, "ds_georgymamarin_santa-2026-two-program-lineages", "open_targets.csv")))
    rows = sorted(csv.DictReader(open(ot[0])), key=lambda r: float(r["rank"]))
    top = [r["id"] for r in rows if r["id"] in N and len(json.loads(N[r["id"]])) >= 20][:100]
    open("/mnt/project-files/santa2026/open_targets_top100.txt", "w").write("\n".join(top) + "\n")
    hot |= set(top); open(hotf, "w").write("\n".join(sorted(hot)) + "\n"); print("hot + open_targets", len(hot), len(top))
except Exception as e: print("open_targets yok", e)
cur = {}
for f in glob.glob(os.path.join(W, "own_santa2026-triwalk-private-*", "cur.csv")):
    for r in csv.DictReader(open(f)):
        k = r["id"]
        if k in N and len(json.loads(r["program"])) == len(json.loads(N[k])) and r["program"] != N[k]: cur[k] = r["program"]
with open(curf, "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["id", "program"])
    for k in sorted(cur): w.writerow([k, cur[k]])
print("cur", len(cur))
PY
# soy (lineage) havuzu, 2026-12-02: en iyiyle aynı uzunlukta alternatifler (k0-k3 bunlardan yürüyüş başlatır).
# Önce son turda yürünmüş alternatifler (linv.csv), sonra önceki havuz, sonra herkese açık dosyalar; bulmaca başına en fazla 12.
# taze GPU EQ alternatifleri: bekleyen tur bittiyse topla (eq_alts_fresh.csv), havuz kurulduktan sonra yenisini başlat
bash $REPO/pipeline/eq_fresh.sh collect 2>&1 | tail -3 || true
# 2026-12-02: daha önce yürünmüşler atlanır (lin_walked.txt); önce taze dış kaynaklar (herkese açık dosyalar, GPU EQ
# alternatifleri). Kendi uç noktalarımız (linv) 2026-12-03 itibarıyla alınmaz (MAXV=0): 4 turda ~12.000 yürüyüşte 1 kazanç.
# Taze dış alternatif 40'tan azsa kerneller kendi sürekli yürüyüş durumlarına (cur.csv) döner; o mod günde ~1 buluyordu.
{ MAXK=12 MAXV=${MAXV:-0} WALKED=$ROOT/lin_walked.txt timeout 900 python3 -I $REPO/pipeline/lin_pool.py $ROOT/data/puzzles.csv $ROOT/submission_best.csv $W/lin_new.csv \
    $(find $W -name "*.csv" -size +100k ! -name merged.csv ! -name opt.csv ! -name linv.csv ! -name lin_new.csv ! -name cur.csv) \
    $(ls $ROOT/eq_alts_fresh*.csv 2>/dev/null) \
    $(ls $W/own_santa2026-triwalk-private-*/linv.csv $ROOT/local_linv.csv 2>/dev/null) $ROOT/lin_pool.csv | tail -1 \
  && cp $W/lin_new.csv $ROOT/lin_pool.csv \
  && python3 -I -c "
import csv, json, hashlib, sys
csv.field_size_limit(1 << 30)
with open(sys.argv[2], 'a') as f:
    for r in csv.DictReader(open(sys.argv[1])): f.write(hashlib.md5(json.dumps(json.loads(r['program']), separators=(',', ':')).encode()).hexdigest()[:16] + chr(10))
" $ROOT/lin_pool.csv $ROOT/lin_walked.txt; } || echo "lin havuzu güncellenemedi, eskisi kullanılıyor"
[ -f $ROOT/lin_pool.csv ] && cp $ROOT/lin_pool.csv $DS/lin.csv
# 2026-12-04 TPU A/B (furkan): B başlangıçları = 1 komut uzun, ara değer kümesi en farklı programlar (yalnız TPU kerneli okur).
# Bir TPU oturumuna verilenler lin1_walked.txt'ye yazılır (tpu_push.sh), sonraki oturum taze olanları alır.
# Aynı geçişte L başlangıçları (lin0.csv: eşit uzunlukta, değer kümesi en farklı; lin0_walked.txt) ve arşivdeki eşit uzunluk
# değer kümelerinin listesi (vs_seen.txt: kernel "arşive ilk kez giren değer kümesi" sayısını buna göre sayar).
K=3 LINW=$ROOT/lin_walked.txt WALKED=$ROOT/lin1_walked.txt WALKED0=$ROOT/lin0_walked.txt WALKED_VS=$ROOT/lin1_walked_vs.txt WALKED0_VS=$ROOT/lin0_walked_vs.txt OUT0=$DS/lin0.csv SEEN_OUT=$DS/vs_seen.txt timeout 900 python3 -I $REPO/pipeline/lin_plus1.py $ROOT/data/puzzles.csv $ROOT/submission_best.csv $DS/lin1.csv \
    $(find $W -name "*.csv" -size +100k ! -name merged.csv ! -name opt.csv ! -name lin_new.csv) $ROOT/lin_pool.csv $(ls $ROOT/local_linv.csv $ROOT/eq_alts_fresh*.csv $ROOT/tpu_unrun.csv $ROOT/tpu_sessions/*/linv.csv 2>/dev/null) | tail -1 || true
cp $ROOT/len_targets.csv $DS/len_targets.csv 2>/dev/null || true   # 2026-12-17: k3/k4 slow-cooling kernels read it
# 2026-12-20: slow-cooling rotation by past tries. Each k1-k4 log line "targets N ... mine [...]" is one round's jobs; record it
# once (key = kernel + list) in $ROOT/slow_tried.csv (ts,key,id,len) and ship per-puzzle counts as slow_tried.txt (least-tried first).
# 2026-12-21 team merge: a try counts only while the puzzle's best program still has the length it had then (len column), so a
# puzzle whose program changed (teammate file, own gain) is fresh again. Rows before 12-21 16:29 were backfilled from the 124,130 file.
python3 -I - $ROOT/slow_tried.csv $DS/slow_tried.txt $W $ROOT/submission_best.csv <<'PY' || true
import collections, csv, datetime, glob, hashlib, json, os, re, sys
f, out, W, best = sys.argv[1:5]
csv.field_size_limit(10**8)
L = {r["id"]: len(json.loads(r["program"])) for r in csv.DictReader(open(best))}
rows = list(csv.reader(open(f))) if os.path.exists(f) else []
seen = {r[1] for r in rows}; new = []; ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
# also sibling WORK dirs (an earlier fast merge's download), since a rate-limited `kernels output` here leaves no log (12-21 00:40)
for lg in sorted(set(glob.glob(os.path.join(W, "own_santa2026-triwalk-private-[1-4]", "*.log"))
                     + glob.glob(os.path.join(os.path.dirname(W.rstrip("/")), "*", "own_santa2026-triwalk-private-[1-4]", "*.log")))):
    if os.path.getmtime(lg) < 1797977700: continue  # logs on disk before the hash key (2026-12-22 22:15 UTC) were logged by hand
    for m in re.finditer(r"targets \d+ (?:tried \d+ )?(?:waves \d+ )?mine (\[[^\]]*\])", open(lg, errors="ignore").read()):
        # 2026-12-22: + log hash, so a later round with the same target list counts again (identical lists were skipped,
        # which froze the least-tried picks on the same 24 puzzles in rounds 34-39); the same log downloaded twice stays one key.
        key = os.path.basename(lg) + ":" + m.group(1) + ":" + hashlib.md5(open(lg, "rb").read()).hexdigest()[:10]
        if key not in seen: seen.add(key); new += [[ts, key, k, L.get(k, "")] for k in re.findall(r"scored_\d+", m.group(1))]
with open(f, "a", newline="") as fo: csv.writer(fo).writerows(new)
A = collections.Counter(r[2] for r in rows + new)
C = collections.Counter(r[2] for r in rows + new if len(r) > 3 and str(r[3]) == str(L.get(r[2], "")))
open(out, "w").write("".join(f"{k} {n}\n" for k, n in sorted(C.items())))
print("slow_tried +", len(new), "jobs,", len(C), "puzzles counted on the current program,", len(A) - len(C), "reset by a changed program")
PY
# 2026-12-30: k4 reheat seeds = equal-length alternatives of the recent36 puzzles from this run's sources (pipeline/alt36.py)
python3 -I $REPO/pipeline/alt36.py $W $ROOT/submission_best.csv $DS/recent36.txt $ROOT/data/puzzles.csv $DS/alt36.csv || true
cp $ROOT/submission_best.csv $DS/best.csv
# 2026-12-22: under Kaggle 429s the D0 listing came back empty and CreateDatasetVersion failed, yet the old file date
# (non-empty, != "") passed the check below, so rounds 34-39 were pushed on the stale 123,975 dataset. Now both must succeed.
D0=""; for i in 1 2 3; do D0=$(timeout 60 kaggle datasets files mfurkanyumsak/santa2026-best-programs </dev/null 2>/dev/null | awk '$1=="best.csv"{print $3, $4}'); [ -n "$D0" ] && break; sleep 30; done
[ -n "$D0" ] || { echo "RESEED FAIL: dataset listesi alınamadı (429)"; exit 1; }
vo=$(timeout 300 kaggle datasets version -p $DS -m "reseed $(python3 $ROOT/validate.py $ROOT/data/puzzles.csv $DS/best.csv | tail -1 | sed 's/.*score=//')" </dev/null 2>&1 | tail -1); echo "$vo"
case "$vo" in *429*|*rror*|*"rate limited"*|"") echo "RESEED FAIL: dataset sürümü oluşturulamadı"; exit 1;; esac
for i in $(seq 1 60); do
  s=$(timeout 60 kaggle datasets files mfurkanyumsak/santa2026-best-programs 2>/dev/null | awk '$1=="best.csv"{print $3, $4}')
  [ -n "$s" ] && [ "$s" != "$D0" ] && break; sleep 15
done
[ -n "$s" ] && [ "$s" != "$D0" ] || { echo "RESEED FAIL: dataset sürümü hazır değil"; exit 1; }
ok=0; for k in 0 1 2 3 4; do
  for try in 1 2 3 4 5 6; do o=$(timeout 120 kaggle kernels push -p $REPO/kaggle_tri/k$k 2>&1 | tail -1); case "$o" in *"rate limited"*) sleep 60;; *) break;; esac; done
  echo "$o"; case "$o" in *successfully*) ok=$((ok+1));; esac
done
echo "RESEED OK: $ok/5 kernel başlatıldı"
bash $REPO/pipeline/eq_fresh.sh push 2>&1 | tail -2 || true
bash $REPO/pipeline/tpu_push.sh 2>&1 | tail -2 || true
