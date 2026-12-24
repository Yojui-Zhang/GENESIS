"""One finite comparison counterexample; offline only, paper rules fixed in advance."""
import json

OLD_PAIRS = [(o,c) for c,d in ((101,8),(113,4),(121,4),(129,4)) for o in (c-d,c+d)]
NEW_PAIR = (133,121)

def one(old):
    return int(old in (109,125))

def three(old):
    return 2 if old == 133 else one(old)

def choose(memory, current):
    return int(memory == int(current in (113,129)))  # new state 2 always declines here

def run():
    by_pair = {}
    for old,cur in [*OLD_PAIRS,NEW_PAIR]:
        y = int((2*cur-old)>cur)
        out = [0,choose(one(old),cur),choose(three(old),cur),int(cur>old)]
        by_pair[old,cur] = (y,out)
    def scores(keys):
        return [sum(by_pair[k][1][i] == by_pair[k][0] for k in keys) for i in range(4)]
    assert scores(OLD_PAIRS) == [4,8,8,8] and scores([NEW_PAIR]) == [1,0,1,1]
    # Contradiction for ANY deterministic 1-bit state, not only for the table above:
    # a single current plus the same stored state cannot produce opposite outputs.
    witnesses = ((117,125,121),(125,133,129),(117,133,121))
    for a,b,c in witnesses:
        assert by_pair[a,c][0] != by_pair[b,c][0]
    assert len({three(o) for o in (117,125,133)}) == 3
    return {'arm_order':['fixed_decline','one_bit_public_support','three_state_public_support','int16_compare'],
            'base_by_current':{c:scores([p for p in OLD_PAIRS if p[1]==c]) for c in (101,113,121,129)},
            'base_hits_of_8':scores(OLD_PAIRS),'recombined_old_current':NEW_PAIR,
            'new_hits_of_1':scores([NEW_PAIR]),'all_hits_of_9':scores([*OLD_PAIRS,NEW_PAIR]),
            'new_future_mm':2*NEW_PAIR[1]-NEW_PAIR[0],
            'must_separate_old_a_old_b_at_current':witnesses,
            'forced_threshold_full_integer_domain_states':4001,
            'payload_bits_full_integer_domain':(4001-1).bit_length()}

if __name__ == '__main__':
    print(json.dumps(run(),sort_keys=True,separators=(',',':')))
