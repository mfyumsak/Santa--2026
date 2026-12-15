#!/bin/bash
# Santa 2026 · kiralık NVIDIA GPU makinesinde sürekli D2 (Nagi'nin Apache-2.0 motoru + bizim sürücümüz, kaggle_d2/).
# Makinede (CUDA "devel" imajı: nvcc gerekli), terminalde:
#   export KAGGLE_USERNAME=<kaggle kullanıcı adın>
#   read -s KAGGLE_KEY && export KAGGLE_KEY        # anahtarı yapıştır + Enter (ekranda görünmez, dosyaya yazılmaz)
#   curl -fsSL https://raw.githubusercontent.com/mfyumsak/Santa--2026/refs/heads/claude/triwalk-hot-cycle/kaggle_d2/rent/start.sh | bash
# İzle: tail -f ~/santa_d2/loop.log      Durdur: pkill -f santa_d2_loop; pkill -f run.py
# Sonuçlar özel dataset mfurkanyumsak/santa2026-d2rent-out'a gider; saatlik birleştirmemiz oradan alır.
set -eu
: "${KAGGLE_USERNAME:?önce KAGGLE_USERNAME ayarla}" "${KAGGLE_KEY:?önce KAGGLE_KEY ayarla}"
export D2_ROOT=${D2_ROOT:-$HOME/santa_d2}; mkdir -p "$D2_ROOT"; cd "$D2_ROOT"
RAW=${D2_RAW:-https://raw.githubusercontent.com/mfyumsak/Santa--2026/refs/heads/claude/triwalk-hot-cycle/kaggle_d2}
command -v nvidia-smi >/dev/null || { echo "HATA: nvidia-smi yok. NVIDIA GPU'lu bir makine seç."; exit 1; }
[ -x /usr/local/cuda/bin/nvcc ] && export PATH="$PATH:/usr/local/cuda/bin"
command -v nvcc >/dev/null || { echo "HATA: nvcc yok. CUDA 'devel' imajı seç (ör. adında -devel- geçen PyTorch/CUDA imajı)."; exit 1; }
command -v python3 >/dev/null || { echo "HATA: python3 yok."; exit 1; }
if pgrep -f santa_d2_loop >/dev/null; then echo "Zaten çalışıyor: tail -f $D2_ROOT/loop.log"; exit 0; fi
python3 -m pip install -q --upgrade kaggle 2>&1 | tail -2 || true
for f in driver.py build.py src/gpjw_engine_ts.hpp src/gpu_d2_triwalk.cu src/NOTICE.md rent/loop.sh rent/tools.py; do
  mkdir -p "kaggle_d2/$(dirname "$f")"; curl -fsSL "$RAW/$f" -o "kaggle_d2/$f"
done
python3 kaggle_d2/build.py >/dev/null
cp kaggle_d2/kernel/run.py run.py; cp kaggle_d2/rent/loop.sh kaggle_d2/rent/tools.py .
nvidia-smi -L; echo "CPU: $(nproc)"
nohup setsid bash loop.sh santa_d2_loop > loop.log 2>&1 < /dev/null &
sleep 3; tail -3 loop.log || true
echo "Başladı. İlk tur ~1 dk içinde derlenir. İzlemek için: tail -f $D2_ROOT/loop.log"
