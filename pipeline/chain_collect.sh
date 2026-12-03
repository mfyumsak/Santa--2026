#!/bin/bash
# eq_chain.sh GPU kuyruğunda beklerken zaman sınırına takılırsa: kernel bitince çıktıyı indir ve eq_chain'in son
# adımlarını (SAVING uygula, 48 register'a sığdır, doğrula, daha iyiyse gönder) tamamla.
# Kullanım: WORK=<eq_chain'in WORK dizini> bash chain_collect.sh   (gen.csv orada olmalı; en fazla ~110 dk bekler)
set -e
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd); W=${WORK:?}; PZ=$ROOT/data/puzzles.csv
KN=mfurkanyumsak/santa2026-cone-gpu-private
for i in $(seq 1 110); do st=$(timeout 60 kaggle kernels status $KN 2>&1 | tail -1); case "$st" in *COMPLETE*|*ERROR*|*CANCEL*) break;; esac; sleep 60; done
echo "$st"; case "$st" in *COMPLETE*) ;; *) echo "COLLECT: kernel bitmedi ya da hata"; exit 0;; esac
rm -rf $W/out_c; mkdir -p $W/out_c; timeout 300 kaggle kernels output $KN -p $W/out_c > /dev/null
M=$(python3 -I -c "
import json, sys, glob, os
f = glob.glob(os.path.join(sys.argv[1], '*.log'))
print(round(max(e.get('time', 0) for e in json.load(open(f[0]))) / 60, 1) if f else 0)" $W/out_c)
echo "$(date -u +%F) $(date -u +%H:%M) $M chain-$(basename $W)-collect" >> $ROOT/gpu_log.txt
cat $W/out_c/sav*.txt > $W/all.txt 2>/dev/null || true
grep SAVING $W/all.txt > $W/sav.txt || true
echo "GPU dk $M SAVING $(wc -l < $W/sav.txt) EQUAL $(grep -c EQUAL $W/all.txt)"
cd $REPO/cone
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
