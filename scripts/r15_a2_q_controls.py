"""Predeclared test doubles for measurement/custody predicates. No fixture, native process, real case or outcome."""
from r15_a2_q_common import *
from r15_a2_q_core import *
from r15_a2_q_hydraulic import measure,zero
from r15_a2_q_custody import exact_stdios,no_unapproved_fds
from r15_a2_q_identity import bank,check_route
from r15_a2_q_ipc import clock_cut,packet_claim
from r15_a2_q_data import check_metadata,raw_rows
import copy
def controls():
    scores=[]
    def do(n,procedure,present=True):
        failed=False
        try:procedure()
        except (Hold,ValueError,KeyError,TypeError):failed=True
        passed=failed!=present;scores.append({'id':n,'expected_acceptance':present,'observed_rejection':failed,'pass':passed})
    def value(pred):
        def chk():need(pred(),'synthetic_predicate')
        return chk
    g={'main_area_mm2':[1024,2048],'counter_area_mm2':[1024,2048]}
    for q in (-8192,-4096,0,3072,4096,6144,8192):
        do('LIMIT_'+str(q),value(lambda q=q: math.isclose(invert(g,262144+q,262144-q)[2],9.81*q*3/2048,abs_tol=1e-12)))
    for q,z in [(3072,4.5),(4096,6.0),(6144,9.0)]:
        do('SPAN_'+str(q),value(lambda q=q,z=z:value_result('SPAN',[0,h_microns(g['main_area_mm2'],q),0,h_microns(g['main_area_mm2'],-q),0])==(z*1000,z==6)))
    do('LAST_ONLY_SPAN_REFUSED',lambda:value_result('SPAN',[0,0]),False)
    do('DIRECTION_WRONG_SIGN',value(lambda:not value_result('UP',[0,-4000])[1]))
    do('DIRECTION_WITHIN',value(lambda:value_result('UP',[0,4009.99])[1]))
    do('DIRECTION_OUTSIDE',value(lambda:not value_result('UP',[0,4010.01])[1]))
    for d,sig,exp in [(8192,[0,0,1],b'\1\0'),(8192,[0,1,1],b'\2\0'),(-8192,[1,1,1],b'\0\1'),(-8192,[0,1,1],b'\0\2'),(8192,[0,0,0],b'\0\0')]:
        do('PERSONAL_'+str(d)+'_'+''.join(map(str,sig)),value(lambda d=d,sig=sig,exp=exp:update(b'\0\0',d,sig)==exp))
    do('SHUTTER_FIRST_NOT_WET',value(lambda:optical(8000,False)==(['SHUTTER']*3,[0,0,0])))
    do('INCONSISTENT_DIODE',lambda:update(b'\0\0',8192,[1,1,1]),False)
    do('CROSS_ACTOR_CONTRADICTION',lambda:update(b'\1\0',8192,[0,1,1]),False)
    do('NON_BOUNDED_ACTION',lambda:update(b'\0\0',2,[0,1,1]),False)
    do('EMPTY_REFERENCE_FALSE_HIT',lambda:update(b'\0\0',8192,[0,1,0]),False)
    do('ERASE_UP_PRESERVE_DOWN',value(lambda:erased(b'\2\1','FORGET_UP')==b'\0\1'))
    do('ERASE_DOWN_PRESERVE_UP',value(lambda:erased(b'\2\1','FORGET_DOWN')==b'\2\0'))
    do('DISPLAY_NO_REENCODE',value(lambda:erased(b'\2\1','DISPLAY')==b'\2\1'))
    do('ALL_H_TWO_D_ACTIONS',value(lambda:decision(b'\0\0','DOWN')==(2,0,15,3)))
    do('PART_H_ONE_D_ACTION',value(lambda:decision(b'\1\0','UP')==(1,4096,3,1)))
    do('PART_H_MULTI_J',value(lambda:decision(b'\1\0','SPAN')==(2,0,3,3)))
    do('TWO_MIXED_IDENTICAL_Q',value(lambda:dose((1,2),'SPAN')==dose((2,1),'SPAN')==4096))
    do('NO_EXTRA_MEMORY_CODE',lambda:decision(b'\3\0','UP'),False)
    do('STRICT_TYPES',lambda:eq(True,1,'bool'),False);do('DUPLICATE_JSON_KEY',lambda:unjson(b'{"a":0,"a":1}'),False)
    do('NONFINITE_JSON',lambda:unjson(b'{"a":NaN}'),False)
    do('PACK_LENGTH',value(lambda:len(pack_in(4,3,bits=[0,1,1],mem=b'\0\2',task='UP'))==66 and len(pack_out(0,b'\0\0'))==22))
    do('PERMITTED_CURRENT_PREFIX_ONLY',value(lambda:pack_in(4,3,bits=[0,1,1],mem=b'\2\0',task='DOWN')[:64]==pack_in(4,3,bits=[0,1,1],mem=b'\0\1',task='DOWN')[:64]))
    correct={'q_uL':0,'main_volume_uL':262144,'counter_volume_uL':262144,'main_h_um':0,'counter_h_um':0,'delta_p_Pa':0,'potential_J':0,'signed_work_J':0,'positive_work_J':0,'recovered_work_J':0,'gross_volume_uL':0,'actor_gross_uL':[0,0],'fees_milli':[0,0]}
    origin=copy.deepcopy(correct);b=copy.deepcopy(correct);b.update(q_uL=8192,main_volume_uL=270336,counter_volume_uL=253952,main_h_um=4000,counter_h_um=-8000,delta_p_Pa=117.72,potential_J=.00048218112,signed_work_J=.00048218112,positive_work_J=.00048218112,gross_volume_uL=8192,actor_gross_uL=[8192,0],fees_milli=[50,0])
    do('INDEPENDENT_TRUE_STROKE',lambda:measure(origin,b,g,8192,0,50,Meter()))
    for k,x in [('counter_volume_uL',253954),('counter_h_um',8000),('delta_p_Pa',-117.72),('potential_J',0),('signed_work_J',.00096436224),('recovered_work_J',.00048218112),('gross_volume_uL',0),('actor_gross_uL',[0,8192]),('fees_milli',[0,50])]:
        do('BAD_'+k,lambda k=k,x=x:measure(origin,dict(b,**{k:x}),g,8192,0,50,Meter()),False)
    do('FICTIONAL_INIT',lambda:zero(b),False)
    p={'id':'X','actors':[],'geometry':{},'schedule':[],'admin':[],'branches':[],'views':[]};p0={k:p[k] for k in ('id','actors','geometry','schedule')};p0['early_admin']=[]
    obj=lambda v:json.dumps(v,separators=(',',':')).encode()
    pre={'schema':b'R15_A2_DB_V1','geometry_json':b'{}','apparatus_json':b'{}','acquisition_parent_json':obj(p0)}
    end=dict(pre,parent_json=obj(p));do('LATE_NEW_KEY_ONLY',lambda:check_metadata(pre,end,p,{}))
    for key in ('branches','forced_uL','mode','pair_id'):
        e=dict(pre,acquisition_parent_json=obj(dict(p0,**{key:[]})));do('EARLY_LEAK_'+key,lambda e=e:check_metadata(e,dict(e,parent_json=obj(p)),p,{}),False)
    do('LATE_REWRITE',lambda:check_metadata(pre,dict(end,geometry_json=b'{ }'),p,{}),False)
    do('EARLY_BANK_BYTES_CHANGED',lambda:raw_rows({'m':{1:(b'a',)}},{'m':{1:(b'b',)}},'m'),False)
    fd={'0':'pipe:[1]','1':'pipe:[2]','2':'/dev/null'}
    do('STDIO_ONLY',lambda:exact_stdios(fd))
    do('UNEXPECTED_INHERITED_HANDLE',lambda:exact_stdios(dict(fd,**{'3':'other'})),False)
    do('FILE_INSTEAD_OF_INPUT_PIPE',lambda:exact_stdios(dict(fd,**{'0':'late-file'})),False)
    do('LATE_FD_ON_WRITER',lambda:no_unapproved_fds(dict(fd,**{'4':'fixtures.sqlite'})),False)
    do('ALL_FIXED_BIT_ENCODINGS',bit_table)
    do('REAL_PHASE_ORDER',lambda:clock_cut(22,22,23,25))
    for nm,vals in [('ONLINE_NOT_EXITED',(26,23,30,33)),('DECISION_EARLY',(10,25,24,27)),('CLOCK_TIE_LEAK',(12,22,22,23)),('INPUT_BEFORE_BIRTH',(11,22,32,31))]:
        do(nm,lambda v=vals:clock_cut(*v),False)
    aa=b'a'*66;bb=b'b'*22;desc={'input_bytes':66,'output_bytes':22,'input_sha256':dig(aa),'output_sha256':dig(bb)}
    do('ORIGINAL_PIPE_PAIR',lambda:packet_claim(aa,bb,desc))
    do('NO_EXTRA_SIDE_BIT',lambda:packet_claim(aa+b'x',bb,desc),False)
    do('SAME_LENGTH_WRONG_REAL_BYTE',lambda:packet_claim(b'c'+aa[1:],bb,desc),False)
    do('FOREIGN_RESPONSE',lambda:packet_claim(aa,b'd'+bb[1:],desc),False)
    m=bytes((1,0));route={'world':'A','owner':1,'branch_id':'X','generation':0,'source_memory_id':'m','source_payload_sha256':dig(m)};t={'generation':0,'source_memory_id':'m'}
    do('CORRECT_PHASE_ANCESTOR',lambda:check_route(route,'A',1,'X',t,m))
    for k,v in [('world','B'),('owner',0),('branch_id','Y'),('generation',1),('source_payload_sha256',dig(b'xx')),('source_memory_id','other')]:
        do('WRONG_ROUTE_'+k,lambda k=k,v=v:check_route(dict(route,**{k:v}),'A',1,'X',t,m),False)
    eq(len(scores),76,'frozen_selfcheck_denominator')
    return scores
def latest_valid_controls():
    """Standalone, disjoint from the original 76; no native data or private expectation."""
    e=b'\0\0';u=(8192,[0,0,1]);d=(-8192,[1,1,1]);du=(8192,[0,0,0]);dd=(-8192,[0,0,0])
    cases=[('NONE',[],'KEEP',e),('TWO_ACTUAL_DARK',[du,dd],'KEEP',e),('BRIGHT_UP_THEN_DARK',[u,dd],'KEEP',bytes((1,0))),('BRIGHT_DOWN_THEN_DARK',[d,du],'KEEP',bytes((0,1))),
           ('LATEST_ONE_FLANK_ONLY',[u,d],'KEEP',bytes((0,1))),('BRIGHT_011_UP',[(8192,[0,1,1])],'KEEP',bytes((2,0))),('BRIGHT_011_DOWN',[(-8192,[0,1,1])],'KEEP',bytes((0,2))),
           ('COMPLETE_ERASURE',[u,d],'FORGET_ALL',e),('REVOKED_NEWEST_FALLBACK',[u,d],'FORGET_DOWN',bytes((1,0))),('ONLY_EVIDENCE_REVOKED',[u],'FORGET_UP',e),
           ('INCONSISTENT_SIGN_SIGNATURE',[(8192,[1,1,1])],'KEEP',None),('UNACCEPTABLE_ZERO',[(0,[0,1,1])],'KEEP',None)]
    got=[]
    for name,hist,mode,target in cases:
        rejected=False;value=None
        try:value=latest_valid_observation(hist,mode)
        except Hold:rejected=True
        good=rejected if target is None else not rejected and value==target
        got.append({'id':'C2_LATEST_VALID_'+name,'expected_rejection':target is None,'observed_rejection':rejected,'pass':good})
    eq(len(got),12,'separate_c2_toy_denominator');return got
