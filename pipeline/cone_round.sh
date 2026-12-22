#!/bin/bash
# Bir GPU koni turu: sorgu dosyasını private dataset'e yükle, GPU kernelini çalıştır, çıktıyı indir.
# Kullanım: bash cone_round.sh queries.txt EQ(0|1) outdir   (furkan: haftada en fazla 10 sa GPU, 2026-11-30)
set -e
Q=$1; EQ=${2:-0}; OUT=$3
REPO=$(cd "$(dirname "$0")/.." && pwd); QD=$REPO/kaggle_cone/qds
# 2026-12-22: 429 fırtınasında 10x60 sn deneme x 60 döngü saatlerce Kaggle'ı dövdü; artık 3 deneme, sorgu beklemesi 429'da bırakır.
k() { for t in 1 2 3; do o=$(timeout 120 kaggle "$@" </dev/null 2>&1); case "$o" in *"rate limited"*) sleep 60;; *) break;; esac; done; echo "$o"; }
cp "$Q" $QD/cone_queries.txt; SZ=$(stat -c %s $QD/cone_queries.txt)
# 2026-12-05: kernel aynı sorgularla zaten kuyrukta/çalışıyorsa yeniden itme (itmek kuyruğun sonuna atar), yalnız bekle ve topla.
# Kaggle GPU kuyruğu saatlerce sürebilir; harness arka plan işi 2 saatte kesildiği için bekleme MAXW dakikayla sınırlı (CONE WAIT).
st0=$(k kernels status mfurkanyumsak/santa2026-cone-gpu-private | tail -1)
s0=$(k datasets files mfurkanyumsak/santa2026-cone-queries | awk '$1=="cone_queries.txt"{print $2}')
case "$st0" in *QUEUED*|*RUNNING*) [ "$s0" = "$SZ" ] && RESUME=1;; esac
# 2026-12-07: CONE WAIT ile kalan tur cone_pending'e yazılır; kernel o arada bittiyse ve sorgular aynıysa yeniden itme, çıktıyı topla.
# eq_fresh.sh push da cone_pending varken itmez (aynı kernel; 12-07'de bekleyen koni turunun üstüne EQFRESH itildi).
PEND=/mnt/project-files/santa2026/cone_pending
case "$st0" in *COMPLETE*) [ -f $PEND ] && [ "$(cat $PEND)" = "$SZ" ] && [ "$s0" = "$SZ" ] && RESUME=1;; esac
if [ "${RESUME:-0}" = 1 ]; then echo "CONE RESUME: kernel $st0, aynı sorgular, itme yok"; else
k datasets version -p $QD -m "queries $(wc -l < $Q)" | tail -1
for i in $(seq 1 60); do o=$(k datasets files mfurkanyumsak/santa2026-cone-queries); case "$o" in *"rate limited"*) echo "CONE FAIL: Kaggle 429"; exit 1;; esac
  s=$(echo "$o" | awk '$1=="cone_queries.txt"{print $2}'); [ "$s" = "$SZ" ] && break; sleep 15; done
[ "$s" = "$SZ" ] || { echo "CONE FAIL: sorgu dataset'i hazır değil"; exit 1; }
sed -i "s/^ALLOW_EQ = \"[01]\"/ALLOW_EQ = \"$EQ\"/" $REPO/kaggle_cone/run.py
o=$(k kernels push -p $REPO/kaggle_cone --accelerator NvidiaTeslaT4 -t 3600 | tail -1); echo "$o"
sed -i 's/^ALLOW_EQ = "[01]"/ALLOW_EQ = "0"/' $REPO/kaggle_cone/run.py
case "$o" in *successfully*) ;; *) echo "CONE FAIL: push"; exit 1;; esac
fi
T0=$(date +%s); sleep 60
while true; do st=$(k kernels status mfurkanyumsak/santa2026-cone-gpu-private | tail -1); case "$st" in *COMPLETE*|*ERROR*|*CANCEL*) break;; esac
  [ $(( ($(date +%s) - T0) / 60 )) -ge ${MAXW:-100} ] && { echo "$SZ" > $PEND; echo "CONE WAIT: $st, ${MAXW:-100} dk doldu (sonraki çalıştırma aynı sorgularla devam eder)"; exit 3; }; sleep 120; done
rm -f $PEND; echo "$st, bekleme+çalışma $(( ($(date +%s) - T0) / 60 )) dk"
rm -rf "$OUT"; mkdir -p "$OUT"; k kernels output mfurkanyumsak/santa2026-cone-gpu-private -p "$OUT" > /dev/null
python3 -I - "$OUT" <<'PY'
import json, sys, glob, os
f = glob.glob(os.path.join(sys.argv[1], "*.log"))
if f:
    ev = json.load(open(f[0])); print("GPU kernel süresi dk:", round(max(e.get("time", 0) for e in ev) / 60, 1))
PY
cat "$OUT"/sav*.txt > "$OUT"/all.txt 2>/dev/null || true
echo "SAVING $(grep -c SAVING "$OUT"/all.txt) EQUAL $(grep -c EQUAL "$OUT"/all.txt)"
