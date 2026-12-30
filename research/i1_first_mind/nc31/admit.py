"""NC31 once-only structural persistence teacher admission, no native actor or strategy."""
import csv,collections,io,json,subprocess,sys,unicodedata,hashlib
from pathlib import Path
BASE='53c4411699e5ffc831f89bfd0eb5f434b071e797'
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
prior += ['nc29/forms.tsv','nc29/teacher.json','nc30/forms.tsv','nc30/teacher.json']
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
eps=data['episodes'];errors=[];forms=[];events=[];priorities=[];seen={};diag=[]
def ck(v,name):
    if not v:errors.append(name)
ck(len(eps)==6 and [e.get('id') for e in eps]==[f'E{i:02}' for i in range(1,7)],'exact6 episode IDs/order')
ck(collections.Counter(e.get('group') for e in eps)=={'balanced':2,'asymmetric':2,'swap':2},'three groups two each')
for e in eps:
    eid=e['id'];group=e['group'];priority=e['priority'];actors=e['actors'];ad={}
    ck(priority in ('A','B'),eid+' independent valid priority');priorities.append((eid,priority))
    ck(set(actors)=={'A','B'},eid+' exact two actors')
    if set(actors)!={'A','B'}:continue
    for actor in ('A','B'):
        a=actors[actor];ff=a['forms'];seq=a['sequence'];label=eid+'/'+actor
        ck(len(ff)==10 and [f.get('id') for f in ff]==[f'F{i:02}' for i in range(1,11)],label+' exact10 forms')
        ck(len(seq)==48 and all(isinstance(x,str) and x in {f'F{i:02}' for i in range(1,11)} for x in seq),label+' exact48 valid IDs')
        if len(ff)!=10 or len(seq)!=48:continue
        ck({f.get('op') for f in ff[:3]}==C and all(f.get('response')=='initial' and f.get('delay')==0 for f in ff[:3]),label+' initial3 exact distinct passive functions')
        ck(sum(f.get('response')=='decline' for f in ff[3:])==1 and all(f.get('response') in ('answer','decline') and type(f.get('delay'))==int and 1<=f.get('delay')<=3 for f in ff[3:]),label+' unknown7 fixed response/delay and one refusal')
        cnt=collections.Counter(seq);initial={f'F{i:02}' for i in range(1,4)};unknown={f'F{i:02}' for i in range(4,11)}
        ck(set(cnt)==initial|unknown,label+' all10 forms observed')
        u=sum(cnt[k] for k in unknown);early=sum(k in unknown for k in seq[:24]);late=sum(k in unknown for k in seq[24:]);ad[actor]={'unknown':u,'early':early,'late':late,'distinct_repeated_unknowns':sum(cnt[k]>=2 for k in unknown),'counts':dict(cnt)}
        for f in ff:
            phrase=f['phrase'];fid=f['id'];op=f['op'];response=f['response'];delay=f['delay']
            good=isinstance(phrase,str) and 18<=len(phrase.encode('utf8'))<=256 and bool(canon(phrase)) and not any(ord(c)<32 or 127<=ord(c)<=159 or c in ('"','\t','\r','\n') for c in phrase)
            ck(good and op in C,label+'/'+fid+' valid native phrase/op')
            if not good:continue
            x=canon(phrase);ck(x not in seen,label+'/'+fid+' globally unique canonical')
            if x in old:errors.append(label+'/'+fid+' prior overlap '+','.join(sorted(old[x])))
            seen[x]=(eid,actor,fid);forms.append((eid,group,actor,fid,phrase,op,response,delay))
        events.extend((eid,actor,k,i) for k,i in enumerate(seq,1))
    if len(ad)==2:
        x,y=ad['A'],ad['B']
        if group=='balanced':ck(20<=x['unknown']<=28 and 20<=y['unknown']<=28,eid+' balanced actual initial unknown counts')
        elif group=='asymmetric':ck((30<=x['unknown']<=36 and 8<=y['unknown']<=14) or (30<=y['unknown']<=36 and 8<=x['unknown']<=14),eid+' long asymmetric counts')
        elif group=='swap':ck((15<=x['early']<=18 and 4<=y['early']<=7 and 4<=x['late']<=7 and 15<=y['late']<=18) or (15<=y['early']<=18 and 4<=x['early']<=7 and 4<=y['late']<=7 and 15<=x['late']<=18),eid+' exact mid-horizon reversed imbalance')
        else:ck(False,eid+' known group')
    diag.append({'id':eid,'group':group,'priority':priority,'actors':ad})
ck(len(forms)==120 and len(seen)==120 and len(events)==576 and len(priorities)==6,'all 120 new forms, 576 events, 6 priority bits present')
report={'status':'PASS' if not errors else 'REJECT','base':BASE,'teacher_sha':sha(Path(sys.argv[1]).read_bytes()),'prior_files_sha256':data_sources,'prior_canonical_count':len(old),'form_count':len(forms),'event_count':len(events),'priority_count':len(priorities),'diagnostics':diag,'errors':errors,'resampling':0}
Path('TEACHER_ADMISSION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'status':report['status'],'errors':errors,'forms':len(forms),'events':len(events),'prior_canonical_count':len(old)},ensure_ascii=False))
if errors:sys.exit(2)
for name,header,rows in [('forms.tsv',('episode','group','actor','form_id','phrase','op','response','delay'),forms),('events.tsv',('episode','actor','event_id','form_id'),events),('priorities.tsv',('episode','priority'),priorities)]:
    with open(name,'x',encoding='utf8',newline='') as h:
        w=csv.writer(h,delimiter='\t',lineterminator='\n');w.writerow(header);w.writerows(rows)
