"""Complete exogenous outcomes, frozen old/current forecasts, no action or model fitting."""
import json

V0 = (0, 0)
V1 = (1, 0)  # both immutable at t0
METHODS = ('unversioned','reset','equal_output_scope','frozen_shadow','immutable_replay')
TIMELINE = ((1,5,0), (2,6,1))  # origin, available, private input
SWITCH = 4
CUT = 7


def forecast(model, visible):
    return model[visible]


def issue_all():
    # No label or context of the external scoring root is passed into inference.
    records = []
    for origin, arrival, visible in TIMELINE:
        assert origin < SWITCH < arrival < CUT
        records.append((origin, arrival, visible, forecast(V0, visible), forecast(V1, visible)))
    return tuple(records)


def assess(issued, truth):
    # A separate analytic evaluator can score a fixed, already frozen prediction
    # function with the original lawful input; it is never an actual v1 action.
    out = []
    for origin, arrival, visible, old_prediction, shadow in issued:
        assert arrival <= CUT
        y = truth[visible]
        old_score = int(old_prediction == y)
        new_score = int(shadow == y)
        replay = int(forecast(V1, visible) == y)
        # We know the two functions are equal on this entire binary input class,
        # not merely that one old prediction was correct.
        same = V1[visible] == V0[visible]
        out.append((visible, new_score, (old_score, None, old_score if same else None, new_score, replay)))
    return out


def prospective(assessment, truth):
    # Reuse or abstention is an illustrative decision, not an action or physical outcome.
    scores = []
    for i in range(len(METHODS)):
        use = wrong = correct = 0
        for x, _, values in assessment:
            if values[i] == 1:
                use += 1
                hit = int(V1[x] == truth[x])
                correct += hit
                wrong += 1-hit
        scores.append([len(assessment), use, correct, wrong, len(assessment)-use, correct - 2*wrong])
    return scores


def run():
    issued = issue_all()
    roots = [dict(prior_label=truth, assessment=assess(issued, truth)) for truth in ((1,0),(0,1))]
    totals = []
    for i,name in enumerate(METHODS):
        n = sum(len(r['assessment']) for r in roots)
        known = sum(vals[i] is not None for r in roots for _,_,vals in r['assessment'])
        correct = sum(vals[i] == ref for r in roots for _,ref,vals in r['assessment'])
        totals.append([n,known,correct,known-correct,n-known])
    assert totals == [[4,4,2,2,0],[4,0,0,0,4],[4,2,2,0,2],[4,4,4,0,0],[4,4,4,0,0]]
    for r in roots:
        y = r['prior_label']
        for x,ref,vals in r['assessment']:
            assert (vals[0] == ref) == (x==1)
            assert vals[3]==vals[4]==ref
        r['counterpart_future_continues'] = prospective(r['assessment'], y)
        r['counterpart_future_changed'] = prospective(r['assessment'], tuple(1-v for v in y))
    def pool(k):
        return [[sum(r[k][i][j] for r in roots) for j in range(6)] for i in range(len(METHODS))]
    pooled_continues = pool('counterpart_future_continues')
    pooled_changed = pool('counterpart_future_changed')
    assert pooled_continues == [[4,2,1,1,2,-1],[4,0,0,0,4,0],[4,1,1,0,3,1],[4,2,2,0,2,2],[4,2,2,0,2,2]]
    assert pooled_changed == [[4,2,1,1,2,-1],[4,0,0,0,4,0],[4,1,0,1,3,-2],[4,2,0,2,2,-4],[4,2,0,2,2,-4]]
    return {'methods':METHODS,'historical_columns':['total','covered','correct_attribution','wrong_attribution','unknown'],
            'future_columns':['total','use','correct','wrong','abstain','net_utility'],
            'historical_totals':totals,'continues_totals':pooled_continues,'changed_totals':pooled_changed,
            'issued_fields':['origin','available','own_input','actual_v0_prediction','frozen_v1_shadow'],
            'issued_same_per_root':issued,'roots':roots,
            'per_root_counts':{'distinct_historical_outcomes':2,'realized_v0_forecasts':2,
                               'extra_candidate_shadow_inferences':2,'extra_immutable_replay_inferences':2}}

if __name__ == '__main__':
    print(json.dumps(run(),sort_keys=True,indent=2))
