#!/bin/bash
# EQ zincirinde bir nesil daha: önceki neslin EQUAL satırlarından alternatif programlar üret, GPU konide ara,
# kısalmaları 48 register'a sığdır, doğrula, daha iyiyse own_gains.csv + gönderim. (furkan: haftada en fazla 10 sa GPU, 2026-11-30)
# Kullanım: WORK=dir bash eq_chain.sh onceki_nesil.csv onceki_all.txt K EQ(0|1)   (onceki_all.txt = "-" ise onceki_nesil.csv doğrudan aranır)
# Sorgular 5.500'lük parçalara bölünür (GPU kernel sınırı 60 dk; ~5 dk / 1.000 sorgu).
set -e
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd); W=${WORK:?}; mkdir -p $W
PREV=$1; PALL=$2; K=${3:-2}; EQ=${4:-1}
PZ=$ROOT/data/puzzles.csv; LOG=$ROOT/gpu_log.txt; touch $LOG
budget() { WK=$(date -u -d "last saturday" +%F); [ "$(date -u +%u)" = 6 ] && WK=$(date -u +%F)
  awk -v w="$WK" '$1>=w{s+=$3} END{print s+0}' $LOG; }
cd $REPO/cone
if [ "$PALL" = "-" ]; then cp $PREV $W/gen.csv   # hazır alternatif programlar (ör. alt_collect.py çıktısı)
else python3 eq_alts.py $PZ $PREV $W/gen.csv $K $PALL | tail -1; fi
python3 gen_queries.py $PZ $W/gen.csv $W/q.txt | tail -1
split -l 5500 -d $W/q.txt $W/qpart_
: > $W/all.txt
for q in $W/qpart_*; do
  U=$(budget); [ "$(echo "$U > 1800" | bc)" = 1 ] && { echo "CHAIN STOP: bu hafta $U dk GPU kullanıldı"; break; }
  n=$(basename $q)
  bash $REPO/pipeline/cone_round.sh $q $EQ $W/out_$n | grep -v "%|" | tee $W/r_$n.txt
  M=$(grep -o "GPU kernel süresi dk: [0-9.]*" $W/r_$n.txt | awk '{print $NF}'); echo "$(date -u +%F) $(date -u +%H:%M) ${M:-0} chain-$(basename $W)-$n" >> $LOG
  cat $W/out_$n/all.txt >> $W/all.txt
done
grep SAVING $W/all.txt > $W/sav.txt || true
echo "SAVING $(wc -l < $W/sav.txt) EQUAL $(grep -c EQUAL $W/all.txt)"
python3 apply_sav.py $PZ $W/gen.csv $W/a.csv $W/sav.txt | tail -1
python3 -I - $PZ $W/a.csv $ROOT/submission_best.csv $W/own.csv <<'PY'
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
print("CHAIN GAIN", g, "score", sum(map(len, best.values())))
PY
OLD=$(python3 $ROOT/validate.py $PZ $ROOT/submission_best.csv | tail -1 | sed 's/.*score=//')
NEW=$(python3 $ROOT/validate.py $PZ $W/own.csv | tail -1 | sed 's/.*score=//')
echo "old=$OLD new=$NEW"
if [ "$NEW" -lt "$OLD" ]; then
  cp $W/own.csv $ROOT/own_gains.csv; cp $W/own.csv $ROOT/submission_best.csv
  kaggle competitions submit -c santa-2026 -f $ROOT/submission_best.csv -m "GPU EQ chain ($NEW)" | tail -1
fi
