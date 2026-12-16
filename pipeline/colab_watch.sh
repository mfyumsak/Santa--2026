#!/bin/bash
# Colab D2 kopma bekçisi (furkan 2026-12-15: "kopmayı farkedince bana hemen haber ver").
# Defter her ~10 dk'lık parçadan sonra en geç 30 dk'da bir kendi veri setine yükler (oturum 1: santa2026-d2colab-out,
# oturum 2: santa2026-d2colab2-out, 12-15'ten beri). Son yükleme STALE_MIN dakikadan eskiyse ve bu yükleme için daha önce
# uyarılmadıysa "COLAB D2 STALE" yazar. Durum: $ROOT/colab_d2_alerted (oturum 1), colab_d2_2_alerted (oturum 2):
# uyarılan son yükleme zamanı; yeni yükleme gelince kendiliğinden sıfırlanır. Henüz hiç yüklemesi olmayan oturum atlanır.
ROOT=/mnt/project-files/santa2026; ST=${ST:-$ROOT/colab_d2_alerted}
# Kapatma (furkan 2026-12-16: Colab o günün mesai bitiminden sonra Santa için çalıştırılmayacak): $ROOT/colab_off içinde
# "YYYY-MM-DD HH:MM" (UTC) varsa o andan sonra hiç kontrol/uyarı yok, sadece OFF yazar.
OFF=$(head -1 $ROOT/colab_off 2>/dev/null)
if [ -n "$OFF" ] && [ "$(date -u '+%Y-%m-%d %H:%M')" \> "$OFF" ]; then echo "COLAB D2 OFF: $OFF UTC'den beri izlenmiyor"; exit 0; fi
for t in 1 2 3 4; do L=$(timeout 90 kaggle datasets list --mine -s d2colab -v 2>/dev/null) && break; L=""; [ $t -lt 4 ] && sleep 45; done   # fast_merge sonrası 429 olabiliyor
[ -n "$L" ] || { echo "COLAB D2 CHECK FAIL"; exit 0; }
CSVDATA="$L" python3 -I - "$ST" "${STALE_MIN:-60}" <<'PY'
import csv, io, os, sys, datetime as dt
st1, lim = sys.argv[1], int(sys.argv[2])
rows = {r.get("ref"): r for r in csv.DictReader(io.StringIO(os.environ["CSVDATA"]))}
for name, ref, st in [("", "mfurkanyumsak/santa2026-d2colab-out", st1),
                      (" (oturum 2)", "mfurkanyumsak/santa2026-d2colab2-out", st1.replace("colab_d2_alerted", "colab_d2_2_alerted"))]:
    if ref not in rows:
        if not name: print("COLAB D2 CHECK FAIL: dataset yok")
        continue
    ts = rows[ref]["lastUpdated"][:19]
    age = (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.datetime.fromisoformat(ts)).total_seconds() / 60
    try: old = open(st).read().strip()
    except OSError: old = ""
    if age <= lim: print(f"COLAB D2{name} OK: son yükleme {ts} UTC ({age:.0f} dk önce)")
    elif old == ts: print(f"COLAB D2{name} still stale (zaten bildirildi): son yükleme {ts} UTC ({age:.0f} dk önce)")
    else:
        open(st, "w").write(ts + "\n")
        print(f"COLAB D2{name} STALE: son yükleme {ts} UTC ({age:.0f} dk önce)")
PY
