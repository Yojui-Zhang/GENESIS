"""Trusted typed V01 batch operator. Never pass its metadata or inspect output to the individual."""
import argparse,json,subprocess
from pathlib import Path
from .study_mounted_linear_body import MAT,GEO,ROOT
VMAT=ROOT/'docs/I2_V01_MATERIALS.json'
def invoke(binary,assets,db,request):
    if Path(db).is_symlink():raise ValueError('direct owned world path required')
    b=Path(binary).resolve()
    return subprocess.run([str(b/'world'),str(Path(db).resolve()),str(Path(assets).resolve()),str(MAT),str(GEO),str(VMAT),str(b/'actor')],
                          input=json.dumps(request,separators=(',',':'),sort_keys=True).encode(),capture_output=True,timeout=20)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bin',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--db',type=Path,required=True);p.add_argument('--batch',type=Path,required=True)
    a=p.parse_args();q=json.loads(a.batch.read_bytes());r=invoke(a.bin,a.assets,a.db,q)
    if r.returncode:raise SystemExit(r.stderr.decode())
    print(json.dumps(json.loads(r.stdout),indent=2,sort_keys=True))
if __name__=='__main__':main()
