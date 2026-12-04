#!/bin/bash
# TPU v5e-8 triwalk oturumu (224 vCPU). Yalnız $ROOT/tpu_enabled varsa (furkan'ın onayı, 2026-12-04: haftada 1-2 oturum) çalışır; kernel kuyrukta/çalışıyorsa
# ya da son itmeden bu yana 20 saat dolmadıysa bir şey yapmaz. Girdi: reseed.sh'nin az önce yüklediği özel dataset.
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd); KN=mfurkanyumsak/santa2026-triwalk-private-tpu
[ -f $ROOT/tpu_enabled ] || { echo "TPU: kapalı"; exit 0; }
st=$(timeout 60 kaggle kernels status $KN 2>&1 | tail -1)
case "$st" in *QUEUED*|*RUNNING*) echo "TPU: kernel meşgul ($st)"; exit 0;; esac
# furkan 2026-12-04: haftada en fazla 2 TPU oturumu (Kaggle kota haftası cumartesi 00:00 UTC'de başlar)
WK=$(date -u -d "last saturday" +%F); [ "$(date -u +%u)" = 6 ] && WK=$(date -u +%F)
N=$(awk -v w="$WK" '$1>=w && $3=="push"' $ROOT/tpu_log.txt 2>/dev/null | wc -l)
[ "$N" -ge 2 ] && { echo "TPU SKIP: bu hafta $N oturum açıldı (sınır 2)"; exit 0; }
L=$(tail -1 $ROOT/tpu_log.txt 2>/dev/null | awk '{print $1" "$2}')
[ -n "$L" ] && [ $(( $(date -u +%s) - $(date -u -d "$L" +%s) )) -lt 72000 ] && { echo "TPU SKIP: son itme $L UTC"; exit 0; }
o=$(timeout 180 kaggle kernels push -p $REPO/kaggle_tri/ktpu --accelerator TpuV5E8 -t 30600 2>&1 | tail -1); echo "$o"
case "$o" in *successfully*) echo "$(date -u +'%F %H:%M') push" >> $ROOT/tpu_log.txt; echo "TPU PUSHED";; *) echo "TPU FAIL: push";; esac
