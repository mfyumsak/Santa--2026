# TPU makinesinin CPU/RAM kapasitesini ölç (triwalk için kaç iş parçacığı kullanılabilir?)
import os, json, time, subprocess
info = {"cpu_count": os.cpu_count(), "affinity": len(os.sched_getaffinity(0))}
try: info["mem"] = open("/proc/meminfo").read().splitlines()[:2]
except Exception as e: info["mem"] = str(e)
try: info["cgroup_cpu"] = open("/sys/fs/cgroup/cpu.max").read().strip()
except Exception as e: info["cgroup_cpu"] = str(e)
# kısa paralel CPU testi: 1 sn'lik iş, tüm çekirdeklerde
t = time.time()
ps = [subprocess.Popen(["python3", "-c", "s=0\nfor i in range(20_000_000): s+=i"]) for _ in range(info["affinity"])]
for p in ps: p.wait()
info["parallel_wall_s"] = round(time.time() - t, 1)
t = time.time(); subprocess.run(["python3", "-c", "s=0\nfor i in range(20_000_000): s+=i"]); info["single_wall_s"] = round(time.time() - t, 1)
print(json.dumps(info)); json.dump(info, open("probe.json", "w"))
