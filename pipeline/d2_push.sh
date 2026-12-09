#!/bin/bash
# Nagi'nin GPU D2 Lateral Rebuild motoru (kaggle_d2/, Apache-2.0) özel T4 çekirdeğinde, en iyi programlarımızın 100-179 boylu
# bulmacalarında (furkan 2026-12-09: goodpjw2008 motorunun açık eşdeğerini 1 tur dene). Kullanım: bash pipeline/d2_push.sh
# Otomatik itme yalnız $ROOT/d2_enabled varsa (reseed.sh çağırır); elle: FORCE=1. Haftalık GPU bütçesi koni ile ortak (gpu_log.txt,
# furkan 2026-11-30: haftada en fazla 10 sa); bu itme planlanan dakikayı baştan yazar.
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd); KN=mfurkanyumsak/santa2026-d2-gpu-private; LOG=$ROOT/gpu_log.txt
[ -f $ROOT/d2_enabled ] || [ -n "$FORCE" ] || { echo "D2: kapalı"; exit 0; }
st=$(timeout 60 kaggle kernels status $KN 2>&1 | tail -1)
case "$st" in *QUEUED*|*RUNNING*) echo "D2: kernel meşgul ($st)"; exit 0;; esac
PLAN=${PLAN:-180}
WK=$(date -u -d "last monday" +%F 2>/dev/null); [ "$(date -u +%u)" = 1 ] && WK=$(date -u +%F)
USED=$(awk -v w="$WK" '$1>=w{s+=$3} END{print s+0}' $LOG)
[ "$(echo "$USED + $PLAN > 540" | bc)" = 1 ] && { echo "D2 SKIP: bu hafta $USED dk GPU kullanıldı (+$PLAN > 540)"; exit 0; }
python3 $REPO/kaggle_d2/build.py >/dev/null
o=$(timeout 180 kaggle kernels push -p $REPO/kaggle_d2/kernel --accelerator NvidiaTeslaT4 -t $(( PLAN * 60 + 600 )) 2>&1 | tail -1); echo "$o"
case "$o" in *successfully*) echo "$(date -u +%F) $(date -u +%H:%M) $PLAN d2-push (planlanan)" >> $LOG; echo "D2 PUSHED";; *) echo "D2 FAIL: push";; esac
