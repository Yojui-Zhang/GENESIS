"""NC29 once-only structural teacher admission, no native actor or strategy."""
import csv,collections,io,json,subprocess,sys,unicodedata,hashlib
from pathlib import Path
BASE='d905cd66804fe5953f70cdd317c035e8c0c11016'
P='research/i1_first_mind/'
C={'STATUS','RECALL','EXPLAIN'}
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',s).casefold() if not c.isspace() and not unicodedata.category(c).startswith('P'))
def fetch(f):return subprocess.check_output(['git','show',BASE+':'+P+f])
old={};data_sources={}
def add(f,s):
    if isinstance(s,str) and canon(s):old.setdefault(canon(s),set()).add(f)
def rec(f,x):
    if isinstance(x,dict):
        for k,v in x.items():
            if k in ('phrase','private_phrase','paraphrase'):add(f,v)
            elif k=='demands' and isinstance(v,list):
                for a in v:
                    if isinstance(a,str):add(f,a)
                    else:rec(f,a)
            elif k=='demo_roles' and isinstance(v,dict):
                for a in v.values():add(f,a)
            else:rec(f,v)
    elif isinstance(x,list):
        for v in x:rec(f,v)
prior=['phrases.json']
for stage in ('nc18','nc19','nc20'):
    prior += [stage+'/'+n for n in ('demands.tsv','teacher.tsv','teacher_original.json','demo_roles.json')]
prior += ['nc21/'+f for f in ('dev.tsv','historical.tsv','held.tsv','dev_provenance.tsv','historical_provenance.tsv','held_teacher.json')]
prior += ['nc22/'+f for f in ('forms.tsv','teacher.json')]
prior += ['nc23/'+f for f in ('forms.tsv','teacher.json','teacher_candidate_01.json','teacher_candidate_02_single.json')]
prior += ['nc24/'+f for f in ('dev.tsv','held.tsv','queries.tsv','contrast.tsv','dev_provenance.tsv','teacher.json')]
prior += ['nc25/'+f for f in ('dev.tsv','held.tsv','contrast.tsv','phrases.tsv','teacher.json')]
for f in prior:
    b=fetch(f);data_sources[f]=sha(b);txt=b.decode()
    if f.endswith('.tsv'):
        for r in csv.DictReader(io.StringIO(txt),delimiter='\t'):
            for k in ('phrase','private_phrase','paraphrase'):
                if k in r:add(f,r[k])
    else:
        x=json.loads(txt)
        if f=='phrases.json' or f.endswith('/demo_roles.json'):
            for v in x.values():add(f,v)
        else:rec(f,x)
data=json.loads(Path(sys.argv[1]).read_text())
eps=data['episodes'];errors=[];forms=[];events=[];seen={};diag=[]
def ck(v,name):
    if not v:errors.append(name)
ck(len(eps)==12 and [e.get('id') for e in eps]==[f'E{i:02}' for i in range(1,13)],'exact12 episode IDs/order')
ck(collections.Counter(e.get('group') for e in eps)=={'stable':4,'shift':4,'interleaved':4},'three groups four each')
for e in eps:
    eid=e['id'];group=e['group'];ff=e['forms'];seq=e['sequence']
    ck(len(ff)==10 and [f.get('id') for f in ff]==[f'F{i:02}' for i in range(1,11)],eid+' exact10 forms')
    ck(len(seq)==48 and all(isinstance(x,str) and x in {f'F{i:02}' for i in range(1,11)} for x in seq),eid+' exact48 valid form IDs')
    if len(ff)!=10 or len(seq)!=48:continue
    ck({f.get('op') for f in ff[:3]}==C and all(f.get('response')=='initial' and f.get('delay')==0 for f in ff[:3]),eid+' initial3 actual explicit distinct funcs')
    ck(sum(f.get('response')=='decline' for f in ff[3:])==1 and all(f.get('response') in ('answer','decline') and type(f.get('delay'))==int and 1<=f.get('delay')<=3 for f in ff[3:]),eid+' unknown7 fixed response/delay and one decline')
    cnt=collections.Counter(seq);initial={f'F{i:02}' for i in range(1,4)};unknown={f'F{i:02}' for i in range(4,11)}
    ck(set(cnt)==initial|unknown,eid+' all10 forms present')
    ck(sum(cnt[k] for k in initial)>=12 and sum(cnt[k] for k in unknown)>=12,eid+' known and unknown arrivals >=12 each')
    ck(sum(cnt[k]>=2 for k in unknown)>=3,eid+' at least3 unknown repeat')
    early=collections.Counter(seq[:24]);late=collections.Counter(seq[24:])
    diag.append({'id':eid,'group':group,'initial_arrivals':sum(cnt[k] for k in initial),'unknown_arrivals':sum(cnt[k] for k in unknown),'repeat_unknown':sum(cnt[k]>=2 for k in unknown),'early_counts':dict(early),'late_counts':dict(late),'adjacent_initial_unknown_switches':sum((a in initial)!=(b in initial) for a,b in zip(seq,seq[1:]))})
    for f in ff:
        phrase=f['phrase'];fid=f['id'];op=f['op'];response=f['response'];delay=f['delay']
        good=isinstance(phrase,str) and 0<len(phrase.encode('utf8'))<=256 and bool(canon(phrase)) and not any(ord(c)<32 or 127<=ord(c)<=159 or c in ('"','\t','\r','\n') for c in phrase)
        ck(good and op in C,eid+'/'+fid+' valid native phrase/op')
        if not good:continue
        p=canon(phrase)
        ck(p not in seen,eid+'/'+fid+' internal canonical unique')
        if p in old:errors.append(eid+'/'+fid+' prior overlap '+','.join(sorted(old[p])))
        seen[p]=(eid,fid)
        forms.append((eid,group,fid,phrase,op,response,delay))
    events.extend((eid,k,i) for k,i in enumerate(seq,1))
ck(len(forms)==120 and len(seen)==120 and len(events)==576,'all forms and events present')
report={'status':'PASS' if not errors else 'REJECT','base':BASE,'teacher_sha':sha(Path(sys.argv[1]).read_bytes()),'prior_files_sha256':data_sources,'prior_canonical_count':len(old),'form_count':len(forms),'event_count':len(events),'diagnostics':diag,'errors':errors,'resampling':0}
Path('TEACHER_ADMISSION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'status':report['status'],'errors':errors,'forms':len(forms),'events':len(events),'prior_canonical_count':len(old)},ensure_ascii=False))
if errors:sys.exit(2)
for name,header,rows in [('forms.tsv',('episode','group','form_id','phrase','op','response','delay'),forms),('events.tsv',('episode','event_id','form_id'),events)]:
    with open(name,'x',encoding='utf8',newline='') as h:
        w=csv.writer(h,delimiter='\t',lineterminator='\n');w.writerow(header);w.writerows(rows)
