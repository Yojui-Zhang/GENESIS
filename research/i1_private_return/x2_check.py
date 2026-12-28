"""X2 exact arithmetic on the already published D2 64-history aggregate.
No generator, actor, latent target, unchosen bit, seed, or new observation.
"""
from collections import defaultdict
import csv
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path

PIN = "2cc5e995716b1701cbaf89c71ad0460efb4d579122ac8aa74f768dbee5da6f52"


def sign(d):
    return (d>0)-(d<0)


def check():
    raw = Path(__file__).with_name("d2_exact.tsv").read_bytes()
    assert sha256(raw).hexdigest() == PIN
    rows = list(csv.DictReader(raw.decode("ascii").splitlines(), delimiter="\t"))
    assert len(rows) == 64
    seen = set()
    histories = []
    by_d = defaultdict(list)
    by_sign = defaultdict(list)
    for row in rows:
        warm = row["warm_A0B0C0A1B1C1"]
        assert len(warm) == 6 and set(warm) <= set("01") and warm not in seen
        seen.add(warm)
        a0,b0,c0,a1,b1,c1 = warm
        d = int(a0==c0)+int(a1==c1)-int(b0==c0)-int(b1==c1)
        mass, valid = int(row["mass"]), int(row["valid_mass"])
        assert mass>0 and F(valid,mass)==F(3,4)
        assert valid+int(row["arefused_mass"])+int(row["atimeout_mass"])==mass
        odds = F(3)**d
        h = odds/(1+odds)
        a,b = F(1,2)+h/8,F(1,2)+(1-h)/8
        ac,bc = F(1,2)+F(valid,mass)*(a-F(1,2)),F(1,2)+F(valid,mass)*(b-F(1,2))
        choice = "A" if d>0 else "B" if d<0 else "AB"
        assert row["query_choices"] == choice
        assert F(row["A_accuracy"])==ac and F(row["B_accuracy"])==bc
        acc = max(ac,bc)
        assert F(row["active_best_accuracy"]) == acc
        p = max(a,b)   # Pr(Y equals the actually queried bit), conditional on value
        assert F(1,2) < p <= F(5,8)
        opt_brier = F(valid,mass)*p*(1-p)+F(mass-valid,mass)*F(1,4)
        assert F(row["paid_brier"])==opt_brier
        item = (mass,valid,d,p,acc,ac,bc,opt_brier)
        histories.append(item)
        by_d[d].append(item)
        by_sign[sign(d)].append(item)
    assert len(seen)==64 and set(by_d)==set(range(-2,3)) and set(by_sign)=={-1,0,1}
    total = sum(x[0] for x in histories)
    assert total==2097152
    assert [F(sum(x[0] for x in by_d[d]),total) for d in range(-2,3)]==[F(5,64),F(16,64),F(22,64),F(16,64),F(5,64)]
    assert sum(len(by_d[d]) for d in (-2,-1,1,2))==40
    print("X2 bounded evidence audit; 64 aggregate histories, not independent roots")
    print("input_sha256", PIN)
    print("d\thistories\tmass\tmass_fraction\tquery\tp_if_valid")
    for d,items in sorted(by_d.items()):
        m=sum(x[0] for x in items)
        p=items[0][3]
        assert all(x[3]==p for x in items)
        print(d,len(items),m,F(m,total),("A" if d>0 else "B" if d<0 else "AB"),p,sep="\t")
    print("sign\thistories\tmass\tpooled_p_if_valid\thard_accuracy")
    brier_sum = F(0)
    sign_acc_mass = F(0)
    for sg,items in sorted(by_sign.items()):
        m=sum(x[0] for x in items)
        v=sum(x[1] for x in items)
        pooled=sum(x[1]*x[3] for x in items)/v
        assert pooled==(F(9,16) if sg==0 else F(67,112))
        assert pooled>F(1,2)
        sign_group_acc=F(0)
        for mass,valid,d,p,acc,ac,bc,_ in items:
            # Hold pre-query sign policy fixed; same exactly optimal hard choices.
            # d=0 allows either source or symmetric tie, their accuracies agree.
            chosen_acc = ac if sg>=0 else bc
            assert sg!=0 or ac==bc
            assert chosen_acc==acc
            sign_group_acc+=mass*chosen_acc
            # Pooled calibration receives no additional evidence. Compare its
            # conditional Bernoulli expected squared error and retain no-values.
            brier_sum+=valid*(p*(1-pooled)**2+(1-p)*pooled**2)+(mass-valid)*F(1,4)
        sign_acc_mass+=sign_group_acc
        print(sg,len(items),m,pooled,sign_group_acc/m,sep="\t")
    full_loss=1-sum(x[0]*x[4] for x in histories)/total
    sign_loss=1-sign_acc_mass/total
    fixed_a_loss=1-sum(x[0]*x[5] for x in histories)/total
    fixed_b_loss=1-sum(x[0]*x[6] for x in histories)/total
    brier_full=sum(x[0]*x[7] for x in histories)/total
    brier_sign=brier_sum/total
    delta=brier_sign-brier_full
    assert full_loss==sign_loss==F(223,512)
    assert fixed_a_loss==fixed_b_loss==F(232,512)
    assert brier_full==F(10003,40960)
    assert delta==F(9,286720)>0
    print("hard_loss full/sign/fixed_A/fixed_B",full_loss,sign_loss,fixed_a_loss,fixed_b_loss)
    print("Brier full/sign/difference",brier_full,brier_sign,delta)
    print("coverage",F(sum(x[1] for x in histories),total),"query_fee",1)
    # Paper counterexamples: arithmetic only, no new scored root or action.
    assert (sign(1),sign(2)) == (1,1) and (sign(1-1),sign(2-1)) == (0,1)
    x,y=(F(3),F(1,3)),(F(1,3),F(3))
    assert x[0]*x[1]==y[0]*y[1]==1
    after_x,after_y=x[1]*F(5,4),y[1]*F(5,4)
    assert after_x==F(5,12)<1<F(15,4)==after_y
    print("paper same_sign_then_minus_one",0,1)
    print("paper same_odds_then_fifo_LR_5/4",after_x,after_y)
    print("paper state constructions bits: binary hard=1, fair sign=2, d warm=3, d passive=6, ordered two LR=6, warm+active differences=15")
    print("NOT an actor, experiment, restart, minimum whole state, blind confirmation, or I1/I2 acceptance")


if __name__=="__main__":
    check()
