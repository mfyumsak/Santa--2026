gpjw_engine_ts.hpp and gpu_d2_triwalk.cu are copied from Nagi's public Kaggle notebook
"Santa 2026 | GPU D2 Lateral Rebuild | LB 125,190"
(https://www.kaggle.com/code/nagendraadisesha/santa-2026-gpu-d2-lateral-rebuild-lb-125-190), published under Apache-2.0.
The engine builds on goodpjw2008's triwalk (value-set triple-closure annealing, Apache-2.0).

Changes by mfyumsak (2026-12-15): gpu_d2_triwalk.cu gets a `--burst <sec>` option for the CPU walk burst between GPU oracle calls
(the original fixed value 0.28 s stays the default). gpjw_engine_ts.hpp is unchanged.
