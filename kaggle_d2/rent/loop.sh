#!/bin/bash
# Kiralık NVIDIA makinesinde sürekli D2 (start.sh başlatır; ilk argüman "santa_d2_loop" = pkill etiketi).
# Her tur: girdileri tazele (en iyi dosyamız + öncelik listesi), her GPU'ya bir sürücü (aynı tohum, ayrı dilim),
# 10 dakikada bir topla/yükle, tur bitince son yükleme. Tur süresi D2_HOURS (varsayılan 4 saat).
R=${D2_ROOT:?}; cd "$R" || exit 1
NG=$(nvidia-smi -L | wc -l); NC=$(nproc); CH=$(( NC / NG )); [ "$CH" -lt 2 ] && CH=2
BUD=${D2_BUDGET:-$(( ${D2_HOURS:-4} * 3600 ))}
echo "$(date -u '+%F %T') GPU $NG, CPU $NC, GPU başına zincir $CH, tur ${BUD} sn"
alive() { for p in $pids; do kill -0 "$p" 2>/dev/null && return 0; done; return 1; }
loop=0
while true; do
  loop=$((loop + 1)); T0=$(date +%s)
  python3 tools.py fetch || { echo "fetch başarısız, 5 dk sonra tekrar"; sleep 300; continue; }
  SEED=$(date +%s); pids=""
  for i in $(seq 0 $((NG - 1))); do
    mkdir -p "w$i"
    CUDA_VISIBLE_DEVICES=$i D2_INP="$R/input" D2_WORK="$R/w$i" BUDGET=$BUD D2_CHAINS=$CH D2_SEED=$SEED D2_SHARD=$i D2_NSHARD=$NG \
      python3 run.py > "w$i/stdout.txt" 2>&1 &
    pids="$pids $!"
  done
  echo "$(date -u '+%F %T') tur $loop başladı (pid$pids)"
  while alive; do
    for t in $(seq 60); do alive || break; sleep 10; done
    alive && python3 tools.py collect
  done
  wait
  python3 tools.py collect final
  grep -h "DONE\|Traceback\|Error" w*/stdout.txt | tail -5
  echo "$(date -u '+%F %T') tur $loop bitti"
  [ $(( $(date +%s) - T0 )) -lt 600 ] && { echo "tur 10 dakikadan kısa sürdü (hata?), 10 dk bekleniyor"; sleep 600; }
done
