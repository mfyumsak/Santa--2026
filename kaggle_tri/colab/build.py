"""Colab Pro defterini üretir (furkan 2026-12-08): kaggle_tri/ktpu/run.py sürücüsünü gömer, girdileri Kaggle'dan (özel dataset) indirir,
her tur sonunda çıktıyı özel <kullanıcı>/santa2026-colab-out veri setine yükler; pipeline (fast_merge.sh / update.sh) oradan birleştirir.
Kullanım: python3 kaggle_tri/colab/build.py [çıktı.ipynb]"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
RUN = (HERE.parent / "ktpu" / "run.py").read_text()
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "santa2026_colab.ipynb"

def md(s): return {"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(True)}
def code(s): return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n").splitlines(True)}

cells = [
md("""
# Santa 2026 triwalk (Colab Pro)

Kaggle TPU kernelimizin aynı sürücüsü (goodpjw2008'in Apache-2.0 triwalk motoru), burada Colab makinesinin işlemci çekirdeklerinde çalışır.

1. **Çalışma ortamı:** Runtime > Change runtime type. Yalnız işlemci kullanılır: aynı çekirdek sayısında CPU (High-RAM) TPU/GPU'dan çok daha az compute unit harcar. İlk hücre çekirdek sayısını yazar.
2. **Kaggle anahtarı:** soldaki anahtar simgesi (Secrets) > `KAGGLE_USERNAME` ve `KAGGLE_KEY` ekle (kaggle.json'daki değerler), "Notebook access" açık olsun. Anahtar deftere yazılmaz.
3. **Runtime > Run all.** Sekmeyi açık bırak (Pro'da arka planda çalışma yok). Her tur (~45-50 dk) sonunda sonuçlar özel `santa2026-colab-out` veri setine yüklenir; saatlik birleştirme oradan alır. Oturum kesilirse en fazla son tur kaybolur.
"""),
code("""
import os, subprocess
print("İşlemci çekirdeği:", os.cpu_count())
print(subprocess.run("lscpu | grep -m1 'Model name'; free -g | head -2", shell=True, capture_output=True, text=True).stdout)
"""),
code("""
import os
HOURS = 6.0      # koşu süresi (saat); compute unit harcamasını Colab'ın Resources panelinden izle
GROUPS = "AH"    # A: en iyi programlardan yürüyüş, H: son değişen bulmacalara ikinci yuva (TPU'nun L/B deneyine karışmaz)
# az çekirdekte tüm bulmacalar tek turda saatler sürer: A işleri her turda sıradaki dilimden (işçi başına 30 bulmaca, tur ~1,5 sa);
# sonuçlar tur sonunda yüklendiği için kesilirse en fazla bir tur kaybolur
CHUNK = 0 if (os.cpu_count() or 8) >= 64 else max(30, ((os.cpu_count() or 8) - 2) * 30)
print("çekirdek", os.cpu_count(), "| tur başına A bulmacası", CHUNK or "hepsi")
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
I=/content/input; rm -rf $I; mkdir -p $I/santa-2026 $I/santa2026-best-programs $I/dag
kaggle competitions download -c santa-2026 -p $I/santa-2026 -q
(cd $I/santa-2026 && for z in *.zip; do unzip -o -q "$z" && rm "$z"; done)
kaggle datasets download -d $KAGGLE_USER/santa2026-best-programs -p $I/santa2026-best-programs --unzip -q
kaggle datasets download -d goodpjw2008/santa-2026-dag-lns-programs -f triwalk.cpp -p $I/dag -q || echo "triwalk.cpp inmedi: statik ikili kullanılacak"
(cd $I/dag && for z in *.zip; do [ -f "$z" ] && unzip -o -q "$z" && rm "$z"; done; true)
rm -rf /content/prev; mkdir -p /content/prev; kaggle datasets download -d $KAGGLE_USER/santa2026-colab-out -f cur.csv -p /content/prev -q || echo "önceki Colab durumu yok (ilk koşu)"
(cd /content/prev && for z in *.zip; do [ -f "$z" ] && unzip -o -q "$z" && rm "$z"; done; true)
find $I -type f | sort
"""),
code("%%writefile /content/run.py\n" + RUN),
code("""
%%writefile /content/upload.py
# Tur sonunda çağrılır: çıktıyı ÖZEL (private) <kullanıcı>/santa2026-colab-out veri setinin yeni sürümü olarak yükler.
import fcntl, json, os, shutil, subprocess, sys, time
W, O, U = "/content/working", "/content/colab_out", os.environ["KAGGLE_USER"]
lock = open("/content/upload.lock", "w")
try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError: sys.exit(0)   # önceki yükleme sürüyor
os.makedirs(O, exist_ok=True)
for f in ["submission.csv", "cur.csv", "linv.csv", "history.json", "abstats.json"]:
    if os.path.exists(f"{W}/{f}"): shutil.copy(f"{W}/{f}", f"{O}/{f}")
json.dump({"title": "santa2026 colab out", "id": f"{U}/santa2026-colab-out", "licenses": [{"name": "CC0-1.0"}]}, open(f"{O}/dataset-metadata.json", "w"))
msg = "colab " + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
r = subprocess.run(["kaggle", "datasets", "version", "-p", O, "-m", msg, "-q"], capture_output=True, text=True)
out = r.stdout + r.stderr
if r.returncode != 0 or "not found" in out.lower() or "404" in out:
    r = subprocess.run(["kaggle", "datasets", "create", "-p", O, "-q"], capture_output=True, text=True)   # ilk kez; --public YOK = özel
    out = r.stdout + r.stderr
print(time.strftime("%H:%M:%S"), "upload:", out.strip()[-300:], flush=True)
"""),
code("""
import os, subprocess, sys, shutil
shutil.rmtree("/content/working", ignore_errors=True)
env = dict(os.environ, SANTA_INP="/content/input", SANTA_WORK="/content/working", NOBENCH="1", TRI_GROUPS=GROUPS, CHUNK=str(CHUNK), CUR_EXTRA="/content/prev/cur.csv",
           BUDGET=str(HOURS * 3600), ROUND_HOOK="python3 /content/upload.py >> /content/upload.log 2>&1")
p = subprocess.Popen([sys.executable, "/content/run.py"], env=env, cwd="/content", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
for line in p.stdout: print(line, end="", flush=True)
p.wait()
subprocess.run([sys.executable, "/content/upload.py"])
print(open("/content/upload.log").read()[-3000:] if os.path.exists("/content/upload.log") else "")
"""),
]
nb = {"cells": cells, "metadata": {"colab": {"provenance": []}, "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 0}
OUT.write_text(json.dumps(nb, ensure_ascii=False, indent=1))
print("yazıldı", OUT, len(cells), "hücre")
