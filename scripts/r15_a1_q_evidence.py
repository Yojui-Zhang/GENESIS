"""Strict original-file, SQL, relay, trace and local physical checks. Offline, no writer/solver."""
import hashlib,json,math,re,sqlite3,struct
from pathlib import Path
from r15_a1_q_math import need,dec,enc,possible
HEX=re.compile(r'[0-9a-f]{64}\Z'); SLUG=re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,79}\Z');EPS=1e-12
FIXTURE='c51d9d63258c700791d66e08d676764f79e596714a8a0e2fdc39f8c2998aecb0';PRIVATE='087c2918968d77163c95ca0da56bf0decc60c567c5b85b50b17f3f426328915c';ABI='4cab4609702c384910a8d8c62ac724835feeb1b5';C1='3c4db146aa4d420160cf9c2694eb904289237535';REG='1e387adad3b5da727693089db6d700bbfbe927ea'
KEYS=('world_sha256','event_sha256','private_sha256');COLUMNS=('revision','parent_revision','tick','request_id','state_json','effect_json','acq_previous_json','policy_in','policy_out','policy_exit','policy_authority',*KEYS)
NNUM={'q_m':'position_m','world_x_m':'position_m','v_m_s':'velocity_m_s','kinetic_J':'kinetic_J','net_actuator_impulse_N_s':'signed_impulse_N_s','effort_N_s':'abs_effort_N_s','lambda_N':'constraint_N','external_force_N':'external_N','constraint_force_N':'constraint_N','actuator_work_J':'actuator_work_J','background_work_J':'background_work_J','constraint_work_J':'constraint_work_J','delta_kinetic_J':'delta_K_J'}
def sha(d):return hashlib.sha256(d).hexdigest()
def dumps(d):return json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def rjson(b):
    def pairs(xs):
        ans={}
        for k,v in xs:need(k not in ans,'duplicate_json_key');ans[k]=v
        return ans
    def nf(_):raise ValueError('nonfinite_json')
    def number(x):
        y=float(x);need(math.isfinite(y),'nonfinite_json');return y
    return json.loads(b,object_pairs_hook=pairs,parse_constant=nf,parse_float=number)
def reg(p,lim):
    need(not p.is_symlink() and p.is_file() and p.stat().st_size<=lim,'missing_large_or_link:'+p.name)
    b=p.read_bytes();need(len(b)<=lim,'read_limit');return b
def digest(p):
    need(not p.is_symlink() and p.is_file(),'not_regular:'+p.name);h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(131072),b''):h.update(b)
    return h.hexdigest()
def pinned(p,h):
    b=reg(p,1<<20);need(sha(b)==h,'prereg_pin:'+p.name);return rjson(b)
def load_inputs(p,l):
    c=pinned(p,FIXTURE);j=pinned(l,PRIVATE);cases=c['cases'];rows=j['case_rows'];names=[x['id'] for x in cases]
    need(c['schema']=='R15_A1_CASES_V1' and j['public_fixture_sha256']==FIXTURE and j['schema']=='R15_A1_Q_PRERUN_STATUS_TREE_V1','prereg_schema')
    need(len(names)==len(set(names))==168 and names==sorted(names) and names==[x['id'] for x in rows] and all(SLUG.fullmatch(n) for n in names),'prereg_order')
    return cases,{x['id']:x for x in rows}
def seal(dir,names,outer):
    db=dir/'db';need(dir.is_dir() and db.is_dir() and not dir.is_symlink() and not db.is_symlink(),'original_dirs');names=sorted(names);paths=['db/'+x+'.sqlite' for x in names]+['run.json','trace.jsonl'];paths.sort()
    need({x.name for x in db.iterdir()}=={n+'.sqlite' for n in names},'DB_count_or_sidecars');hs={k:digest(dir/k) for k in paths};key=sha(''.join(hs[k]+'  '+k+'\n' for k in paths).encode('ascii'));need(key==outer and len(hs)==170,'original_170_pin');return key,hs
def jlines(data):
    need(data.endswith(b'\n') and data and b'\r' not in data,'JSONL_termination');rows=[rjson(b) for b in data.splitlines()];need(all(type(x) is dict for x in rows),'JSONL_mapping');return rows
def eq(a,b):
    if type(a) is dict and type(b) is dict:return a.keys()==b.keys() and all(eq(a[k],b[k]) for k in a)
    if type(a) is list and type(b) is list:return len(a)==len(b) and all(eq(x,y) for x,y in zip(a,b))
    if type(a) in (float,int) and type(b) in (float,int):return a==b
    return type(a) is type(b) and a==b
def fmt_int(x):return type(x) is int
def assert_wire(h,n):
    need(type(h) is str and re.fullmatch('[0-9a-f]{'+str(2*n)+'}',h) is not None,'raw_wire_shape');return bytes.fromhex(h)
def true_relay(raw,series):
    need(len(raw)==40320 and len(series)==504,'relay_denominator');ans=[];pids=set()
    fields=set(('ordinal','case_ordinal','stage','tick','pid','input_bytes','output_bytes','exit_code','input_sha256','output_sha256'))
    for i,d in enumerate(series):
        need(set(d)==fields,'relay_schema');a=i*80; inp,out=raw[a:a+64],raw[a+64:a+80];req,resp=dec(inp,16),dec(out,4)
        need(all(fmt_int(d[k]) for k in fields if not k.endswith('sha256')),'relay_integer');st=i%3+1;tick=(1,3,4)[st-1]
        need((d['ordinal'],d['case_ordinal'],d['stage'],d['tick'],d['input_bytes'],d['output_bytes'],d['exit_code'])==(i,i//3,st,tick,64,16,0),'relay_ordinal_length_exit');need(d['pid']>0,'relay_pid');pids.add(d['pid'])
        need(d['input_sha256']==sha(inp) and d['output_sha256']==sha(out),'relay_frame_digest');need(req[0]==1 and req[1]==st and req[2]==tick and resp[0]==st and req[-1]==resp[-1]==0,'relay_wire_schedule');ans.append((inp,out))
    return ans,{'calls':len(series),'unique_reported_pids':len(pids),'raw_pipe_bytes':len(raw),'all_reported_waits_returned_zero':True}
def checked_run(d,trace_sha):
    base={'schema':'R15_A1_RUN_V1','status':'COMPLETE','n_cases':168,'n_snapshots':1008,'n_transitions':840,'policy_calls':504,'trace_sha256':trace_sha,'cases_sha256':FIXTURE}
    need(type(d) is dict and set(d)==set(base) and all(k in d and type(d[k]) is type(v) and d[k]==v for k,v in base.items()),'run_counts_or_pins')

def framed(*parts):
    h=hashlib.sha256()
    for b in parts:h.update(struct.pack('>I',len(b)));h.update(b)
    return h.hexdigest()
def I(n):return struct.pack('>i',n)
def record_hashes(c,caseblob,d,prior_e,priv):
    p=c['plant'];x=p['actuator_slot'];partner=next(i for i in p['link_slots'] if i!=x);bind=b''.join(I(n) for n in [x,p['goal_peer_slot'],partner,p['axis_sign'],*p['rail_origins_um']]);pi,po=d['policy_in'],d['policy_out'];pe=d['policy_exit']
    if pi is not None:priv=framed(b'R15.A1.private.frame.1',priv,pi,po).encode('ascii')
    W=framed(b'R15.A1.world.1',I(d['tick']),bind,d['state_json'])
    E=framed(b'R15.A1.event.1',prior_e,I(d['revision']),I(d['parent_revision']),d['request_id'].encode('ascii'),caseblob if d['tick']==0 else b'',d['state_json'],d['effect_json'] or b'',d['acq_previous_json'] or b'',pi or b'',po or b'',(d['policy_authority'] or '').encode('ascii'),b'' if pe is None else I(pe),W.encode('ascii'),priv)
    return W,E,priv

def dbrows(p,c,rows):
    # URI + immutable + query_only, no native code or SQLite extension loaded. Filename was checked against fixed IDs.
    need(not p.is_symlink(),'DB_symlink');need(all(not Path(str(p)+s).exists() for s in ('-wal','-shm','-journal')),'DB_sidecar')
    db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    try:
        db.execute('PRAGMA query_only=ON');db.execute('PRAGMA trusted_schema=OFF');need(db.execute('PRAGMA quick_check').fetchall()==[('ok',)],'DB_integrity')
        need([r[1] for r in db.execute('PRAGMA table_info(events)')]==list(COLUMNS),'DB_event_schema');need([r[1] for r in db.execute('PRAGMA table_info(meta)')]==['k','v'],'DB_meta_schema')
        meta=dict(db.execute('SELECT k,v FROM meta LIMIT 32'));need(set(meta)=={'schema','case_json'} and type(meta.get('schema')) is bytes and meta['schema']==b'R15_A1_DB_V1' and type(meta.get('case_json')) is bytes and eq(rjson(meta['case_json']),c),'DB_meta_binding')
        allrows=db.execute('SELECT '+','.join(COLUMNS)+' FROM events ORDER BY revision LIMIT 7').fetchall();need(len(allrows)==len(rows)==6,'DB_count')
        prev_event=b'';priv=framed(b'R15.A1.private.empty.1').encode('ascii');seen_req=set()
        for actual,t in zip(allrows,rows):
            d=dict(zip(COLUMNS,actual))
            for k in ('revision','parent_revision','tick','request_id',*KEYS):need(type(t[k]) is type(d[k]) and t[k]==d[k],'DB_trace_link:'+k)
            for key,src in [('state_json','state'),('effect_json','effect'),('acq_previous_json','acq_previous')]:
                z=d[key]
                if t[src] is None:need(z is None,'DB_unexpected:'+key)
                else:need(type(z) is bytes and eq(rjson(z),t[src]),'DB_trace_content:'+key)
            pp=t['policy']; pk=(d['policy_in'],d['policy_out'],d['policy_exit'],d['policy_authority'])
            if pp is None:need(all(x is None for x in pk),'unexpected_DB_private_frame')
            else:need(type(pk[0]) is type(pk[1]) is bytes and fmt_int(pk[2]) and pk==(assert_wire(pp['input_hex'],64),assert_wire(pp['output_hex'],16),pp['exit_code'],pp['authority']),'DB_private_frame')
            need(d['request_id'] not in seen_req,'duplicate_request');seen_req.add(d['request_id'])
            world,event,priv=record_hashes(c,meta['case_json'],d,prev_event,priv);need((world,event,priv.decode('ascii'))==(d['world_sha256'],d['event_sha256'],d['private_sha256']),'DB_three_raw_commitments');prev_event=event.encode('ascii')
    finally:db.close()

def observe(maxs,key,d):
    need(math.isfinite(float(d)),'nonfinite_residual:'+key);d=abs(float(d));maxs[key]=max(d,maxs.get(key,0));need(d<=EPS,'residual:'+key)
def compare(a,b,key,m):
    if type(b) is dict:
        need(type(a) is dict and a.keys()==b.keys(),'keys:'+key)
        for k in b:compare(a[k],b[k],k,m)
    elif type(b) is list:
        need(type(a) is list and len(a)==len(b),'shape:'+key)
        for x,y in zip(a,b):compare(x,y,key,m)
    elif key in NNUM:
        need(type(a) in (int,float),'numeric:'+key);observe(m,NNUM[key],a-b)
    elif type(b) is float:
        need(type(a) in (int,float) and math.isfinite(a) and a==b,'fixed_SI:'+key)
    else:need(type(a) is type(b) and a==b,'exact:'+key)
def check_row(actual,expected,i,relay,m):
    need(type(actual) is dict and set(actual)==set(expected)|{'request_id',*KEYS},'trace_schema');rid=actual['request_id'];need(type(rid) is str and rid=='r'+str(expected['tick']),'request_id');need(all(type(actual[k])is str and HEX.fullmatch(actual[k]) for k in KEYS),'stored_hash_shape')
    compare({k:actual[k] for k in expected},expected,'row',m)
    pp=actual['policy']
    if pp is not None:
        k=3*i+pp['stage']-1;need((assert_wire(pp['input_hex'],64),assert_wire(pp['output_hex'],16))==relay[k],'actual_relay_not_writer_copy')
    return True

def measured_physics(c,actual,m):
    p=c['plant'];x=p['actuator_slot'];y=p['goal_peer_slot'];partner=next(j for j in p['link_slots'] if j!=x)
    old=actual[0]['state'];orig=old['q_m'][x]-old['q_m'][partner]
    for row in actual[1:]:
        new=row['state'];e=row['effect'];h=e['dt_s'];dq=[a-b for a,b in zip(new['q_m'],old['q_m'])];dv=[a-b for a,b in zip(new['v_m_s'],old['v_m_s'])];mass=new['mass_kg'];ext=e['external_force_N'];internal=e['constraint_force_N'];g=e['g_m_s2'];F=e['actuator_force_N']
        for j in range(3):
            observe(m,'node_momentum_N_s',mass[j]*dv[j]-h*(ext[j]+internal[j]));observe(m,'kinematic_m',dq[j]-h*(old['v_m_s'][j]+new['v_m_s'][j])/2)
        observe(m,'constraint_offset_m',new['q_m'][x]-new['q_m'][partner]-orig);observe(m,'constraint_relative_v_m_s',new['v_m_s'][x]-new['v_m_s'][partner]);observe(m,'net_internal_N',sum(internal));observe(m,'total_momentum_N_s',sum(mi*di for mi,di in zip(mass,dv))-h*(sum(mass)*g+F))
        w_ext=sum(f*d for f,d in zip(ext,dq));w_int=sum(f*d for f,d in zip(internal,dq));dk=sum(.5*mass[j]*(new['v_m_s'][j]**2-old['v_m_s'][j]**2) for j in range(3));observe(m,'work_from_real_states_J',w_ext-dk);observe(m,'constraint_work_from_real_states_J',w_int);observe(m,'split_work_J',w_ext-e['actuator_work_J']-e['background_work_J']);observe(m,'delta_K_from_real_states_J',dk-e['delta_kinetic_J']);observe(m,'effort_increment_N_s',new['effort_N_s']-old['effort_N_s']-abs(F)*h);observe(m,'signed_increment_N_s',new['net_actuator_impulse_N_s']-old['net_actuator_impulse_N_s']-F*h)
        old=new
    a,b=actual[4]['state'],actual[5]['state'];G=((b['v_m_s'][x]-a['v_m_s'][x])+(b['v_m_s'][y]-a['v_m_s'][y]))/2;return G
