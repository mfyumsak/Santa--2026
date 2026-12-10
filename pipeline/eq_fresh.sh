#!/bin/bash
# Taze soy alternatifleri (2026-12-02): tam tabanda GPU koni (EQ=1) -> EQUAL hamleleri -> bulmaca başına 3 eşit uzunlukta
# alternatif ($ROOT/eq_alts_fresh.csv; reseed.sh bunu soy havuzuna kaynak olarak verir). SAVING satırları da 48 register'a
# sığdırılıp own_gains.csv'ye yazılır (update.sh birleştirir). GPU kuyruğu 2 saati bulabildiği için iki aşama:
#   push    : GPU kernel boştaysa sorguları yükle, kerneli başlat, eqfresh_state yaz
#   collect : eqfresh_state varsa ve kernel bittiyse çıktıyı indir, alternatifleri üret, state'i sil
# reseed.sh her turda önce collect, sonra push çağırır. furkan: haftada en fazla 10 sa GPU (2026-11-30), 30 sa (2026-12-10); 1800 dk üstünde push yok.
set -e
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd)
ST=$ROOT/eqfresh_state; D=$ROOT/eqfresh; mkdir -p $D
PZ=$ROOT/data/puzzles.csv; LOG=$ROOT/gpu_log.txt; touch $LOG; KN=mfurkanyumsak/santa2026-cone-gpu-private
k() { for t in 1 2 3 4 5 6 7 8 9 10; do o=$(timeout 120 kaggle "$@" 2>&1); case "$o" in *"rate limited"*) sleep 60;; *) break;; esac; done; echo "$o"; }
st=$(k kernels status $KN | tail -1)
case "$1" in
collect)
  [ -f $ST ] || { echo "EQFRESH: bekleyen tur yok"; exit 0; }
  case "$st" in
    *COMPLETE*) ;;
    *ERROR*|*CANCEL*) echo "EQFRESH: kernel $st, tur atlandı"; rm -f $ST; exit 0;;
    *) echo "EQFRESH: GPU turu sürüyor ($st)"; exit 0;;
  esac
  rm -rf $D/out; mkdir -p $D/out; k kernels output $KN -p $D/out > /dev/null
  M=$(python3 -I -c "
import json, sys, glob, os
f = glob.glob(os.path.join(sys.argv[1], '*.log'))
print(round(max(e.get('time', 0) for e in json.load(open(f[0]))) / 60, 1) if f else 0)" $D/out)
  echo "$(date -u +%F) $(date -u +%H:%M) $M eqfresh" >> $LOG
  # ağ diskinde aynı dizine cat yönlendirmesi boş dosya bıraktı (2026-12-03): önce yerel geçici dosyaya yaz
  TMPA=$(mktemp); cat $D/out/sav*.txt > $TMPA 2>/dev/null || true; cp $TMPA $D/all.txt; rm -f $TMPA
  echo "EQFRESH GPU dk $M SAVING $(grep -c SAVING $D/all.txt) EQUAL $(grep -c EQUAL $D/all.txt)"
  cd $REPO/cone
  python3 eq_alts.py $PZ $D/base.csv $D/eq_alts.csv 3 $D/all.txt | tail -1
  [ "$(wc -l < $D/eq_alts.csv)" -gt 1 ] && cp $D/eq_alts.csv $ROOT/eq_alts_fresh.csv
  grep SAVING $D/all.txt > $D/sav.txt || true
  if [ -s $D/sav.txt ]; then
    python3 apply_sav.py $PZ $D/base.csv $D/a.csv $D/sav.txt | tail -1
    python3 -I - $PZ $D/a.csv $ROOT/submission_best.csv $D/own.csv <<'PY'
import csv, json, sys
sys.path.insert(0, "/mnt/project-files/santa2026")
from validate import run
csv.field_size_limit(1 << 30)
P = {r["id"]: r for r in csv.DictReader(open(sys.argv[1]))}
best = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(sys.argv[3]))}
g = 0
for r in csv.DictReader(open(sys.argv[2])):
    k = r["id"].split("@")[0]; q = json.loads(r["program"]); p = P[k]
    if len(q) < len(best[k]) and run(q, json.loads(p["starting_values"]), json.loads(p["targets"]), int(p["value_limit"]))[0]:
        g += len(best[k]) - len(q); print("gain", r["id"], len(best[k]), "->", len(q)); best[k] = q
w = csv.writer(open(sys.argv[4], "w", newline="")); w.writerow(["id", "program"])
for k in sorted(best): w.writerow([k, json.dumps(best[k], separators=(",", ":"))])
print("EQFRESH GAIN", g)
PY
    python3 $ROOT/validate.py $PZ $D/own.csv | tail -1
    cp $D/own.csv $ROOT/own_gains.csv
  fi
  rm -f $ST ;;
push)
  [ -f $ST ] && { echo "EQFRESH: önceki tur henüz toplanmadı"; exit 0; }
  [ -n "$(find $ROOT/cone_pending -mmin -1440 2>/dev/null)" ] && { echo "EQFRESH: bekleyen koni turu var (cone_pending), itme yok"; exit 0; }
  case "$st" in *QUEUED*|*RUNNING*) echo "EQFRESH: GPU kernel meşgul ($st)"; exit 0;; esac
  WK=$(date -u -d "last saturday" +%F); [ "$(date -u +%u)" = 6 ] && WK=$(date -u +%F)
  U=$(awk -v w="$WK" '$1>=w{s+=$3} END{print s+0}' $LOG)
  [ "$(echo "$U > 1800" | bc)" = 1 ] && { echo "EQFRESH SKIP: bu hafta $U dk GPU kullanıldı"; exit 0; }
  # aynı tabanda EQ hamleleri büyük ölçüde aynı alternatifleri verir: günde en fazla bir tur
  L=$(awk '$4=="eqfresh"{d=$1" "$2} END{print d}' $LOG)
  [ -n "$L" ] && [ $(( $(date -u +%s) - $(date -u -d "$L" +%s) )) -lt 72000 ] && { echo "EQFRESH SKIP: son tur $L UTC (20 saat dolmadı)"; exit 0; }
  cp $ROOT/submission_best.csv $D/base.csv
  cd $REPO/cone; python3 gen_queries.py $PZ $D/base.csv $D/q_all.txt | tail -1
  head -5500 $D/q_all.txt > $D/q.txt   # GPU kernel sınırı 60 dk (~5 dk / 1.000 sorgu)
  QD=$REPO/kaggle_cone/qds; cp $D/q.txt $QD/cone_queries.txt; SZ=$(stat -c %s $QD/cone_queries.txt)
  k datasets version -p $QD -m "eqfresh $(wc -l < $D/q.txt)" | tail -1
  for i in $(seq 1 60); do s=$(k datasets files mfurkanyumsak/santa2026-cone-queries | awk '$1=="cone_queries.txt"{print $2}'); [ "$s" = "$SZ" ] && break; sleep 15; done
  [ "$s" = "$SZ" ] || { echo "EQFRESH FAIL: sorgu dataset'i hazır değil"; exit 1; }
  sed -i 's/^ALLOW_EQ = "[01]"/ALLOW_EQ = "1"/' $REPO/kaggle_cone/run.py
  o=$(k kernels push -p $REPO/kaggle_cone --accelerator NvidiaTeslaT4 -t 3600 | tail -1); echo "$o"
  sed -i 's/^ALLOW_EQ = "[01]"/ALLOW_EQ = "0"/' $REPO/kaggle_cone/run.py
  case "$o" in *successfully*) date -u +"%F %H:%M" > $ST; echo "EQFRESH PUSHED $(wc -l < $D/q.txt) sorgu";; *) echo "EQFRESH FAIL: push"; exit 1;; esac ;;
*) echo "kullanım: eq_fresh.sh push|collect"; exit 1;;
esac
