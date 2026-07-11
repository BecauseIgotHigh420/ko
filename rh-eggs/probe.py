import subprocess, time, json, os

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
targets = [l.strip() for l in open("targets.txt") if l.strip()]
os.makedirs("bodies", exist_ok=True)
results = []

for host in targets:
    url = f"https://{host}/"
    # -sS silent, -L follow redirects, -m 6 timeout, capture status + size + effective url
    body_file = f"bodies/{host}.body"
    cmd = ["curl","-sS","-L","-m","6","-A",UA,
           "-o",body_file,
           "-w","%{http_code}\t%{size_download}\t%{url_effective}\t%{content_type}",
           url]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
        if p.returncode != 0 and not p.stdout:
            results.append({"host":host,"url":url,"status":"ERR","size":0,
                            "final":"","ctype":"","err":p.stderr.strip()[:120],"snippet":""})
            time.sleep(0.2); continue
        code,size,final,ctype = (p.stdout.split("\t")+["","","",""])[:4]
        try:
            raw = open(body_file,"rb").read()
        except: raw = b""
        # first line / first 300 chars, stripped of tags-ish
        txt = raw.decode("utf-8","replace")
        firstline = ""
        for ln in txt.splitlines():
            if ln.strip():
                firstline = ln.strip()[:300]; break
        results.append({"host":host,"url":url,"status":code,"size":int(size or 0),
                        "final":final,"ctype":ctype,"err":"","snippet":firstline})
    except Exception as e:
        results.append({"host":host,"url":url,"status":"TIMEOUT","size":0,
                        "final":"","ctype":"","err":str(e)[:120],"snippet":""})
    time.sleep(0.2)

json.dump(results, open("results.json","w"), indent=2)
print(f"probed {len(results)} targets")
# quick summary of statuses
from collections import Counter
print(Counter(r["status"] for r in results))
