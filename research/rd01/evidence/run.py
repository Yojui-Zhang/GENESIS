"""One project-free bounded actor-local archive-consumption worker."""
from collections import Counter
from copy import deepcopy
import os
import resource
import stat
import sys
import time

sys.path.insert(0,"/src/research/rd01/evidence")
sys.path.insert(0,"/src/research/i1_cloud_integration_review")
from run_passive_check import boundary
from codec import CAP,canonical,decode,packet,sha

TRACE_CAP=320*1024
TRACE_BYTES=0


def preproject():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert not any(n in sys.modules for n in ("numpy","torch","shared_loop","mission_policy"))
    assert not os.path.exists("/src/research/rd02/W02-A/originals")


def emit(kind,**value):
    global TRACE_BYTES
    raw=canonical(dict(kind=kind,**value))
    assert len(raw)+1<=8192 and TRACE_BYTES+len(raw)+1<=TRACE_CAP
    TRACE_BYTES+=len(raw)+1
    print(raw.decode("ascii"),flush=True)


def load(digest):
    path="/input/projection.json"
    assert os.listdir("/input")==["projection.json"] and os.statvfs(path).f_flag & os.ST_RDONLY
    fd=os.open(path,os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and 0<st.st_size<=CAP and not st.st_mode & 0o222
        raw=f.read(CAP+1)
        assert len(raw)==st.st_size
    data=decode(raw,digest)
    emit("projection_read",bytes=len(raw),sha256=digest,ro=True,
         archive_mounted=False,project_imported=False)
    return data


def control(actor,fresh,scope):
    """Two semantic copies only, never counted as historical world receipts."""
    before=deepcopy(actor.private())
    missing=deepcopy(actor)
    missing_before=deepcopy(missing.private())
    supplied=fresh._replace(outcome=None,amount=None)
    result=missing.receive(supplied)
    assert result["outcome"]=="UNKNOWN" and result["actual_amount"] is None
    assert result["net_reserve_delta"]==fresh.reserve-actor.current.reserve
    assert missing.counts==missing_before["counts"] and missing.current==supplied
    assert result["source_stock"]==actor.current.local_stock
    assert result["fresh_stock"]==supplied.local_stock and missing.pending is None
    assert actor.private()==before
    emit("semantic_control",scope=scope,case="missing_outcome_amount",result="UNKNOWN",
         latest=result,before_counts=missing_before["counts"],after_counts=missing.counts,
         positive_updates=0,actual_receipt=False,original_unchanged=True)
    wrong=deepcopy(actor)
    original=deepcopy(wrong.private())
    try:
        wrong.receive(fresh._replace(amount=0))
    except ValueError as exc:
        reason=str(exc)
        assert reason=="REJECT_AMOUNT_BALANCE"
    else:
        raise AssertionError("contradictory explicit amount accepted")
    assert wrong.private()==original and actor.private()==before
    emit("semantic_control",scope=scope,case="contradictory_amount",result=reason,
         before_counts=original["counts"],after_counts=wrong.counts,
         positive_updates=0,actual_receipt=False,nonmutating=True,original_unchanged=True)


def consume(data):
    from consumer import ResourceExperience
    counts=Counter()
    naive_s=Counter()
    availability=Counter()
    model_totals={1:[0,0],4:[0,0]}
    controlled=False
    for scope in data["scopes"]:
        locator=scope["scope"]  # Outer evaluator only; never passed to actor.
        actor=ResourceExperience(packet(scope["init"]))
        counts["historical_init"]+=1
        emit("init",scope=locator,owner=actor.current.id,model_counts=actor.counts)
        for row in scope["pairs"]:
            source,fresh=packet(row["source"]),packet(row["fresh"])
            assert actor.current==source
            actor.bind(source,row["tick"],row["command"])
            if not controlled and source.local_stock==1 and fresh.outcome=="COLLECT_GRANTED":
                control(actor,fresh,locator)
                counts["semantic_controls"]+=2
                controlled=True
            old=dict(actor.counts)
            evidence=actor.receive(fresh)
            assert evidence["source_tick"]==source.tick and evidence["fresh_tick"]==fresh.tick
            assert evidence["actual_amount"]==fresh.amount
            assert evidence["net_reserve_delta"]+1==fresh.amount
            assert actor.current==fresh and actor.pending is None
            # These are observed stationary states, NOT motor-action labels.
            assert source.pose==fresh.pose and source.velocity==fresh.velocity==(0,0,0)
            assert source.ray is fresh.ray is None
            stock=source.local_stock
            bucket=str(stock) if stock is not None else "None"
            availability[(bucket,"source")]+=1
            availability[(bucket,"fresh_"+str(fresh.local_stock))]+=1
            counts["historical_pairs"]+=1
            counts["balance_amount_matches"]+=1
            counts["actual_"+bucket+"_"+fresh.outcome]+=1
            if stock in (1,4):
                delta_model=tuple(a-b for a,b in zip(actor.counts[stock],old[stock]))
                assert delta_model==(int(fresh.amount==1),int(fresh.amount==0))
                assert all(actor.counts[s]==old[s] for s in old if s!=stock)
                counts["positive_stock_updates"]+=1
                naive=stock-fresh.local_stock if fresh.local_stock is not None else None
                if stock==1:
                    assert naive in (0,1)
                    naive_s["TP" if naive==fresh.amount==1 else
                            "TN" if naive==fresh.amount==0 else
                            "FP" if naive==1 else "FN"]+=1
                else:
                    assert naive==4 and fresh.amount==1
                    counts["sufficient_naive_overcredit"]+=1
            else:
                assert actor.counts==old
                counts["no_positive_stock_update"]+=1
                if stock==0:
                    assert fresh.local_stock==0
                    naive=0-fresh.local_stock
                    counts["known_empty_naive_zero"]+=1
                else:
                    assert fresh.local_stock is None
                    naive=None
                    counts["unavailable_no_arithmetic"]+=1
            emit("historical_admitted",scope=locator,owner=source.id,
                 latest=evidence,balance_implied_amount=evidence["net_reserve_delta"]+1,
                 naive_stock_credit=naive,counts_before=old,counts_after=actor.counts,
                 observed_rest=True,ray_unavailable=True,
                 motor_updates=0,ray_updates=0,peer_updates=0,g5_updates=0,
                 actual_new_proposal=False,actual_new_receipt=False)
        assert actor.current.tick==4 and actor.pending is None
        for stock in model_totals:
            model_totals[stock][0]+=actor.counts[stock][0]
            model_totals[stock][1]+=actor.counts[stock][1]
    assert controlled
    want=Counter(historical_init=96,semantic_controls=2,historical_pairs=384,
                 balance_amount_matches=384,positive_stock_updates=160,
                 no_positive_stock_update=224,sufficient_naive_overcredit=32,
                 known_empty_naive_zero=96,unavailable_no_arithmetic=128,
                 actual_1_COLLECT_GRANTED=32,actual_1_NO_STOCK=96,
                 actual_4_COLLECT_GRANTED=32,actual_0_NO_STOCK=96,
                 actual_None_NOT_ELIGIBLE=128)
    expected_avail=Counter({("1","source"):128,("1","fresh_1"):96,("1","fresh_0"):32,
                            ("4","source"):32,("4","fresh_0"):32,
                            ("0","source"):96,("0","fresh_0"):96,
                            ("None","source"):128,("None","fresh_None"):128})
    # Report source/fresh distinctions and all actual source-qualified counts.
    gate=(counts==want and availability==expected_avail and
          naive_s==Counter(TP=8,FP=24,FN=24,TN=72) and model_totals=={1:[32,96],4:[32,0]})
    emit("summary",counts=counts,availability=[(a,b,n) for (a,b),n in sorted(availability.items())],
         positive_stock_model_totals=model_totals,naive_s=naive_s,
         new_world_updates=0,new_actual_proposals=0,new_actual_receipts=0,
         motor_updates=0,ray_updates=0,peer_updates=0,g5_updates=0,
         complete_gate=gate,result="E01_SCOPED_EXPERIENCE_ONLY_NO_STRATEGY_ADOPTION" if gate else "FAIL")
    assert gate,"E01 denominator/receipt gate; preserve result, no retry"


if __name__=="__main__":
    start=time.monotonic()
    boundary()
    preproject()
    if sys.argv[1:]==["--preflight"]:
        assert not os.path.exists("/input") and "consumer" not in sys.modules
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    assert len(sys.argv)==3 and sys.argv[1]=="--consume"
    data=load(sys.argv[2])
    preproject()
    consume(data)
    preproject()
    print("peak_rss_kib=",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=",time.monotonic()-start,flush=True)
