#!/bin/bash
# Güncel public notebook çıktılarını indir, en iyi programlarla birleştir, optimize et, daha iyiyse submit et.
# Gereken: ~/.kaggle/kaggle.json, /mnt/project-files/santa2026/data/puzzles.csv, opt/resynth (derlenmiş).
set -e
ROOT=/mnt/project-files/santa2026
REPO=$(cd "$(dirname "$0")/.." && pwd)
W=${WORK:-/tmp/santa_pub}; mkdir -p $W
cd $W
# 2026-12-22: Kaggle 429'ları (12-21 23:30'dan beri her uç nokta) yüzünden indirmeler değişmeyen kaynakları tekrar indirmiyor.
# Liste çağrısındaki lastRunTime / lastUpdated damgası önbellektekiyle aynıysa dosyalar yerel önbellekten ($C) kopyalanır.
# Arka arkaya 3 adet 429 görülürse bu turun kalan indirmeleri atlanır (sınırı uzatmamak için).
C=${SRC_CACHE:-/root/.cache/santa_src}; mkdir -p $C; N429=0; NDL=0; NCACHE=0
fetch() {  # fetch <k|d> <ref> <stamp> <dir>
  local kind=$1 ref=$2 stamp=$3 d=$4 key out; key=$(echo $ref | tr / _); mkdir -p $d
  if [ -n "$stamp" ] && [ -d $C/$key ] && [ "$(cat $C/$key.stamp 2>/dev/null)" = "$stamp" ]; then
    cp -al $C/$key/. $d/ 2>/dev/null || cp -r $C/$key/. $d/; NCACHE=$((NCACHE+1)); return 0; fi
  [ $N429 -ge 3 ] && return 0
  local rc=0
  if [ $kind = k ]; then out=$(timeout 120 kaggle kernels output $ref -p $d </dev/null 2>&1) || rc=$?
  else out=$(timeout 180 kaggle datasets download -d $ref -p $d --unzip </dev/null 2>&1) || rc=$?; fi
  NDL=$((NDL+1))
  if echo "$out" | grep -qE "429|rate limited"; then N429=$((N429+1)); return 0; fi
  N429=0
  # cache only clean downloads (no error, no timeout); a notebook without program files is cached too, so it is not re-fetched
  if [ -n "$stamp" ] && [ $rc = 0 ] && ! echo "$out" | grep -qiE "error|exception"; then
    if [ -d $C/$key ]; then find $C/$key -delete; fi; cp -al $d $C/$key 2>/dev/null || cp -r $d $C/$key; echo "$stamp" > $C/$key.stamp; fi
  return 0
}
stamps() {  # CSV listing on stdin -> "ref stamp" lines (stamp = lastRunTime or lastUpdated)
  python3 -I -c '
import csv, sys
r = csv.DictReader(l for l in sys.stdin if "," in l and not l.startswith("Warning"))  # CLI "outdated version" line has a comma
for x in r:
    st = x.get("lastRunTime") or x.get("lastUpdated") or ""
    if x.get("ref"): print(x["ref"].replace("https://www.kaggle.com/datasets/", "").replace("https://www.kaggle.com/code/", ""), st.replace(" ", "T"))
'
}
# notebook çıktıları: en son çalışan 60 + oy/popülerlik sırasındakiler
for s in dateRun voteCount hotness; do kaggle kernels list --competition santa-2026 --sort-by $s --page-size 60 -v 2>/dev/null | stamps; done | sort -u -k1,1 > refs_st.txt
cut -d' ' -f1 refs_st.txt > refs.txt
while read k st; do fetch k $k "$st" $(echo $k | tr / _); done < refs_st.txt
# public dataset'ler (program paylaşılan dataset'ler, son güncellenenler)
for q in "santa 2026" "santa-2026" "elf calculator"; do for pg in 1 2; do kaggle datasets list -s "$q" --sort-by updated --page $pg -v 2>/dev/null | stamps; done; done | grep -iE "santa|elf" | grep -viE "squares|202[2-5]|leaderboard" | sort -u -k1,1 > dsrefs_st.txt
cut -d' ' -f1 dsrefs_st.txt > dsrefs.txt
while read k st; do fetch d $k "$st" ds_$(echo $k | tr / _); done < dsrefs_st.txt
echo "SOURCES: $NDL downloaded, $NCACHE unchanged from cache, 429 streak $N429"
# kendi gizli Kaggle LNS çalıştırmamızın son tamamlanan çıktısı
for kk in santa2026-d2-gpu-private santa2026-triwalk-private-0 santa2026-triwalk-private-1 santa2026-triwalk-private-2 santa2026-triwalk-private-3 santa2026-triwalk-private-4; do mkdir -p own_$kk; timeout 300 kaggle kernels output mfurkanyumsak/$kk -p own_$kk >/dev/null 2>&1 || true; done
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): mkdir -p own_colab; timeout 180 kaggle datasets download -d mfurkanyumsak/santa2026-colab-out -p own_colab --unzip >/dev/null 2>&1 || true   # Colab Pro koşusu (kaggle_tri/colab/)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): mkdir -p own_d2colab; timeout 180 kaggle datasets download -d mfurkanyumsak/santa2026-d2colab-out -p own_d2colab --unzip >/dev/null 2>&1 || true   # Colab GPU D2 (kaggle_d2/colab/)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): mkdir -p own_d2colab2; timeout 180 kaggle datasets download -d mfurkanyumsak/santa2026-d2colab2-out -p own_d2colab2 --unzip >/dev/null 2>&1 || true   # Colab D2 oturum 2 (12-15)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): mkdir -p own_d2rent; timeout 180 kaggle datasets download -d mfurkanyumsak/santa2026-d2rent-out -p own_d2rent --unzip >/dev/null 2>&1 || true   # kiralık GPU D2 (kaggle_d2/rent/)
# TPU kernelinde 222 işçinin tur dosyaları binlerce olabilir: yalnız özet dosyaları indir
# --page-size 200 (2026-12-05): varsayılan 20/sayfa, binlerce çıktı dosyalı oturumda yüzlerce liste isteği = 429 istek sınırı
mkdir -p own_santa2026-triwalk-private-tpu; timeout 600 kaggle kernels output mfurkanyumsak/santa2026-triwalk-private-tpu -p own_santa2026-triwalk-private-tpu \
  --file-pattern '^(submission\.csv|cur\.csv|linv\.csv|history\.json|bench\.json|abstats\.json|abpuz\.csv|events\.jsonl|jobs\.jsonl|found_sets\.csv|reached_sets\.csv)$' --page-size 200 >/dev/null 2>&1 || true
# 5 CPU kernelinin 0242 hız ölçümleri (Kaggle hız çarpanının paydası), yeni olanlar kalıcı arşive
mkdir -p $ROOT/cpu_bench; for i in 0 1 2 3 4; do f=own_santa2026-triwalk-private-$i/bench.json; [ -f $f ] || continue
  h=$(md5sum < $f | cut -c1-12); [ -f $ROOT/cpu_bench/k${i}_$h.json ] || cp $f $ROOT/cpu_bench/k${i}_$h.json; done
# A/L/B deneyi: her TPU oturumunun özetini kalıcı arşivle (pipeline/ab_report.py oturumları buradan birleştirir)
T=own_santa2026-triwalk-private-tpu; if [ -f $T/history.json ]; then
  h=$(cat $T/history.json $T/bench.json 2>/dev/null | md5sum | cut -c1-12)
  if ! grep -qs "$h" $ROOT/tpu_sessions/index.txt; then
    dd=$ROOT/tpu_sessions/$(date -u +%m%d_%H%M); mkdir -p $dd; cp $T/*.json $T/*.csv $T/*.jsonl $dd/ 2>/dev/null || true; echo "$h $(basename $dd)" >> $ROOT/tpu_sessions/index.txt
  fi
fi
# TPU'ya verilip hiç yürünmemiş L/B başlangıçları yeniden seçilebilir olsun (walked'dan çıkar, tpu_unrun.csv'ye ekle; furkan 12-07)
timeout 1800 python3 -I $REPO/pipeline/tpu_unwalk.py 2>&1 | tail -8 || true   # kesilen turun iş dosyaları oturum başına bir kez indirilir
cd $ROOT
python3 merge.py data/puzzles.csv $W/merged.csv submission_best.csv $(ls own_gains.csv local_found.csv 2>/dev/null) $(find $W -name "*.csv" -size +100k ! -name merged.csv ! -name opt.csv) > $W/merge.log
sed 's/Counter.*//' $W/merge.log
# hangi kaynak kaç bulmacada en iyi (izin/lisans incelemesi için)
python3 -c "import re,sys,ast; t=open(sys.argv[1]).read(); m=re.search(r'Counter\((\{.*\})\)', t); [print(v, k) for k, v in sorted(ast.literal_eval(m.group(1)).items(), key=lambda x: -x[1])] if m else None" $W/merge.log > $W/sources.txt || true
python3 $REPO/opt/vio.py to data/puzzles.csv $W/merged.csv $W/m.txt
$REPO/opt/resynth $W/m.txt $W/mo.txt 5 3 3
python3 $REPO/opt/vio.py from data/puzzles.csv $W/mo.txt $W/merged.csv $W/opt.csv
NEW=$(python3 validate.py data/puzzles.csv $W/opt.csv | tail -1 | sed 's/.*score=//')
OLD=$(python3 validate.py data/puzzles.csv submission_best.csv | tail -1 | sed 's/.*score=//')
echo "old=$OLD new=$NEW"
JUMP=${JUMP:-400}
if [ "$NEW" -lt "$OLD" ] && [ $((OLD - NEW)) -gt "$JUMP" ] && [ "${FORCE:-0}" != 1 ]; then
  # Büyük sıçrama: izinsiz paylaşılmış bir dosya (ör. Amin'in 127.539'luk sızan dosyası) bir dataset'e
  # yeniden yüklenmiş olabilir. Otomatik gönderme; kaynakları elle incele, sonra FORCE=1 ile ya da elle gönder.
  cp $W/opt.csv $ROOT/submission_candidate.csv; cp $W/sources.txt $ROOT/candidate_sources.txt
  echo "HOLD: kazanç $((OLD - NEW)) > $JUMP, otomatik gönderilmedi. Aday: $ROOT/submission_candidate.csv, kaynaklar: $ROOT/candidate_sources.txt"
  head -5 $W/sources.txt
elif [ "$NEW" -lt "$OLD" ]; then
  cp $W/opt.csv submission_best.csv
  kaggle competitions submit -c santa-2026 -f submission_best.csv -m "auto: public merge + resynth ($NEW)" | tail -1
fi
