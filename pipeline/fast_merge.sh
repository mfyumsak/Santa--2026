#!/bin/bash
# Hızlı birleştirme (2026-12-03): yalnız son günlerde kazanç getiren herkese açık kaynakları ($ROOT/fast_sources.txt,
# "k sahip/notebook" ya da "d sahip/dataset") indir, en iyi dosyayla birleştir, doğrula, daha iyiyse hemen gönder.
# Amaç: herkese açık yeni programları saatler yerine dakikalar içinde almak (eşit skorda önce gönderen önde).
# update.sh'nin tam taramasının yerini tutmaz; o 3 saatte bir sürer. Kullanım: WORK=dir bash fast_merge.sh
set -e
ROOT=/mnt/project-files/santa2026; W=${WORK:?}; D2PUSH=$(cd "$(dirname "$0")" && pwd)/d2_push.sh
# tam birleştirme (update.sh) çalışıyorsa çık (eq_chain/cone yalnız son saniyelerinde yazar): ikisi aynı anda submission_best.csv'ye yazmasın
pgrep -f "pipeline/update\.sh" >/dev/null && { echo "FAST SKIP: başka bir birleştirme çalışıyor"; exit 0; }
# 2026-12-05: eski çalışma dizinleri konteynerin disk payını doldurdu (16:40 UTC rutini "No space left"). Kardeş dizinlerden
# 3 saatten eski fast_* ve 12 saatten eski light_/full_/lb_ dizinlerini sil (hepsi yeniden üretilebilir indirmeler).
P=$(dirname "$W"); find "$P" -maxdepth 1 -type d -name 'fast_*' -mmin +180 -exec rm -r {} + 2>/dev/null || true
find "$P" -maxdepth 1 -type d \( -name 'light_*' -o -name 'full_*' -o -name 'lb_*' \) -mmin +720 -exec rm -r {} + 2>/dev/null || true
mkdir -p $W; cd $W
# 2026-12-22: Kaggle 429'ları. Arka arkaya 3 adet 429 görülürse bu saatin kalan Kaggle indirmeleri atlanır (sınırı uzatmamak için).
N429=0
kg() { [ $N429 -ge 3 ] && return 0; local out; out=$(timeout ${KT:-120} kaggle "$@" </dev/null 2>&1) || true
  if echo "$out" | grep -qE "429|rate limited"; then N429=$((N429+1)); else N429=0; fi; return 0; }
while read kind ref; do
  [ -z "$ref" ] && continue; d=$(echo $ref | tr / _)
  case $kind in
    k) mkdir -p k_$d; kg kernels output $ref -p k_$d;;
    d) mkdir -p d_$d; KT=180 kg datasets download -d $ref -p d_$d --unzip;;
  esac
done < $ROOT/fast_sources.txt
# kendi kernellerimizin (5 CPU triwalk + TPU) son tamamlanan çıktısından yalnız submission.csv (doğrulanmış kısalmalar):
# kazançları 3 saatlik tam birleştirmeyi beklemeden alır (furkan 2026-12-04). TPU'nun binlerce tur dosyası indirilmez.
for kk in santa2026-triwalk-private-0 santa2026-triwalk-private-1 santa2026-triwalk-private-2 santa2026-triwalk-private-3 santa2026-triwalk-private-4 santa2026-triwalk-private-tpu santa2026-d2-gpu-private; do
  mkdir -p own_$kk; KT=90 kg kernels output mfurkanyumsak/$kk -p own_$kk --file-pattern '^submission\.csv$' --page-size 200
done
# Colab Pro koşusu (furkan 2026-12-08): defter her tur sonunda özel veri setine yükler (kaggle_tri/colab/)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): mkdir -p own_colab; timeout 120 kaggle datasets download -d mfurkanyumsak/santa2026-colab-out -f submission.csv -p own_colab >/dev/null 2>&1 || true
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): (cd own_colab && for z in *.zip; do [ -f "$z" ] && unzip -o -q "$z" && rm "$z"; done; true)
# Colab GPU D2 (furkan 2026-12-14): defter her parçadan sonra özel veri setine yükler (kaggle_d2/colab/)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): mkdir -p own_d2colab; timeout 120 kaggle datasets download -d mfurkanyumsak/santa2026-d2colab-out -f submission.csv -p own_d2colab >/dev/null 2>&1 || true
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): (cd own_d2colab && for z in *.zip; do [ -f "$z" ] && unzip -o -q "$z" && rm "$z"; done; true)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): mkdir -p own_d2colab2; timeout 120 kaggle datasets download -d mfurkanyumsak/santa2026-d2colab2-out -f submission.csv -p own_d2colab2 >/dev/null 2>&1 || true   # Colab D2 oturum 2 (12-15)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): (cd own_d2colab2 && for z in *.zip; do [ -f "$z" ] && unzip -o -q "$z" && rm "$z"; done; true)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): mkdir -p own_d2rent; timeout 120 kaggle datasets download -d mfurkanyumsak/santa2026-d2rent-out -f submission.csv -p own_d2rent >/dev/null 2>&1 || true   # kiralık GPU D2 (kaggle_d2/rent/)
# 2026-12-22 kapalı (Colab 12-16'da bitti, kiralık yok): (cd own_d2rent && for z in *.zip; do [ -f "$z" ] && unzip -o -q "$z" && rm "$z"; done; true)
# GPU D2 (furkan 2026-12-10 "30 sa/hafta, sürekli it"): oturum bittiyse tam çıktıyı arşivle (submission.csv bu birleştirmeye girer)
# ve yenisini it. d2_enabled yoksa ya da bütçe dolduysa hiçbir şey yapmaz.
WORK=$W bash $D2PUSH 2>&1 | sed 's/^/  /' || true
# 2026-12-21 takım birleşmesi (Elvis GEM + swp + furkan): takım arkadaşlarının son 50 gönderiminden en iyi skorlu dosyayı
# (bizim submission_best.csv adlı gönderimlerimiz hariç) indir; özel proje klasöründe ref ile önbelleğe al, birleştirmeye kat.
mkdir -p team $ROOT/team_cache
[ $N429 -ge 3 ] || timeout 120 kaggle competitions submissions santa-2026 --format json --page-size 50 </dev/null 2>/dev/null > team/subs.json || true
[ $N429 -ge 3 ] && echo "FAST RATE-LIMITED: Kaggle 429, bu saatin kalan indirmeleri atlandı" || true
REF=$(python3 -I - team/subs.json <<'PY' || true
import json, sys
try: t = open(sys.argv[1]).read(); S = json.loads(t[t.find("["):])  # 2026-12-22: CLI "outdated version" warning line before the JSON
except Exception: sys.exit()
c = [s for s in S if s.get("status") == "SubmissionStatus.COMPLETE" and s.get("publicScore") and s.get("fileName") != "submission_best.csv"]
if c: print(min(c, key=lambda s: float(s["publicScore"]))["ref"])
PY
)
if [ -n "$REF" ]; then
  [ -s $ROOT/team_cache/$REF.csv ] || { timeout 120 kaggle competitions submission-download $REF -p team -q >/dev/null 2>&1 && mv team/$REF.raw $ROOT/team_cache/$REF.csv; } || true
  [ -s $ROOT/team_cache/$REF.csv ] && cp $ROOT/team_cache/$REF.csv team/team_$REF.csv || true
fi
cd $ROOT
python3 merge.py data/puzzles.csv $W/merged.csv submission_best.csv $(ls own_gains.csv local_found.csv 2>/dev/null) $(find $W -name "*.csv" -size +100k ! -name merged.csv) > $W/merge.log
NEW=$(python3 validate.py data/puzzles.csv $W/merged.csv | tail -1 | sed 's/.*score=//')
OLD=$(python3 validate.py data/puzzles.csv submission_best.csv | tail -1 | sed 's/.*score=//')
echo "FAST old=$OLD new=$NEW"
if [ "$NEW" -lt "$OLD" ] && [ $((OLD - NEW)) -gt 400 ]; then
  echo "FAST HOLD: kazanç $((OLD - NEW)) > 400, gönderilmedi (kaynakları incele)"
elif [ "$NEW" -lt "$OLD" ]; then
  cp $W/merged.csv submission_best.csv
  timeout 300 kaggle competitions submit -c santa-2026 -f submission_best.csv -m "fast merge ($NEW)" 2>&1 | tail -1
fi
