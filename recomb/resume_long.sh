#!/bin/bash
# CP-SAT 120 sn turunu parça parça sürdürür (konteyner boşta kalınca arka plan süreçleri ölüyor; harness'in izlediği
# arka plan görevi olarak en fazla ~1,9 saatlik parçalar). Biten bulmacalar loglardan atlanır.
# Kullanım: S=scratchpad bash resume_long.sh [saniye]
S=${S:?}; R=/mnt/project-files/santa2026; TL=${TL:-120}; LIM=${1:-6600}
cd /home/user/santa--2026
python3 - "$S" <<'PY'
import sys, glob
S = sys.argv[1]
done = set()
for f in [S + "/ex_long2.log"] + glob.glob(S + "/ex_long_c*.log"):
    for l in open(f):
        t = l.split()
        if t and t[0] in ("NOOPT", "NOSOL", "OPT", "UNKNOWN", "INFEAS", "BADFIT"): done.add(t[1])
        elif t and t[0].startswith("scored_"): done.add(t[0])
rest = [k for k in open(S + "/ex_rest.txt").read().split() if k not in done]
open(S + "/ex_rest_now.txt", "w").write("\n".join(rest) + "\n")
print("kalan", len(rest))
PY
[ -s $S/ex_rest_now.txt ] || { echo "LONG DONE"; exit 0; }
n=$(ls $S/ex_long_c*.log 2>/dev/null | wc -l)
ONLY="$(tr '\n' ' ' < $S/ex_rest_now.txt)" DUMP=$S/dump_long.jsonl FOUND_OUT=$S/ex_long_found.csv timeout $LIM nice -n 5 python3 recomb/extract.py \
  $R/data/puzzles.csv $R/submission_best.csv $S/arch3c.jsonl $S/ex_long_c$n.csv $TL 4 > $S/ex_long_c$n.log 2>&1
echo "chunk $n exit $?"; wc -l < $S/ex_long_c$n.log
