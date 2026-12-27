"""E87 isolated exact bounded digital inquiry; actual chosen clues only."""
from fractions import Fraction
from hashlib import sha256
from typing import NamedTuple
import json
import math

LIMIT=14
CAP,PRE,RET,FINAL,META=448976,512,384,8192,32768
ARMS=("F","G","R","C")
SAFE=1/LIMIT
LOSS=-.5-SAFE
used=meta_used=0

# Public, fixed combinatorics, never selected from any actual reset.
BOARDS=tuple((1<<i)|(1<<j) for i in range(16) for j in range(i+1,16))
ALL=(1<<len(BOARDS))-1
NEIGH=tuple(sum(1<<j for j in range(16) if abs(i//4-j//4)<=1 and abs(i%4-j%4)<=1) for i in range(16))
M=tuple(sum(1<<k for k,b in enumerate(BOARDS) if b&(1<<i)) for i in range(16))
C=tuple(tuple(sum(1<<k for k,b in enumerate(BOARDS)
                  if not b&(1<<i) and (b&NEIGH[i]).bit_count()==c) for c in range(3))
        for i in range(16))
assert len(BOARDS)==120
assert all((M[i]&C[i][c])==0 for i in range(16) for c in range(3))
assert all((M[i]|C[i][0]|C[i][1]|C[i][2])==ALL for i in range(16))


def canon(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def digest(b):
    return sha256(b).hexdigest()


def h(v):
    return digest(canon(v))


def size(v):
    return len(canon(v))+1


def emit(v,limit=8192):
    global used
    raw=canon(v)
    n=len(raw)+1
    assert n<=limit and used+n<=CAP
    used+=n
    print(raw.decode("ascii"),flush=True)


def reserve(n):
    if used+n+FINAL>CAP:
        emit(["RESOURCE_CENSOR",used,n],FINAL)
        raise RuntimeError("RESOURCE_CENSOR")


def meta(v):
    global meta_used
    n=size(v)
    assert meta_used+n<=META
    reserve(n)
    emit(v)
    meta_used+=n


def stop(why,data):
    emit(["INVALID",why,data],FINAL)
    raise RuntimeError(why)


def pack_word(word):
    assert type(word) is int and 0<=word<1<<32
    return word.to_bytes(4,"little")


def decode(arm,state):
    """Return only visited-safe membership and available actual safe constraints."""
    assert arm in ARMS and type(state) is bytes and len(state)==4
    word=int.from_bytes(state,"little")
    if arm in ("F","G"):
        pairs=tuple((i,x-1) for i in range(16) if (x:=(word>>(2*i))&3)!=0)
        return sum(1<<i for i,c in pairs),pairs
    mask=word&0xffff
    length=(word>>28)&3
    cap=2 if arm=="R" else 1
    assert word>>30==0 and length==min(cap,mask.bit_count())
    stored=((word>>16)&63,(word>>22)&63)
    assert all(x==0 for x in stored[length:])
    pairs=tuple((x&15,x>>4) for x in stored[:length])
    assert all(c in (0,1,2) and mask&(1<<i) for i,c in pairs)
    assert len({i for i,c in pairs})==length
    return mask,pairs


def pack_recent(arm,mask,pairs):
    assert arm in ("R","C") and 0<=mask<=0xffff
    cap=2 if arm=="R" else 1
    assert len(pairs)==min(cap,mask.bit_count())
    word=mask|(len(pairs)<<28)
    for k,(i,c) in enumerate(pairs):
        assert 0<=i<16 and c in (0,1,2) and mask&(1<<i)
        word|=(i|(c<<4))<<(16+6*k)
    data=pack_word(word)
    assert decode(arm,data)==(mask,tuple(pairs))
    return data


def recency_after_safe(arm,mask,pairs,i,c):
    """Exact recency state transition, shared by real update and lookahead."""
    assert arm in ("R","C") and not mask&(1<<i)
    count=2 if arm=="R" else 1
    return pack_recent(arm,mask|(1<<i),((i,c),*pairs)[:count])


def posterior(arm,state):
    mask,pairs=decode(arm,state)
    s=ALL
    for i in range(16):
        if mask&(1<<i):
            s&=ALL^M[i]
    for i,c in pairs:
        s&=C[i][c]
    assert s!=0
    return mask,s


class Analysis(NamedTuple):
    mask:int
    support:int
    available:tuple
    risks:tuple  # exact integer numerators aligned to available
    two:tuple    # exact integer two-step reward numerator, units1/14
    action:int


def choose(arm,state):
    """Pure exact selection from the four private bytes and public law only."""
    mask,s=posterior(arm,state)
    n=s.bit_count()
    avail=tuple(i for i in range(16) if not mask&(1<<i))
    assert 0<=mask.bit_count()<LIMIT and len(avail)>=3
    risks=tuple((s&M[i]).bit_count() for i in avail)
    # Retained clue records only; never use the evaluator's actual history.
    recent=decode(arm,state)[1] if arm in ("R","C") else ()
    scores=[]
    for i,m in zip(avail,risks,strict=True):
        val=n-9*m
        if mask.bit_count()!=LIMIT-1:
            for c in range(3):
                sc=s&C[i][c]
                nc=sc.bit_count()
                if nc:
                    # For bounded recency the next actor really forgets
                    # any evicted clue. Choose its next greedy action using
                    # precisely that hypothetical next private state, then
                    # value the chosen action under the CURRENT conditional
                    # support. Neither hypothetical branch becomes evidence.
                    if arm in ("R","C"):
                        next_state=recency_after_safe(arm,mask,recent,i,c)
                        next_mask,sp=posterior(arm,next_state)
                        assert next_mask==mask|(1<<i) and sc&sp==sc
                        jstar=min((j for j in avail if j!=i),key=lambda j:((sp&M[j]).bit_count(),j))
                        best=(sc&M[jstar]).bit_count()
                    else:
                        # Full history keeps every actual constraint; the
                        # greedy next-state posterior equals current sc.
                        best=min((sc&M[j]).bit_count() for j in avail if j!=i)
                    val+=nc-9*best
        scores.append(val)
    # G does not use the two-step diagnostics in its decision.
    if arm=="G":
        index=min(range(len(avail)),key=lambda j:(risks[j],avail[j]))
    else:
        index=min(range(len(avail)),key=lambda j:(-scores[j],avail[j]))
    return Analysis(mask,s,avail,risks,tuple(scores),avail[index])


def update(arm,state,i,obs,reward,term,trunc):
    """Only submitted own chosen tile and its native actual returned receipt."""
    mask,pairs=decode(arm,state)
    assert type(i) is int and 0<=i<16 and not mask&(1<<i)
    assert type(obs) is int and 0<=obs<=2 and type(reward) is float
    assert type(term) is bool and type(trunc) is bool and not trunc
    if reward==LOSS:
        # Native terminal mine clue is NOT a safe revealed observation.
        assert term
        return state
    assert reward==SAFE and term==(mask.bit_count()==LIMIT-1)
    if arm in ("F","G"):
        word=int.from_bytes(state,"little")|((obs+1)<<(2*i))
        new=pack_word(word)
    else:
        new=recency_after_safe(arm,mask,pairs,i,obs)
    m,s=posterior(arm,new)
    assert m==mask|(1<<i)
    return new


class Own(NamedTuple):
    tick:int
    selected:int|None
    clue:int
    reward:str|None
    terminated:bool
    truncated:bool


def initial_board(env):
    """Evaluator mount only. No hidden board/neighbor access after reset."""
    a=env.hidden_grid
    assert a.shape==(4,4) and a.dtype.str=="|i1" and a.flags.c_contiguous
    raw=a.tobytes(order="C")
    assert len(raw)==16 and all(v in (0,1) for v in raw) and sum(raw)==2
    return raw,sum(v<<i for i,v in enumerate(raw))


def shadow(history,arm,actual):
    """Evaluator-only recency view of the exact already-received F prefix."""
    mask=sum(1<<i for i,c in history)
    keep=2 if arm=="R" else 1
    state=pack_recent(arm,mask,tuple(reversed(history[-keep:])))
    alt=choose(arm,state)
    assert alt.mask==actual.mask and actual.support&alt.support==actual.support
    k=alt.available.index(actual.action)
    # No new action, no native outcome for these hypothetical selectors.
    return (arm,state.hex(),f"{alt.support:030x}",alt.support.bit_count(),alt.action,
            alt.risks[k],alt.two[k])


class Trial:
    """Trusted evaluator and one fresh native instance; actor never sees it."""
    def __init__(self,case,seed,arm,Env):
        self.case,self.seed,self.arm=case,seed,arm
        self.env=Env()
        assert self.env.dims==(4,4) and self.env.num_mines==2 and self.env.max_episode_length==LIMIT
        assert self.env.success_reward_scale==SAFE and self.env.fail_reward_scale==LOSS
        assert self.env.bad_action_reward_scale==-0.5/(LIMIT-2)
        # No hidden inspection except this actual initial immutable board read.
        reserve(512)
        obs,info=self.env.reset(seed=seed)
        assert type(obs) is int and obs==0 and info=={}
        initial,board=initial_board(self.env)
        assert self.env.timestep==0
        self.initial,self.board=initial,board
        self.p=Own(0,None,obs,None,False,False)
        self.state=bytes(4)
        self.steps=0
        self.units=0
        self.reward_sum=0.
        self.brier=Fraction(0)
        self.safe=self.certified=self.uncertain=self.mines=0
        self.history=[]  # evaluator-only actual safe clues for F shadows/all-arm audit
        self.decisions=[]  # evaluator-only exact actual pre and return prefix
        self.witnesses={"R":{"safe_choice":0,"safe_certificate":0,"older_support":0},
                        "C":{"safe_choice":0,"safe_certificate":0,"older_support":0}}
        meta(["M",case,seed,arm,initial.hex(),f"{board:04x}",self.p,h(self.p),self.state.hex(),digest(self.state)])

    def step(self):
        p,state=self.p,self.state
        assert self.steps==p.tick<LIMIT and not p.terminated and not p.truncated
        try:
            decision=choose(self.arm,state)
        except AssertionError:
            stop("PRIVATE_POSTERIOR_OR_STATE_UNSUPPORTED",[self.case,p.tick,state.hex()])
        n=decision.support.bit_count()
        i=decision.action
        k=decision.available.index(i)
        m=decision.risks[k]
        # Independent custody check entirely outside actor: initial board
        # must remain compatible with actual revealed evidence. Its identity
        # is never passed to choose(), update() or shadow().
        assert decision.support&(1<<BOARDS.index(self.board))
        assert decision.mask==sum(1<<j for j,c in self.history)
        sh=tuple(shadow(self.history,a,decision) for a in ("R","C")) if self.arm=="F" else ()
        pre=["P",self.case,p.tick,h(p),state.hex(),digest(state),f"{decision.support:030x}",n,i,
             decision.risks,decision.two,sh]
        assert size(pre)<=PRE
        reserve(PRE+RET)
        emit(pre,PRE)
        self.steps+=1
        obs,reward,term,trunc,info=self.env.step((i//4,i%4))
        t=self.steps
        try:
            assert type(obs) is int and 0<=obs<=2
            assert type(term) is bool and type(trunc) is bool and info=={}
            assert type(reward) is float and math.isfinite(reward)
            hazard=bool(self.board&(1<<i))
            expected_clue=(self.board&NEIGH[i]).bit_count()
            assert obs==expected_clue and not decision.mask&(1<<i)
            expected_term=hazard or self.safe+1==LIMIT
            assert reward==(LOSS if hazard else SAFE) and term==expected_term and not trunc
            new=update(self.arm,state,i,obs,reward,term,trunc)
            packet=Own(t,i,obs,reward.hex(),term,trunc)
            units=-8 if hazard else 1
            row=["R",self.case,t,i,obs,reward.hex(),term,trunc,new.hex(),digest(new),h(packet),units]
            assert size(row)<=RET and size(pre)+size(row)<=PRE+RET
        except (AssertionError,ValueError,TypeError,IndexError,AttributeError,OverflowError) as exc:
            # Retain the actual returned values before stopping; never
            # back-fill inferred valid observations after an anomaly.
            got=[obs if type(obs) is int else repr(obs)[:80],
                 reward.hex() if type(reward) is float else repr(reward)[:80],
                 term if type(term) is bool else repr(term)[:80],
                 trunc if type(trunc) is bool else repr(trunc)[:80],repr(info)[:160]]
            emit(["INVALID_ACTUAL",self.case,t,i,got,type(exc).__name__,str(exc)[:160]],FINAL)
            raise
        emit(row,RET)
        self.decisions.append((p,state,decision,packet,units,sh))
        self.brier+=(Fraction(m,n)-int(hazard))**2
        self.certified+=int(m==0)
        self.uncertain+=int(m>0)
        self.units+=units
        self.reward_sum+=reward
        if hazard:
            self.mines+=1
        else:
            self.safe+=1
            if self.arm=="F":
                for a,_,support,n_alt,c_alt,m_alt,_ in sh:
                    # These are actual F safe outcomes; shadows have no
                    # outcomes. Require actual older support reduction.
                    older=int(support,16)!=decision.support
                    cert=older and m==0 and m_alt>0
                    different=older and c_alt!=i
                    self.witnesses[a]["safe_certificate"]+=int(cert)
                    self.witnesses[a]["safe_choice"]+=int(different)
                    self.witnesses[a]["older_support"]+=int(cert or different)
            self.history.append((i,obs))
        self.state,self.p=new,packet

    def summary(self):
        assert len(self.decisions)==self.steps==self.p.tick and self.p.terminated and not self.p.truncated
        assert self.safe+self.mines==self.steps and self.certified+self.uncertain==self.steps
        assert self.units==self.safe-8*self.mines
        assert self.safe==LIMIT and self.mines==0 or self.safe<LIMIT and self.mines==1
        b=self.brier/self.steps
        counts=(tuple(tuple(self.witnesses[a][k] for k in ("safe_choice","safe_certificate","older_support"))
                      for a in ("R","C")) if self.arm=="F" else None)
        return ["CASE",self.case,self.seed,self.arm,self.steps,self.safe,self.mines,self.safe==LIMIT,
                self.p.terminated,self.p.truncated,self.units,self.reward_sum.hex(),[b.numerator,b.denominator],
                self.certified,self.uncertain,counts,self.state.hex(),h(self.p)]


def compare(f,other):
    """Earliest actual matched-prefix distinct choice; never off-policy outcomes."""
    assert f.seed==other.seed and f.initial==other.initial and f.arm=="F"
    out=None
    for i,(fa,ob) in enumerate(zip(f.decisions,other.decisions)):
        fp,fs,fd,fr,fu,fsh=fa
        op,os,od,orr,ou,osh=ob
        assert fp==op and fd.mask==od.mask
        if other.arm=="G":
            assert fs==os and fd.support==od.support and fd.risks==od.risks and fd.two==od.two
        else:
            assert fd.support&od.support==fd.support
        if fd.action!=od.action:
            fi=fd.available.index(fd.action)
            oi=fd.available.index(od.action)
            oj=od.available.index(od.action)
            f_later=tuple((q[2].action,q[4]) for q in f.decisions[i+1:])
            o_later=tuple((q[2].action,q[4]) for q in other.decisions[i+1:])
            later_steps=(len(f_later),len(o_later))
            later_units=(sum(u for a,u in f_later),sum(u for a,u in o_later))
            later_safe=(sum(u==1 for a,u in f_later),sum(u==1 for a,u in o_later))
            later_distinct=tuple(a for a,u in f_later)!=tuple(a for a,u in o_later)
            later_reward_distinct=tuple(u for a,u in f_later)!=tuple(u for a,u in o_later)
            out=dict(source_tick=i,own_sha=h(fp),known_safe_mask=f"{fd.mask:04x}",
                     same_lawful_prefix=True,F_state=fs.hex(),other_state=os.hex(),
                     F_support=f"{fd.support:030x}",other_support=f"{od.support:030x}",
                     F_action=fd.action,other_action=od.action,
                     F_selected_risk=[fd.risks[fi],fd.support.bit_count()],
                     other_selected_risk=[od.risks[oj],od.support.bit_count()],
                     F_risk_for_other_from_F_info=[fd.risks[oi],fd.support.bit_count()],
                     F_two_score=fd.two[fi],other_action_two_score_on_F_info=fd.two[oi],
                     other_selected_two_score=od.two[oj],
                     strict_F_two_score=fd.two[fi]>fd.two[oi],
                     older_support=fd.support!=od.support,
                     actual_selected_rewards=[fu,ou],actual_selected_terminal=[fr.terminated,orr.terminated],
                     actual_later_steps=later_steps,actual_later_units=later_units,actual_later_safe=later_safe,
                     actual_later_distinct_choice=later_distinct,actual_later_different_reward=later_reward_distinct,
                     actual_trajectory_delta=f.units-other.units)
            break
        assert fr==orr and fu==ou
    if out is None:
        assert len(f.decisions)==len(other.decisions) and f.units==other.units
    return dict(seed=f.seed,other=other.arm,first_different=out,
                actual_F_units=f.units,actual_other_units=other.units,actual_F_minus_other=f.units-other.units)


def run():
    from popgym.envs.minesweeper import MineSweeperEasy
    meta(["LAW","E87","4x4 row-major cells; known hidden two-cell uniform placements; safe clues from actual own selected safe tiles only; reset dummy0",
          "persistent 4B little-endian: F/G 2-bit map 0 unknown,1/2/3 safe clue0/1/2; R/C mask16, newest6, older6, len2, top2zero",
          "P [case,prior_tick,own_SHA,private_state_hex,raw_state_SHA,support120_hex,n,chosen_tile,unvisited_row_major_risk_numerators,unvisited_row_major_two_scores,shadow_R/C_only_for_F]",
          "R [case,return_tick,selected_tile,actual_clue,reward_hex,terminated,truncated,new_state_hex,raw_state_SHA,new_own_SHA,actual_reward_units]",
          "M [case,seed,arm,actual_initial_board_int8_hex,evaluator_mine_mask_hex,own_packet,own_SHA,state_hex,state_SHA]",
          "own [tick,last selected,returned scalar clue,reward_hex_or_null,terminated,truncated]; reset is dummy, not safe clue",
          "shadow [arm,4B_state_hex,support120_hex,n,shadow_selected,risk_numerator_at_F_action,shadow_2step_score_at_F_action]; no off-policy outcome",
          "all actual selected risk estimates m/n; Brier exact fraction on actual chosen hazard; F/R/C exact two-step integer criterion with greedy second choice; R/C next hypothetical 4B state uses real eviction, chooses next greedy from S_prime then values under current conditional S_ic; no recursion or hypothetical source update; G min risk tie low row-major, two-step diagnostic only",
          "CASE [case,seed,arm,actual_steps,safe,mine,win,terminated,truncated,actual_net_units,actual_reward_hex,selected_Brier_fraction,zero_risk,uncertain,shadow_R/C_counts(choice,certificate,older_support)_or_null,state_hex,own_SHA]",
          "PAIR [seed,other_arm,first_actual_divergence_or_null,F_units,other_units,F_minus_other]; divergence fields [source_tick,own_SHA,mask_hex,F_state,other_state,F_support,other_support,F_action,other_action,F_risk,other_risk,F_risk_for_other,F_two,other_action_two_on_F_info,other_two,strict_F,older_support,actual_rewards,actual_terminals,actual_later_steps,actual_later_units,actual_later_safe,later_choice_diff,later_reward_diff]",
          "actual safe +1 unit, mine -8 units, 1 unit=1/14 native reward. No repeats or valid trunc. No native hidden read after mount."])
    trials=[Trial(i,seed,arm,MineSweeperEasy) for i,(seed,arm) in enumerate((s,a) for s in range(8) for a in ARMS)]
    assert len({id(t.env) for t in trials})==32
    equal=[all(t.initial==group[0].initial for t in group) for group in [trials[i:i+4] for i in range(0,32,4)]]
    meta(["ACTUAL_INITIAL_GATE",equal])
    if not all(equal):stop("SAME_SEED_NATIVE_INITIAL_BOARD_MISMATCH",equal)
    for t in trials:
        while not t.p.terminated and not t.p.truncated and t.steps<LIMIT:
            t.step()
        meta(t.summary())
    summaries={a:[] for a in ARMS}
    comparisons={a:[] for a in ("G","R","C")}
    for i in range(0,32,4):
        f,g,r,c=trials[i:i+4]
        for t in (f,g,r,c):summaries[t.arm].append(t.units)
        for t in (g,r,c):
            row=compare(f,t)
            comparisons[t.arm].append(row)
            d=row["first_different"]
            keys=("source_tick","own_sha","known_safe_mask","F_state","other_state","F_support","other_support",
                  "F_action","other_action","F_selected_risk","other_selected_risk","F_risk_for_other_from_F_info",
                  "F_two_score","other_action_two_score_on_F_info","other_selected_two_score","strict_F_two_score",
                  "older_support","actual_selected_rewards","actual_selected_terminal","actual_later_steps",
                  "actual_later_units","actual_later_safe","actual_later_distinct_choice","actual_later_different_reward")
            meta(["PAIR",row["seed"],row["other"],None if d is None else tuple(d[k] for k in keys),
                  row["actual_F_units"],row["actual_other_units"],row["actual_F_minus_other"]])
    tests={}
    for a,rows in comparisons.items():
        fo,oo=summaries["F"],summaries[a]
        aggregate=sum(fo)-sum(oo)
        worst=min(fo)>=min(oo)
        if a=="G":
            witness=sum(row["first_different"] is not None and row["first_different"]["strict_F_two_score"]
                        and row["actual_F_minus_other"]>0 and row["first_different"]["actual_later_steps"][0]>0
                        and row["first_different"]["actual_later_safe"][0]>0
                        and (row["first_different"]["actual_later_distinct_choice"]
                             or row["first_different"]["actual_later_different_reward"]) for row in rows)
        else:
            witness=sum(t.witnesses[a]["older_support"] for t in trials if t.arm=="F")
        tests[a]=dict(aggregate_units_delta=aggregate,worst_F=min(fo),worst_other=min(oo),
                      no_worst_root_worsening=worst,witness_count=witness,
                      gate=bool(aggregate>0 and worst and witness>0))
    meta(dict(kind="summary",result="E87_BOUNDED_ACTIVE_INQUIRY_COMPLETE_PENDING_EXTERNAL_AUDIT",
              actual_steps=sum(t.steps for t in trials),actual_episodes=32,
              actual_wins={a:sum(t.safe==LIMIT for t in trials if t.arm==a) for a in ARMS},
              actual_net_units_per_root=summaries,gates=tests,
              primary_adoption_candidate=tests["G"]["gate"],secondary_history_candidates={a:tests[a]["gate"] for a in ("R","C")},
              no_offpolicy_rewards_or_formal_learning_claim=True))
