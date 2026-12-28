#!/bin/bash
# Son koni tabanından beri değişen bulmacalarda GPU koni (EQ=1) + 1. nesil EQ alternatifleri; kısalmaları sığdır,
# own_gains.csv'ye yaz (update.sh bunu da birleştirir) ve daha iyiyse gönder. furkan: haftada en fazla 10 sa GPU (2026-11-30).
# Kullanım: WORK=dir bash cone_changed.sh   (uzun sürer: GPU kuyruğu + 2 tur; arka planda çalıştır)
set -e
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd); W=${WORK:?}; mkdir -p $W
PZ=$ROOT/data/puzzles.csv; LOG=$ROOT/gpu_log.txt; touch $LOG
# haftalık bütçe (pazartesi 00:00 UTC'den beri dakikalar)
WK=$(date -u -d "last saturday" +%F 2>/dev/null); [ "$(date -u +%u)" = 6 ] && WK=$(date -u +%F)   # Kaggle GPU kotası cumartesi 00:00 UTC sıfırlanır
USED=$(awk -v w="$WK" '$1>=w{s+=$3} END{print s+0}' $LOG)
[ "$(echo "$USED > 1800" | bc)" = 1 ] && { echo "CONE SKIP: bu hafta $USED dk GPU kullanıldı"; exit 0; }
[ -f $ROOT/eqfresh_state ] && { echo "CONE SKIP: eq_fresh GPU turu bekliyor (aynı kernel)"; exit 0; }
cp ${BASE:-$ROOT/submission_best.csv} $W/base.csv   # BASE: biten bekleyen koni turunu eski tabanla toplamak için (12-13)
[ -f $ROOT/cone_base.csv ] || cp $W/base.csv $ROOT/cone_base.csv
python3 -I - $ROOT/cone_base.csv $W/base.csv $W/changed.csv <<'PY'
import csv, sys
csv.field_size_limit(1 << 30)
O = {r["id"]: r["program"] for r in csv.DictReader(open(sys.argv[1]))}
rows = [r for r in csv.DictReader(open(sys.argv[2])) if O.get(r["id"]) != r["program"]]
w = csv.writer(open(sys.argv[3], "w", newline="")); w.writerow(["id", "program"])
for r in rows: w.writerow([r["id"], r["program"]])
print("changed", len(rows))
PY
N=$(($(wc -l < $W/changed.csv) - 1)); [ $N -lt 5 ] && { echo "CONE SKIP: yalnız $N değişen bulmaca"; exit 0; }
cd $REPO/cone
python3 gen_queries.py $PZ $W/changed.csv $W/q0.txt | tail -1
bash $REPO/pipeline/cone_round.sh $W/q0.txt 1 $W/out0 | grep -v "%|" | tee $W/r0.txt
grep -q "CONE WAIT" $W/r0.txt && { echo "CONE WAIT: GPU kernel hâlâ kuyrukta; koni tabanı güncellenmedi, sonraki çalıştırma bekleyen kerneli toplar"; exit 0; }
grep -q "CONE FAIL" $W/r0.txt && { echo "CONE FAIL: tur başlamadı (ör. Kaggle 2 GPU oturumu sınırı); koni tabanı güncellenmedi"; exit 1; }   # 12-14: tee yüzünden set -e yakalamıyordu
M0=$(grep -o "GPU kernel süresi dk: [0-9.]*" $W/r0.txt | awk '{print $NF}'); echo "$(date -u +%F) $(date -u +%H:%M) ${M0:-0} changed-r0" >> $LOG
grep SAVING $W/out0/all.txt > $W/s0.txt || true
python3 apply_sav.py $PZ $W/base.csv $W/a0.csv $W/s0.txt | tail -1
python3 eq_alts.py $PZ $W/base.csv $W/gen1.csv 2 $W/out0/all.txt | tail -1
python3 gen_queries.py $PZ $W/gen1.csv $W/q1.txt | tail -1
if [ -s $W/q1.txt ]; then
bash $REPO/pipeline/cone_round.sh $W/q1.txt 0 $W/out1 | grep -v "%|" | tee $W/r1.txt
else mkdir -p $W/out1; : > $W/out1/all.txt; : > $W/r1.txt; fi
grep -q "CONE WAIT" $W/r1.txt && { echo "CONE WAIT: 1. tur kuyrukta; koni tabanı güncellenmedi. Toplamak için: WORK=$W bash <scratchpad>/cone_finish.sh (cone_changed.sh 2. tur kısmı)"; exit 0; }   # 12-28: kuyruktaki 2. tur kayboluyordu
M1=$(grep -o "GPU kernel süresi dk: [0-9.]*" $W/r1.txt | awk '{print $NF}'); echo "$(date -u +%F) $(date -u +%H:%M) ${M1:-0} changed-r1" >> $LOG
grep SAVING $W/out1/all.txt > $W/s1.txt || true
python3 apply_sav.py $PZ $W/gen1.csv $W/a1.csv $W/s1.txt | tail -1
python3 -I - $PZ $W/a0.csv $W/a1.csv $ROOT/submission_best.csv $W/own.csv <<'PY'
import csv, json, sys
sys.path.insert(0, "/mnt/project-files/santa2026")
from validate import run
csv.field_size_limit(1 << 30)
P = {r["id"]: r for r in csv.DictReader(open(sys.argv[1]))}
best = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(sys.argv[4]))}
g = 0
for f in sys.argv[2:4]:
    for r in csv.DictReader(open(f)):
        k = r["id"].split("@")[0]; q = json.loads(r["program"]); p = P[k]
        if len(q) < len(best[k]) and run(q, json.loads(p["starting_values"]), json.loads(p["targets"]), int(p["value_limit"]))[0]:
            g += len(best[k]) - len(q); print("gain", r["id"], len(best[k]), "->", len(q)); best[k] = q
w = csv.writer(open(sys.argv[5], "w", newline="")); w.writerow(["id", "program"])
for k in sorted(best): w.writerow([k, json.dumps(best[k], separators=(",", ":"))])
print("CONE GAIN", g, "score", sum(map(len, best.values())))
PY
cp $W/base.csv $ROOT/cone_base.csv
OLD=$(python3 $ROOT/validate.py $PZ $ROOT/submission_best.csv | tail -1 | sed 's/.*score=//')
NEW=$(python3 $ROOT/validate.py $PZ $W/own.csv | tail -1 | sed 's/.*score=//')
echo "old=$OLD new=$NEW"
if [ "$NEW" -lt "$OLD" ]; then
  cp $W/own.csv $ROOT/own_gains.csv; cp $W/own.csv $ROOT/submission_best.csv
  kaggle competitions submit -c santa-2026 -f $ROOT/submission_best.csv -m "GPU cone on changed puzzles ($NEW)" | tail -1
fi
