"""External source projection only. Does not import an owner, world, or solver."""
import json
import hashlib
from pathlib import Path
import sys

SHA='a73ccc0bd99105b573cf43a121fbf3a1fcb48abb53d1b17114310fd3fe2bac30'

def project(raw):
    assert len(raw)==54298 and hashlib.sha256(raw).hexdigest()==SHA
    rows=[(i,json.loads(line)) for i,line in enumerate(raw.splitlines(),1) if line.startswith(b'{')]
    assert len(rows)==206
    def one(root,kind,tick,route=None):
        found=[(i,r) for i,r in rows if r.get('root')==root and r.get('kind')==kind and r.get('tick')==tick and (route is None or r.get('route')==route)]
        assert len(found)==1
        return found[0]
    roots=[]
    for label in ('positive','negative','stale'):
        root=['W02-O',label,'E14']; mount={}
        for owner in ('A','B'):
            _,m=one(root,'mount',0,owner); mount[owner]=m['packet']; assert m['packet'][0:2]==[owner,0]
        current=dict(mount); steps=[]
        for t in range(1,5):
            ci,c=one(root,'commit',t); state={}; ack=[]
            for owner in ('A','B'):
                cai,ca=one(root,'callback',t,owner); ai,a=one(root,'accepted',t,owner); bi,b=one(root,'bind',t,owner); ri,rr=one(root,'receive',t,owner)
                p=a['proposal']; old=p[-1]; fresh=next(o for o in c['fresh'] if o[0]==owner)
                assert cai<ai<bi<ci<ri and b['exact_packet'] and rr['exact_packet']
                assert old==current[owner] and p[:2]==[owner,t-1] and fresh[0:2]==[owner,t]
                assert ca['returned_command']==p[2]==fresh[8] and p[2] in a['menu'] and p[3]==fresh[10]
                state[owner]={'source':old,'menu':a['menu'],'accepted':p,'fresh':fresh,'lines':[cai,ai,bi,ci,ri]}
                current[owner]=fresh; ack.append(ri)
            report=None; report_lines=[]
            if t==1:
                pi,pr=one(root,'report_commit',t); di,ds=one(root,'report_delivery_start',t,'A'); ei,ed=one(root,'report_delivery',t,'A')
                report=pr['packet']; report_lines=[pi,di,ei]
                assert pi<ci<min(ack)<=max(ack)<di<ei and ds['ordinary_acks'] and ed['exact_packet']
                assert report==['B','A','R',state['B']['source'][6][1],0,1] and pr['source_exact'] and pr['sender_bound']
                assert state['B']['accepted'][2]=='REPORT' and state['B']['accepted'][4]==report[3]
            steps.append({'tick':t,'owners':state,'report':report,'report_lines':report_lines})
        roots.append({'label':label,'mount':mount,'steps':steps})
    return {'original_sha':SHA,'roots':roots}

if __name__=='__main__':
    assert len(sys.argv)==3
    src,dst=map(Path,sys.argv[1:]); out=project(src.read_bytes())
    with dst.open('xb') as f:
        f.write((json.dumps(out,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode('ascii'))
