#!/bin/bash
# CP-SAT 120 sn turunu parça parça sürdürür (konteyner boşta kalınca arka plan süreçleri ölüyor; harness'in izlediği
# arka plan görevi olarak en fazla ~1,9 saatlik parçalar). Biten bulmacalar loglardan atlanır.
# Kullanım: S=scratchpad bash resume_long.sh [saniye]
#   Uygunluk turu (furkan 12-04, seçilen <= I-1): S=.. FEAS=1 TL=60 PFX=ex_feas LIST=feas_list.txt bash resume_long.sh
S=${S:?}; R=/mnt/project-files/santa2026; TL=${TL:-120}; LIM=${1:-6600}; PFX=${PFX:-ex_long}; LIST=${LIST:-ex_rest.txt}
cd /home/user/santa--2026
python3 - "$S" "$PFX" "$LIST" <<'PY'
import sys, glob, os
S, PFX, LIST = sys.argv[1:4]
done = set()
for f in [x for x in [S + "/ex_long2.log"] if PFX == "ex_long" and os.path.exists(x)] + glob.glob(S + f"/{PFX}_c*.log"):
    for l in open(f):
        t = l.split()
        if t and t[0] in ("NOOPT", "NOSOL", "OPT", "UNKNOWN", "INFEAS", "BADFIT", "FEASIBLE"): done.add(t[1])
        elif t and t[0].startswith("scored_"): done.add(t[0])
rest = [k for k in open(S + "/" + LIST).read().split() if k not in done]
open(S + "/ex_rest_now.txt", "w").write("\n".join(rest) + "\n")
print("kalan", len(rest))
PY
[ -s $S/ex_rest_now.txt ] || { echo "LONG DONE"; exit 0; }
n=$(ls $S/${PFX}_c*.log 2>/dev/null | wc -l)
ONLY="$(tr '\n' ' ' < $S/ex_rest_now.txt)" DUMP=$S/dump_$PFX.jsonl FOUND_OUT=$S/${PFX}_found.csv timeout $LIM nice -n 5 python3 recomb/extract.py \
  $R/data/puzzles.csv $R/submission_best.csv $S/arch3c.jsonl $S/${PFX}_c$n.csv $TL 4 > $S/${PFX}_c$n.log 2>&1
echo "chunk $n exit $?"; wc -l < $S/${PFX}_c$n.log
