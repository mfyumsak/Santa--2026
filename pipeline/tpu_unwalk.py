"""TPU oturumuna verilip hiç yürünmemiş L/B başlangıçlarını yeniden seçilebilir yap (furkan, 2026-12-07).

tpu_push.sh bir oturuma verilen lin0.csv (L) ve lin1.csv (B) programlarını itme anında lin0_walked.txt / lin1_walked.txt'ye yazar.
Oturumlar ~1,5 saatte dışarıdan kesildiği için (3 tur) aday başına sırayla dönen L/B listelerinin bir kısmı hiç çalışmıyordu
(oturum 2: tek tur). Bu betik her itmenin girdi kopyasını ($ROOT/tpu_inputs/<itme>/lin{0,1}.csv) o oturumun events.jsonl'i ile
karşılaştırır: kernelde bulmaca başına sıra numarası i (load_starts sırası) olayda hiç görünmediyse o aday yürünmemiştir.
Yürünmemişlerin karması walked dosyasından silinir, programı $ROOT/tpu_unrun.csv'ye eklenir (reseed.sh bunu lin_plus1.py'ye
kaynak olarak verir; ex 0/1 koşulunu ve "yürünmüş" kontrolünü lin_plus1 güncel en iyiye göre yeniden yapar).
Oturum eşlemesi: itme zamanından sonraki ilk tpu_sessions/<aagg_SSDD> arşivi; o arşiv bir sonraki itmeden (tpu_log.txt) sonraysa
oturumdan sonuç gelmemiştir ve itmenin tüm başlangıçları yürünmemiş sayılır. İşlenen itme 'done' dosyasıyla işaretlenir.
Kullanım: python3 -I tpu_unwalk.py   (update.sh TPU arşivinden sonra çağırır)"""
import csv, json, hashlib, os, glob, sys
from collections import defaultdict
from datetime import datetime
csv.field_size_limit(1 << 30)
ROOT = "/mnt/project-files/santa2026"
def h(p): return hashlib.md5(json.dumps(p, separators=(",", ":")).encode()).hexdigest()[:16]

def sessions():   # aynı oturumun ikinci kez arşivlenmiş kopyası (events.jsonl aynı) sonraki itmeye eşlenmesin
    out, seen = [], set()
    for t, d in sorted((datetime.strptime("2026" + os.path.basename(d), "%Y%m%d_%H%M"), d) for d in glob.glob(f"{ROOT}/tpu_sessions/[0-9]*_[0-9]*")):
        e = f"{d}/events.jsonl"; m = hashlib.md5(open(e, "rb").read()).hexdigest() if os.path.exists(e) else d
        if m not in seen: seen.add(m); out.append((t, d))
    return out
SES = sessions()

PUSHES = []   # tpu_log.txt: "YYYY-MM-DD HH:MM push"
for line in open(f"{ROOT}/tpu_log.txt") if os.path.exists(f"{ROOT}/tpu_log.txt") else []:
    t = line.split()
    if len(t) >= 3 and t[2] == "push": PUSHES.append(datetime.strptime(t[0] + " " + t[1], "%Y-%m-%d %H:%M"))
UN = f"{ROOT}/tpu_unrun.csv"
have = set()
if os.path.exists(UN):
    for r in csv.DictReader(open(UN)): have.add(h(json.loads(r["program"])))
tot = {"B": 0, "L": 0}
for inp in sorted(glob.glob(f"{ROOT}/tpu_inputs/*/")):
    if os.path.exists(inp + "done"): continue
    pushed = datetime.strptime(os.path.basename(inp.rstrip("/")), "%Y-%m-%d_%H%M")
    nxt = next((t for t in PUSHES if t > pushed), None)
    ses = next(((t, d) for t, d in SES if t > pushed), None)
    ran = defaultdict(set)
    if nxt and (not ses or ses[0] > nxt): ses = (None, "yok")   # sonraki itmeden önce arşiv yok: bu oturumdan sonuç gelmedi, hepsi yürünmemiş
    elif not ses or not os.path.exists(f"{ses[1]}/events.jsonl"): print("TPU UNWALK: bekliyor", os.path.basename(inp.rstrip("/"))); continue
    else:
        for line in open(f"{ses[1]}/events.jsonl"):
            e = json.loads(line); ran[(e["id"], e["g"])].add(e["i"])
    ses = ses[1]
    for f, g in (("lin1", "B"), ("lin0", "L")):
        if not os.path.exists(f"{inp}{f}.csv"): continue
        idx = defaultdict(int); unrun = []
        for r in csv.DictReader(open(f"{inp}{f}.csv")):
            k = r["id"].split("@")[0]; i = idx[k]; idx[k] += 1
            if i not in ran.get((k, g), set()) and r["program"]: unrun.append((k, json.loads(r["program"])))   # boş program = yeniden kurulmuş satır, yalnız sıra için
        hs = {h(p) for _, p in unrun}
        wf = f"{ROOT}/{f}_walked.txt"
        if os.path.exists(wf):
            keep = [x for x in open(wf).read().split() if x not in hs]
            tmp = wf + ".tmp"; open(tmp, "w").write("".join(x + "\n" for x in keep)); os.replace(tmp, wf)
        new = not os.path.exists(UN)
        with open(UN, "a", newline="") as fo:
            w = csv.writer(fo)
            if new: w.writerow(["id", "program"]); new = False
            for k, p in unrun:
                hp = h(p)
                if hp in have: continue
                have.add(hp); w.writerow([f"{k}@u{hp[:6]}", json.dumps(p, separators=(",", ":"))])
        tot[g] += len(unrun)
        print(f"TPU UNWALK {os.path.basename(inp.rstrip('/'))} -> {os.path.basename(ses)} {g}: {len(unrun)} yürünmemiş aday yeniden seçilebilir")
    open(inp + "done", "w").write(os.path.basename(ses) + "\n")
print("TPU UNWALK toplam", tot)
