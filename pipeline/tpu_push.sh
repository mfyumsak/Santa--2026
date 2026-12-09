#!/bin/bash
# TPU v5e-8 triwalk oturumu (224 vCPU). Yalnız $ROOT/tpu_enabled varsa (furkan'ın onayı, 2026-12-04: haftada 1-2 oturum; 2026-12-06: günde en fazla 1;
# 2026-12-09: biter bitmez yeniden it) çalışır; kernel kuyrukta/çalışıyorsa bir şey yapmaz. Girdi: reseed.sh'nin az önce yüklediği özel dataset.
ROOT=/mnt/project-files/santa2026; REPO=$(cd "$(dirname "$0")/.." && pwd); KN=mfurkanyumsak/santa2026-triwalk-private-tpu
[ -f $ROOT/tpu_enabled ] || { echo "TPU: kapalı"; exit 0; }
st=$(timeout 60 kaggle kernels status $KN 2>&1 | tail -1)
case "$st" in *QUEUED*|*RUNNING*) echo "TPU: kernel meşgul ($st)"; exit 0;; esac
# furkan 2026-12-04: haftada en fazla 2 TPU oturumu; 2026-12-06: günde en fazla 1 oturum; 2026-12-09 (karar kartı): biter bitmez yeniden it,
# çünkü oturumlar ~1.3 saatte dışarıdan kesiliyor. 20 saat ara kalktı; güvenlik sınırı 21 itme/hafta. Haftalık 20 saatlik TPU kotası biterse
# Kaggle oturumu kendisi durdurur (kota haftası cumartesi 00:00 UTC'de başlar)
WK=$(date -u -d "last saturday" +%F); [ "$(date -u +%u)" = 6 ] && WK=$(date -u +%F)
N=$(awk -v w="$WK" '$1>=w && $3=="push"' $ROOT/tpu_log.txt 2>/dev/null | wc -l)
[ "$N" -ge 21 ] && { echo "TPU SKIP: bu hafta $N oturum açıldı (sınır 21)"; exit 0; }
o=$(timeout 180 kaggle kernels push -p $REPO/kaggle_tri/ktpu --accelerator TpuV5E8 -t 30600 2>&1 | tail -1); echo "$o"
case "$o" in *successfully*) D=$(date -u +'%F %H:%M'); echo "$D push" >> $ROOT/tpu_log.txt; echo "TPU PUSHED"
  # bu oturuma verilen B ve L başlangıçları bir daha verilmesin. Girdinin kopyası tpu_inputs/'a: oturum arşivlenince tpu_unwalk.py
  # hiç yürünmeyenleri (events.jsonl'de sıra numarası olmayanları) walked'dan çıkarıp tpu_unrun.csv'ye yazar (furkan 2026-12-07)
  I=$ROOT/tpu_inputs/$(echo "$D" | tr -d ':' | tr ' ' '_'); mkdir -p $I; cp $REPO/kaggle_tri/ds/lin.csv $REPO/kaggle_tri/ds/lin0.csv $I/ 2>/dev/null || true   # lin1 (B) 2026-12-09'dan beri kapalı
  echo "$o" | grep -o 'version [0-9]*' | awk '{print $2}' > $I/version   # kesilen turun ham dosyaları bu sürümün çıktısından okunur
  # 2026-12-09: B (lin1) kernelde kapalı (run.py TRI_GROUPS varsayılanı AHL), lin1 adayları yürünmüş sayılmaz; B açılırsa "1 0" yap
  for x in 0; do [ -f $REPO/kaggle_tri/ds/lin$x.csv ] && python3 -I -c "
import csv, json, hashlib, sys
csv.field_size_limit(1 << 30)
with open(sys.argv[2], 'a') as f:
    for r in csv.DictReader(open(sys.argv[1])): f.write(hashlib.md5(json.dumps(json.loads(r['program']), separators=(',', ':')).encode()).hexdigest()[:16] + chr(10))
" $REPO/kaggle_tri/ds/lin$x.csv $ROOT/lin${x}_walked.txt; done;;
  *) echo "TPU FAIL: push";; esac
