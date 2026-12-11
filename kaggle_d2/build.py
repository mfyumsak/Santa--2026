"""kaggle_d2/kernel/run.py'yi driver.py + src/ (Nagi'nin Apache-2.0 motoru) ile üretir. Kullanım: python3 kaggle_d2/build.py"""
from pathlib import Path
D = Path(__file__).resolve().parent
s = (D / "driver.py").read_text()
import os; PLAN = int(os.environ.get("PLAN", 180))   # d2_push.sh PLAN (dk): kısa oturumda sürücü bütçesi de kısalsın
B = 'float(os.environ.get("BUDGET", 3 * 3600))'; assert B in s; s = s.replace(B, f'float(os.environ.get("BUDGET", {PLAN * 60}))')
s = s.replace("__HPP_SRC__", repr((D / "src/gpjw_engine_ts.hpp").read_text())).replace("__CU_SRC__", repr((D / "src/gpu_d2_triwalk.cu").read_text()))
(D / "kernel").mkdir(exist_ok=True); (D / "kernel/run.py").write_text(s)
(D / "kernel/kernel-metadata.json").write_text('{"id": "mfurkanyumsak/santa2026-d2-gpu-private", "title": "santa2026 d2 gpu private", "code_file": "run.py", '
    '"language": "python", "kernel_type": "script", "is_private": true, "enable_gpu": true, "enable_tpu": false, "enable_internet": false, '
    '"dataset_sources": ["mfurkanyumsak/santa2026-best-programs"], "competition_sources": ["santa-2026"], "kernel_sources": []}\n')
print("wrote", D / "kernel/run.py", len(s))
