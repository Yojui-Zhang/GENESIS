"""Independent original kernel-lifetime, ordered wire and actual durable-seal reconstruction."""
from r15_a2_q_common import *
from r15_a2_q_core import *
PREKEYS='schema fixture_sha256 phase complete online_processes online_frames online_inits online_probes online_updates online_seals terminal_processes terminal_frames stream_prefix_bytes stream_prefix_sha256 frame_prefix_sha256 process_prefix_sha256 seals barrier_monotonic_ns'.split()
def clock_cut(early_exit,barrier,late_start,late_io):
    need(all(type(n) is int and n>0 for n in (early_exit,barrier,late_start,late_io)) and early_exit<=barrier<late_start<=late_io,'not_a_real_temporal_cut')
def packet_claim(rawin,rawout,descriptor):
    eq((len(rawin),len(rawout)),(66,22),'real_semantic_packet_size')
    eq((descriptor['input_bytes'],descriptor['output_bytes'],descriptor['input_sha256'],descriptor['output_sha256']),(66,22,dig(rawin),dig(rawout)),'raw_transport_not_trace')
def relay(D):
    stream=raw(child(D.root,RELAY[0]));fb=raw(child(D.root,RELAY[1]));pb=raw(child(D.root,RELAY[2]))
    eq(len(stream),33088,'raw_wire_length');fr=lines(fb,376);pr=lines(pb,176)
    D.fr=index(fr,'ordinal');D.pr=index(pr,'process_ordinal')
    eq([r['ordinal'] for r in fr],list(range(1,377)),'serial_relay_ordinals')
    eq(set(D.pr),set(range(1,177)),'real_lifecycle_ordinals')
    pre=unjson(raw(child(D.root,'pregoal-index.json')));keys(pre,PREKEYS,'barrier_keys',True)
    for k,v in dict(schema='R15_A2_PREGOAL_V1',fixture_sha256=FIX,phase='SEALED_BEFORE_GOALS',complete=True,online_processes=40,online_frames=240,online_inits=40,online_probes=80,online_updates=80,online_seals=40,terminal_processes=0,terminal_frames=0,stream_prefix_bytes=21120,stream_prefix_sha256=dig(stream[:21120]),frame_prefix_sha256=dig(b''.join(fb.splitlines(keepends=True)[:240])),process_prefix_sha256=dig(b''.join(pb.splitlines(keepends=True)[:40]))).items():eq(pre[k],v,'real_pre_goal_prefix_or_count')
    barrier=pos(pre['barrier_monotonic_ns'],'barrier_timestamp');D.barrier=barrier
    eq([r['role'] for r in pr[:40]],['ONLINE']*40,'early_wait_order')
    eq([r['role'] for r in pr[40:]],['DECISION']*136,'late_wait_order')
    D.wire={};D.expected_frames={};by=grouped(fr,'process_ordinal');seen=set();last_io=0
    for i,r in enumerate(fr):
        a,b=stream[88*i:88*i+66],stream[88*i+66:88*i+88];o=r['ordinal'];D.wire[o]=(a,b)
        packet_claim(a,b,r)
        ti=pos(r['input_monotonic_ns'],'real_input_clock');to=pos(r['output_monotonic_ns'],'real_output_clock');need(last_io<=ti<=to,'serialized_actual_io');last_io=to
        need(to<=barrier if i<240 else ti>barrier,'semantic_io_across_barrier')
    for k,proc in D.pr.items():
        fd=by[k];early=k<=40;pid=pos(proc['pid'],'actual_pid');birth=proc['proc_start']
        need(type(birth) in (str,int) and bool(birth) and (pid,birth) not in seen,'fresh_kernel_lifetime');seen.add((pid,birth))
        need(proc['role']==('ONLINE' if early else 'DECISION'),'real_process_role')
        a=pos(proc['start_monotonic_ns'],'real_process_start');z=pos(proc['exit_monotonic_ns'],'real_process_exit')
        need(a<=fd[0]['input_monotonic_ns']<=fd[-1]['output_monotonic_ns']<=z,'io_outside_actual_process')
        need(z<=barrier if early else a>barrier,'process_across_barrier')
        eq(proc['exit_code'],0,'actual_process_exit')
        ops=[0,1,2,1,2,3] if early else [4];eq(len(fd),len(ops),'per_process_frames')
        eq((proc['first_ordinal'],proc['last_ordinal'],proc['frame_count']),(fd[0]['ordinal'],fd[-1]['ordinal'],len(fd)),'process_frame_binding')
        for i,(r,op) in enumerate(zip(fd,ops)):
            eq((r['pid'],r['proc_start'],r['local_frame']),(pid,birth,i+1),'wire_process_identity')
            actual=struct.unpack('>16i',D.wire[r['ordinal']][0][:64]);eq(actual[1],op,'raw_frame_opcode')
            need(r['op'] in (op,('INIT','PROBE','UPDATE','SEAL','DECIDE')[op]) and type(r['op']) in (int,str),'frame_operation_type')
    ex=max(r['exit_monotonic_ns'] for r in pr if r['role']=='ONLINE')
    for rr in pr:
        if rr['role']=='DECISION':clock_cut(ex,barrier,rr['start_monotonic_ns'],by[rr['process_ordinal']][0]['input_monotonic_ns'])
    D.byprocess=by;D.preg=index(pre['seals'],'parent_id','owner');D.pre=pre
    eq(set(D.preg),{(p,o) for p in D.parents for o in (0,1)},'forty_original_seal_records')
    eq({s['online_process_ordinal'] for s in D.preg.values()},set(range(1,41)),'one_encoder_per_own_state')
def wire(D,ordinal,request,reply):
    need(ordinal not in D.expected_frames,'duplicate_frame_consumption')
    eq(D.wire[ordinal],(request,reply),'actual_semantic_packet_or_return');D.expected_frames[ordinal]=True
def check_online(D,pid,owner):
    s=D.preg[pid,owner];po=s['online_process_ordinal'];pr=D.pr[po];rs=D.byprocess[po]
    eq((s['online_pid'],s['proc_start'],s['online_exit_code'],s['online_exit_monotonic_ns'],s['bytes']),(pr['pid'],pr['proc_start'],pr['exit_code'],pr['exit_monotonic_ns'],2),'original_online_exit')
    mem=b'\0\0';mem_at=[];o=rs[0]['ordinal']
    wire(D,o,pack_in(0,0,mem=mem),pack_out(0,mem));mem_at.append((o,mem,mem))
    for rr in (1,2):
        p=D.probe[pid,owner,rr];d=p['out_uL'];pro=rs[2*rr-1]['ordinal'];up=rs[2*rr]['ordinal']
        eq(p['update_frame_ordinal'],up,'actual_delivery_route')
        wire(D,pro,pack_in(1,rr,d),pack_out(1,mem,d))
        # This belief is computed solely from bytes actually received by this process.
        words=struct.unpack('>16i',D.wire[up][0][:64]);old=mem;mem=update(mem,words[4],list(words[9:12]))
        wire(D,up,pack_in(2,rr,d,bits=p['signal']),pack_out(2,mem));mem_at.append((up,old,mem))
    o=rs[-1]['ordinal'];wire(D,o,pack_in(3,3),pack_out(3,mem));mem_at.append((o,mem,mem))
    orig=raw(child(D.root,'seals/'+pid+'/'+str(owner)+'.bin'),2)
    eq((len(orig),orig,dig(orig)),(2,mem,s['sha256']),'durable_checkpoint_real_bytes')
    return mem,mem_at
