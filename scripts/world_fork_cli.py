"""Trusted operator of the research-only O09 world. This is never the actor's interface."""
import argparse,json,subprocess
from pathlib import Path
from .study_mounted_linear_body import MAT,GEO

def invoke(binary,asset_root,db,request):
    if Path(db).is_symlink():raise ValueError("branch authority requires a direct research database path")
    return subprocess.run([str((Path(binary)/'world').resolve()),str(Path(db).resolve()),str(Path(asset_root).resolve()),str(MAT),str(GEO),str((Path(binary)/'actor').resolve())],
        input=json.dumps(request,separators=(',',':')).encode(),capture_output=True,timeout=12)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bin',required=True,type=Path);p.add_argument('--assets',required=True,type=Path);p.add_argument('--db',required=True,type=Path)
    p.add_argument('command',choices=('init','checkpoint','fork','act','coast','ticket','observe','inspect'))
    p.add_argument('--branch',type=int,choices=(1,3,4),default=1);p.add_argument('--principal',choices=('research-root','private-A','private-B'))
    p.add_argument('--ticket-file',type=Path);p.add_argument('--key',default='');p.add_argument('--value',type=int,default=0)
    a=p.parse_args();who=a.principal or {1:'research-root',3:'private-A',4:'private-B'}[a.branch]
    q=dict(command=a.command,branch=a.branch,principal=who,key=a.key,value=a.value)
    if a.ticket_file:
        supplied=json.loads(a.ticket_file.read_text());q['ticket']=supplied.get('ticket',supplied)
    elif a.command not in ('init','ticket','inspect'):p.error('this operation requires a previously issued --ticket-file')
    r=invoke(a.bin,a.assets,a.db,q)
    if r.returncode:raise SystemExit(r.stderr.decode())
    result=json.loads(r.stdout);print(json.dumps(result,indent=2,sort_keys=True))
    if not result['success']:raise SystemExit(1)
if __name__=='__main__':main()
