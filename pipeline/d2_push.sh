#!/bin/bash
# Nagi'nin GPU D2 Lateral Rebuild motoru (kaggle_d2/, Apache-2.0) özel T4 çekirdeğinde, en iyi programlarımızın 100-179 boylu
# bulmacalarında. furkan 2026-12-09: 1 tur dene (oturum 1: 176 dk, 2 özgün kısalma); 2026-12-10 kart: "30 sa/hafta, sürekli it".
# Kullanım: WORK=dir bash pipeline/d2_push.sh (fast_merge.sh her saat birleştirmeden ÖNCE çağırır). Otomatik itme yalnız
# $ROOT/d2_enabled varsa; elle: FORCE=1. Haftalık GPU bütçesi koni/eqfresh ile ortak (gpu_log.txt, Kaggle haftası = cumartesi
# 00:00 UTC): toplam 1800 dk; D2 1740 dk'da durur (koniye 60 dk kalsın). Bu itme planlanan dakikayı baştan yazar.
# Önceki oturum bittiyse tam çıktısı (submission/found/vsets/log/summary) $ROOT/d2_sessions/<itme zamanı>/'na arşivlenir;
# WORK verilirse submission.csv oraya da kopyalanır (aynı fast_merge birleştirmesi alır).
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd); KN=mfurkanyumsak/santa2026-d2-gpu-private; LOG=$ROOT/gpu_log.txt
[ -f $ROOT/d2_enabled ] || [ -n "$FORCE" ] || { echo "D2: kapalı"; exit 0; }
st=$(timeout 60 kaggle kernels status $KN 2>&1 | tail -1)
case "$st" in
  *QUEUED*|*RUNNING*) echo "D2: kernel meşgul ($st)"; exit 0;;
  *COMPLETE*|*CANCEL*) ;;
  *ERROR*) [ -n "$FORCE" ] || { echo "D2 HATA: son oturum ERROR, otomatik itme yok (elle bak, FORCE=1)"; exit 0; };;
  *) echo "D2: durum okunamadı ($st)"; exit 0;;
esac
LAST=$(grep "d2-push" $LOG | tail -1 | awk '{print $1"_"$2}' | tr -d :-)
if [ -n "$LAST" ] && [ ! -f $ROOT/d2_sessions/$LAST/submission.csv ]; then
  mkdir -p $ROOT/d2_sessions/$LAST
  timeout 180 kaggle kernels output $KN -p $ROOT/d2_sessions/$LAST \
    --file-pattern '^(submission\.csv|found\.csv|vsets\.txt|d2_log\.txt|d2_summary\.json)$' --page-size 50 >/dev/null 2>&1 || true
  [ -f $ROOT/d2_sessions/$LAST/submission.csv ] || { echo "D2: önceki oturumun çıktısı indirilemedi, itme yok"; exit 0; }
  echo "D2 ARŞİV $LAST: $(cat $ROOT/d2_sessions/$LAST/d2_summary.json 2>/dev/null | head -c 300)"
fi
[ -n "$WORK" ] && [ -n "$LAST" ] && [ -f $ROOT/d2_sessions/$LAST/submission.csv ] && mkdir -p $WORK/own_d2_arch && cp $ROOT/d2_sessions/$LAST/submission.csv $WORK/own_d2_arch/
PLAN=${PLAN:-180}
WK=$(date -u -d "last saturday" +%F 2>/dev/null); [ "$(date -u +%u)" = 6 ] && WK=$(date -u +%F)   # Kaggle GPU kotası cumartesi 00:00 UTC sıfırlanır
USED=$(awk -v w="$WK" '$1>=w{s+=$3} END{print s+0}' $LOG)
[ "$(echo "$USED + $PLAN > 1740" | bc)" = 1 ] && { echo "D2 SKIP: bu hafta ($WK'den beri) $USED dk GPU kullanıldı (+$PLAN > 1740)"; exit 0; }
PLAN=$PLAN python3 $REPO/kaggle_d2/build.py >/dev/null
o=$(timeout 180 kaggle kernels push -p $REPO/kaggle_d2/kernel --accelerator NvidiaTeslaT4 -t $(( PLAN * 60 + 600 )) 2>&1 | tail -1); echo "$o"
case "$o" in *successfully*) echo "$(date -u +%F) $(date -u +%H:%M) $PLAN d2-push (planlanan)" >> $LOG; echo "D2 PUSHED (bu hafta $USED+$PLAN dk)";; *) echo "D2 FAIL: push";; esac
