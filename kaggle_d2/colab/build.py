"""Colab Pro GPU defteri (furkan 2026-12-14 "yine çok geri düştük"): Kaggle T4 D2 çekirdeğimizin aynı sürücüsü (kaggle_d2/driver.py +
Nagi'nin Apache-2.0 motoru, değiştirilmeden) Colab'ın A100/L4 GPU'sunda. Girdiler Kaggle'dan (yarışma verisi + özel santa2026-best-programs),
her parçadan (~10 dk) sonra çıktı ÖZEL <kullanıcı>/santa2026-d2colab-out veri setine yüklenir; fast_merge.sh / update.sh oradan birleştirir.
Kullanım: python3 kaggle_d2/colab/build.py [çıktı.ipynb]"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; D = HERE.parent
s = (D / "driver.py").read_text()
s = s.replace("__HPP_SRC__", repr((D / "src/gpjw_engine_ts.hpp").read_text())).replace("__CU_SRC__", repr((D / "src/gpu_d2_triwalk.cu").read_text()))
assert "__HPP_SRC__" not in s and 'os.environ.get("D2_HOOK"' in s
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "santa2026_d2_colab.ipynb"

def md(t): return {"cell_type": "markdown", "metadata": {}, "source": t.strip("\n").splitlines(True)}
def code(t): return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": t.strip("\n").splitlines(True)}

cells = [
md("""
# Santa 2026 GPU D2 (Colab Pro)

Kaggle'daki özel T4 D2 çekirdeğimizin aynısı (Nagi'nin Apache-2.0 GPU D2 Lateral Rebuild motoru), burada Colab'ın daha güçlü GPU'sunda çalışır.

1. **Çalışma ortamı:** Runtime > Change runtime type > **A100 GPU** (yoksa **L4 GPU**). High-RAM gerekmez.
2. **Kaggle anahtarı:** soldaki anahtar simgesi (Secrets): `KAGGLE_USERNAME` ve `KAGGLE_KEY` zaten varsa bu defter için de "Notebook access" anahtarını aç. Anahtar deftere yazılmaz.
3. **Runtime > Run all.** Sekmeyi açık bırak (Pro'da arka planda çalışma yok). Her parça (~10 dk) sonunda sonuçlar özel `santa2026-d2colab-out` veri setine yüklenir, saatlik birleştirme oradan alır. Oturum kesilirse en fazla son parça kaybolur; yeniden "Run all" yeterli.
4. Compute unit harcamasını sağ üstteki Resources panelinden izle. Süreyi aşağıdaki `HOURS` ile değiştirebilirsin.
"""),
code("""
!nvidia-smi --query-gpu=name,memory.total,compute_cap --format=csv
!nvcc --version | tail -2
import os; print("İşlemci çekirdeği:", os.cpu_count())
"""),
code("""
HOURS = 6.0   # koşu süresi (saat)
TPER = 150    # bulmaca başına saniye (Kaggle T4 ile aynı)
CHUNK = 4     # bir motor çağrısındaki bulmaca sayısı (~10 dk)
BURST = "0.28,0.12"   # GPU çağrıları arası CPU yürüyüş dilimi (sn); virgüllü = parçalar dönüşümlü (A/B), tek değer = sabit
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
# Her parçadan sonra çağrılır: çıktıyı ÖZEL (private) <kullanıcı>/santa2026-d2colab-out veri setinin yeni sürümü olarak yükler.
import fcntl, json, os, shutil, subprocess, sys, time
W, O, U = "/content/working", "/content/d2colab_out", os.environ["KAGGLE_USER"]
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
json.dump({"title": "santa2026 d2colab out", "id": f"{U}/santa2026-d2colab-out", "licenses": [{"name": "CC0-1.0"}]}, open(f"{O}/dataset-metadata.json", "w"))
msg = "d2colab " + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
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
shutil.rmtree("/content/working", ignore_errors=True); os.makedirs("/content/working")
env = dict(os.environ, D2_INP="/content/input", D2_WORK="/content/working", BUDGET=str(HOURS * 3600), TPER=str(TPER), CHUNK=str(CHUNK), D2_BURST=BURST,
           D2_HOOK="python3 /content/upload.py >> /content/upload.log 2>&1")
p = subprocess.Popen([sys.executable, "/content/d2_run.py"], env=env, cwd="/content", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
for line in p.stdout: print(line, end="", flush=True)
p.wait()
subprocess.run([sys.executable, "/content/upload.py"], env=dict(os.environ, FINAL="1"))
print(open("/content/upload.log").read()[-3000:] if os.path.exists("/content/upload.log") else "")
"""),
]
nb = {"cells": cells, "metadata": {"colab": {"provenance": [], "gpuType": "A100"}, "accelerator": "GPU",
      "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 0}
OUT.write_text(json.dumps(nb, ensure_ascii=False, indent=1))
print("yazıldı", OUT, len(cells), "hücre")
