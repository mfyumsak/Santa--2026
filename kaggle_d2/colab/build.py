"""Colab Pro GPU defteri (furkan 2026-12-14 "yine çok geri düştük"): Kaggle T4 D2 çekirdeğimizin aynı sürücüsü (kaggle_d2/driver.py +
Nagi'nin Apache-2.0 motoru, değiştirilmeden) Colab'ın A100/L4 GPU'sunda. Girdiler Kaggle'dan (yarışma verisi + özel santa2026-best-programs),
her parçadan (~10 dk) sonra çıktı ÖZEL <kullanıcı>/santa2026-d2colab-out veri setine yüklenir; fast_merge.sh / update.sh oradan birleştirir.
İki paralel oturum (furkan 2026-12-15 "evet"): SLOT 1 -> santa2026-d2colab-out, SLOT 2 -> santa2026-d2colab2-out; bulmacalar
md5(id) ile ikiye bölünür (driver D2_SLOT), iki oturum aynı bulmacayı koşmaz ve birbirinin çıktısını ezmez.
Kullanım: python3 kaggle_d2/colab/build.py  (iki defter yazar: santa2026_d2_colab.ipynb = oturum 1, santa2026_d2_colab_2.ipynb = oturum 2)"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; D = HERE.parent
s = (D / "driver.py").read_text()
s = s.replace("__HPP_SRC__", repr((D / "src/gpjw_engine_ts.hpp").read_text())).replace("__CU_SRC__", repr((D / "src/gpu_d2_triwalk.cu").read_text()))
assert "__HPP_SRC__" not in s and 'os.environ.get("D2_HOOK"' in s

def md(t): return {"cell_type": "markdown", "metadata": {}, "source": t.strip("\n").splitlines(True)}
def code(t): return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": t.strip("\n").splitlines(True)}

cells = [
md("""
# Santa 2026 GPU D2 (Colab Pro), oturum __SLOT__

Kaggle'daki özel T4 D2 çekirdeğimizin aynısı (Nagi'nin Apache-2.0 GPU D2 Lateral Rebuild motoru), burada Colab'ın daha güçlü GPU'sunda çalışır.

1. **Çalışma ortamı:** Runtime > Change runtime type > **L4 GPU** (A100 de olur). High-RAM gerekmez.
   İki defter var: oturum 1 ve oturum 2. İkisini aynı anda ayrı sekmelerde çalıştırabilirsin; bulmacaları ikiye bölüşürler, aynı bulmacayı koşmazlar.
   Yalnız birini çalıştıracaksan aşağıda `NSLOT = 1` yap (o zaman bütün bulmacaları o koşar).
2. **Kaggle anahtarı:** soldaki anahtar simgesi (Secrets): `KAGGLE_USERNAME` ve `KAGGLE_KEY` zaten varsa bu defter için de "Notebook access" anahtarını aç. Anahtar deftere yazılmaz.
3. **Runtime > Run all.** Sekmeyi açık bırak (Pro'da arka planda çalışma yok). Her parça (~10 dk) sonunda sonuçlar özel `__DS__` veri setine yüklenir, saatlik birleştirme oradan alır. Oturum kesilirse en fazla son parça kaybolur; yeniden "Run all" yeterli.
4. Compute unit harcamasını sağ üstteki Resources panelinden izle. Süreyi aşağıdaki `HOURS` ile değiştirebilirsin.
"""),
code("""
!nvidia-smi --query-gpu=name,memory.total,compute_cap --format=csv
!nvcc --version | tail -2
import os; print("İşlemci çekirdeği:", os.cpu_count())
"""),
code("""
HOURS = 12.0  # koşu süresi (saat); birim bol (12-15: 511 birim, L4 ~2,7/saat)
TPER = 150    # bulmaca başına saniye (Kaggle T4 ile aynı)
CHUNK = 4     # bir motor çağrısındaki bulmaca sayısı (~10 dk)
BURST = "0.28"   # GPU çağrıları arası CPU yürüyüş dilimi (sn); "0.28,0.12" gibi virgüllü = parçalar dönüşümlü (A/B), tek değer = sabit
SLOT = __SLOT__     # bu defterin oturum numarası (1 veya 2); çıktı veri seti buna göre seçilir
NSLOT = 2    # aynı anda kaç oturum çalışıyor; tek oturumda 1 yap
"""),
code("""
!pip -q install --upgrade kaggle
import os, json
from google.colab import userdata
u, k = userdata.get("KAGGLE_USERNAME"), userdata.get("KAGGLE_KEY")
os.makedirs(os.path.expanduser("~/.kaggle"), exist_ok=True)
p = os.path.expanduser("~/.kaggle/kaggle.json")
with open(p, "w") as f: json.dump({"username": u, "key": k}, f)
os.chmod(p, 0o600)
os.environ["KAGGLE_USER"] = u
print("Kaggle kullanıcısı:", u)
"""),
code("""
%%bash
set -e
I=/content/input; rm -rf $I; mkdir -p $I/santa-2026 $I/santa2026-best-programs
kaggle competitions download -c santa-2026 -p $I/santa-2026 -q
(cd $I/santa-2026 && for z in *.zip; do unzip -o -q "$z" && rm "$z"; done)
kaggle datasets download -d $KAGGLE_USER/santa2026-best-programs -f best.csv -p $I/santa2026-best-programs -q
kaggle datasets download -d $KAGGLE_USER/santa2026-best-programs -f hot.txt -p $I/santa2026-best-programs -q || echo "hot.txt yok"
(cd $I/santa2026-best-programs && for z in *.zip; do [ -f "$z" ] && unzip -o -q "$z" && rm "$z"; done; true)
ls -la $I/santa-2026 $I/santa2026-best-programs
"""),
code("%%writefile /content/d2_run.py\n" + s),
code("""
%%writefile /content/upload.py
# Her parçadan sonra çağrılır: çıktıyı ÖZEL (private) <kullanıcı>/<D2_DS> veri setinin yeni sürümü olarak yükler (oturum 1: santa2026-d2colab-out, 2: santa2026-d2colab2-out).
import fcntl, json, os, shutil, subprocess, sys, time
W, O, U, DS = "/content/working", "/content/d2colab_out", os.environ["KAGGLE_USER"], os.environ["D2_DS"]
lock = open("/content/upload.lock", "w")
try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError: sys.exit(0)   # önceki yükleme sürüyor
# yeni kısaltma varsa hemen, yoksa en fazla 30 dakikada bir (Kaggle'da gereksiz sürüm birikmesin); FINAL=1 her zaman yükler
nwin = max(0, sum(1 for _ in open(f"{W}/found.csv")) - 1) if os.path.exists(f"{W}/found.csv") else 0
st = json.load(open("/content/upload_state.json")) if os.path.exists("/content/upload_state.json") else {"wins": 0, "t": 0}
if not os.environ.get("FINAL") and nwin <= st["wins"] and time.time() - st["t"] < 1800: sys.exit(0)
os.makedirs(O, exist_ok=True)
for f in ["submission.csv", "found.csv", "d2_log.txt", "d2_summary.json", "d2_ab.json"]:
    if os.path.exists(f"{W}/{f}"): shutil.copy(f"{W}/{f}", f"{O}/{f}")
json.dump({"title": DS.replace("-", " "), "id": f"{U}/{DS}", "licenses": [{"name": "CC0-1.0"}]}, open(f"{O}/dataset-metadata.json", "w"))
msg = DS + " " + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
r = subprocess.run(["kaggle", "datasets", "version", "-p", O, "-m", msg, "-q"], capture_output=True, text=True)
out = r.stdout + r.stderr
if r.returncode != 0 or "not found" in out.lower() or "404" in out:
    r = subprocess.run(["kaggle", "datasets", "create", "-p", O, "-q"], capture_output=True, text=True)   # ilk kez; --public YOK = özel
    out = r.stdout + r.stderr
json.dump({"wins": nwin, "t": time.time()}, open("/content/upload_state.json", "w"))
print(time.strftime("%H:%M:%S"), "upload: wins", nwin, out.strip()[-300:], flush=True)
"""),
code("""
import os, subprocess, sys, shutil
os.environ["D2_DS"] = "santa2026-d2colab-out" if SLOT == 1 else f"santa2026-d2colab{SLOT}-out"
shutil.rmtree("/content/working", ignore_errors=True); os.makedirs("/content/working")
env = dict(os.environ, D2_INP="/content/input", D2_WORK="/content/working", BUDGET=str(HOURS * 3600), TPER=str(TPER), CHUNK=str(CHUNK), D2_BURST=BURST, D2_SLOT=f"{SLOT}/{NSLOT}" if NSLOT > 1 else "",
           D2_HOOK="python3 /content/upload.py >> /content/upload.log 2>&1")
p = subprocess.Popen([sys.executable, "/content/d2_run.py"], env=env, cwd="/content", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
for line in p.stdout: print(line, end="", flush=True)
p.wait()
subprocess.run([sys.executable, "/content/upload.py"], env=dict(os.environ, FINAL="1"))
print(open("/content/upload.log").read()[-3000:] if os.path.exists("/content/upload.log") else "")
"""),
]
nb = {"cells": cells, "metadata": {"colab": {"provenance": [], "gpuType": "L4"}, "accelerator": "GPU",
      "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 0}
T = json.dumps(nb, ensure_ascii=False, indent=1)
for SL in (1, 2):   # aynı defter, oturum numarası ve çıktı veri seti farklı
    DS = "santa2026-d2colab-out" if SL == 1 else f"santa2026-d2colab{SL}-out"
    OUT = HERE / ("santa2026_d2_colab.ipynb" if SL == 1 else f"santa2026_d2_colab_{SL}.ipynb")
    OUT.write_text(T.replace("__SLOT__", str(SL)).replace("__DS__", DS))
    print("yazıldı", OUT, len(cells), "hücre")
