#!/bin/bash
# Kuyrukta kalan 2. koni turunu topla (cone_changed.sh CONE WAIT ile çıktıysa). Kullanım: WORK=<cone dir> bash pipeline/cone_finish.sh
set -e
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd); W=${WORK:?}; PZ=$ROOT/data/puzzles.csv; LOG=$ROOT/gpu_log.txt
cd $REPO/cone
if [ -s $W/q1.txt ]; then
bash $REPO/pipeline/cone_round.sh $W/q1.txt 0 $W/out1 | grep -v "%|" | tee $W/r1.txt
else mkdir -p $W/out1; : > $W/out1/all.txt; : > $W/r1.txt; fi
grep -qE "CONE WAIT|CONE FAIL" $W/r1.txt && { echo "CONE R1 PENDING: $(grep -E "CONE WAIT|CONE FAIL" $W/r1.txt | head -1)"; exit 0; }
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
