#!/bin/bash
# Colab D2 kopma bekçisi (furkan 2026-12-15: "kopmayı farkedince bana hemen haber ver").
# Defter her ~10 dk'lık parçadan sonra en geç 30 dk'da bir santa2026-d2colab-out'a yükler; son yükleme
# STALE_MIN dakikadan eskiyse ve bu yükleme için daha önce uyarılmadıysa "COLAB D2 STALE" yazar.
# Durum: $ROOT/colab_d2_alerted (uyarılan son yükleme zamanı). Yeni yükleme gelince kendiliğinden sıfırlanır.
ROOT=/mnt/project-files/santa2026; ST=${ST:-$ROOT/colab_d2_alerted}
for t in 1 2 3 4; do L=$(timeout 90 kaggle datasets list --mine -s d2colab -v 2>/dev/null) && break; L=""; [ $t -lt 4 ] && sleep 45; done   # fast_merge sonrası 429 olabiliyor
[ -n "$L" ] || { echo "COLAB D2 CHECK FAIL"; exit 0; }
CSVDATA="$L" python3 -I - "$ST" "${STALE_MIN:-60}" <<'PY'
import csv, io, os, sys, datetime as dt
st, lim = sys.argv[1], int(sys.argv[2])
rows = [r for r in csv.DictReader(io.StringIO(os.environ["CSVDATA"])) if r.get("ref") == "mfurkanyumsak/santa2026-d2colab-out"]
if not rows: print("COLAB D2 CHECK FAIL: dataset yok"); sys.exit()
ts = rows[0]["lastUpdated"][:19]
age = (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.datetime.fromisoformat(ts)).total_seconds() / 60
try: old = open(st).read().strip()
except OSError: old = ""
if age <= lim: print(f"COLAB D2 OK: son yükleme {ts} UTC ({age:.0f} dk önce)")
elif old == ts: print(f"COLAB D2 still stale (zaten bildirildi): son yükleme {ts} UTC ({age:.0f} dk önce)")
else:
    open(st, "w").write(ts + "\n")
    print(f"COLAB D2 STALE: son yükleme {ts} UTC ({age:.0f} dk önce)")
PY
