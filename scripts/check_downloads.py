"""Do all the downloads of the setup exist, for Apple silicon and Intel and for macOS 13? Reads listings and sizes only, and downloads nothing.

  python3 scripts/check_downloads.py
"""
import concurrent.futures as F
import json
import os
import re
import sys
import urllib.request

R = os.path.dirname(os.path.abspath(__file__)) + "/"
sh=open(R+"setup_python.sh").read(); rel=re.search(r"RELEASE=(\d+)",sh).group(1); ver=re.search(r"VERSION=([\d.]+)",sh).group(1)
def head(u):
    r=urllib.request.urlopen(urllib.request.Request(u,method="HEAD",headers={"User-Agent":"setup-check"}),timeout=30); return int(r.headers.get("Content-Length") or 0)
for a in ("aarch64","x86_64"):
    n=head("https://github.com/astral-sh/python-build-standalone/releases/download/%s/cpython-%s%%2B%s-%s-apple-darwin-install_only.tar.gz"%(rel,ver,rel,a)); print("Python",a,"%.0f MB"%(n/1e6))
for name,rev in re.findall(r'\("(base|small)", "([0-9a-f]{40})"\)',sh):
    print("speech",name,"%.0f MB"%(head("https://huggingface.co/Systran/faster-whisper-%s/resolve/%s/model.bin"%(name,rev))/1e6))
print("humming","%.0f MB"%(head(re.search(r'https://github.com/openvpi/GAME/[^"]+',sh).group(0))/1e6))
def wheels(line):
    line, _, mark = line.partition(";")
    only = re.search(r'machine == "(\w+)"', mark)
    p,v=line.strip().split("=="); files=json.load(urllib.request.urlopen("https://pypi.org/pypi/%s/%s/json"%(p,v),timeout=30))["urls"]; out={}
    for arch in ([only.group(1)] if only else ["arm64", "x86_64"]):
        best=None
        for f in files:
            m=re.match(r".*-([^-]+)-([^-]+)-([^-]+)\.whl$",f["filename"])
            if not m: continue
            py,abi,plat=m.groups()
            if not (("cp311" in py) or ("py3" in py) or ("abi3" in abi and any(int(x)<=311 for x in re.findall(r"cp(\d+)",py)))): continue
            if "t" in abi.replace("abi3","").replace("none",""): continue
            ok=plat=="any"
            for t in plat.split("."):
                k=re.match(r"macosx_(\d+)_(\d+)_(\w+)",t)
                if k and int(k.group(1))<=13 and k.group(3) in (arch,"universal2"): ok=True
            if ok and (best is None or f["size"]<best): best=f["size"]
        out[arch]=best
    return line.strip(),out
tot={"arm64":0,"x86_64":0}; bad=[]
with F.ThreadPoolExecutor(6) as ex:
    for l,o in ex.map(wheels,[x for x in open(R+"requirements.txt") if "==" in x]):
        for a in o:
            if o[a] is None: bad.append((l,a))
            else: tot[a]+=o[a]
print("packages, MB:",{k:round(v/1e6) for k,v in tot.items()},"| no file for macOS 13:",bad)
sys.exit(bool(bad))
