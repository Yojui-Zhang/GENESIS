#!/usr/bin/env python3
"""LEARNING-READINESS-01 fixed normal native command intents.

Same script for baseline and candidate. Only an actual paid native
question receipt permits an external answer; no synthetic state, source
or inferred teacher response. Candidate behavior is not assumed here.
"""
from pathlib import Path
import importlib.util
import os
import sys

TRANSPORT = Path(__file__).resolve().parent.parent / 'bridge_02' / 'experiment.py'
_spec = importlib.util.spec_from_file_location('readiness_preserved_bridge_transport', TRANSPORT)
_t = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_t)
# Both inherited logical and allocated archive guards read this shared cap.
_t._t.RAW_CAP = 24 * 1024 * 1024
need, emit, file_sha, cpu_used = _t.need, _t.emit, _t.file_sha, _t.cpu_used
status, steps = _t.status, _t.steps
X = '顯示我的目前狀態'
Y = '回想我的實際學習紀錄'
Z = '說明我現在的實際理由'
U = '這個問題尚未學會'
CASE_IDS = ('R1', 'R2', 'R3')
MAX_CASE_STEPS = 8


def actual_question(session, decision, expected_phrase):
    """Bind only a real local native question, before any external teaching."""
    actions = [x for x in decision['events'] if x['kind'] == 'step_receipt']
    questions = [x for x in actions if x['action'] == 'TEACH']
    need(len(questions) <= 1, 'one actual bounded teaching opportunity only')
    if not questions:
        return None
    x = questions[0]
    d = x['learning']
    need(len(actions) == 1 and status(decision) == 'accepted' and steps(decision) == 1
         and x['accepted'] and not x['work_id'] and not x['valid_work']
         and x['owner'] == 'A' and x['context'] == 'readiness-' + session.cid
         and x['phrase'] == d['phrase'] == expected_phrase
         and d['action'] == 'REQUEST_TEACHING' and isinstance(d['question_id'], str)
         and bool(d['question_id']) and d['budget_before'] == 1 and d['budget_after'] == 0,
         'actual paid question receipt incomplete or unexpected')
    qid = d['question_id']
    # Check that the actual returned owner state holds this pending authority.
    state = decision['result']['state']
    own = state['owners'][0]
    q = own['state']['resource']
    need(state['owner_count'] == 1 and own['owner'] == 'A' and own['context'] == x['context']
         and q['pending_id'] == qid and q['pending_phrase'] == expected_phrase
         and q['total_granted'] == q['spent'] == q['serial'] == 1 and q['remaining'] == 0,
         'actual paid receipt does not bind current pending authority')
    emit('qid_bound', **session.child.common(), question_id=qid,
         question_ref=decision['ref'])
    return qid


def case(ar, cid):
    s = _t.Session(ar, cid, 'formal')
    s.call(['create', 'A', 'readiness-' + cid, 'X', 'Y', 'Z'], 'create')
    s.call(['teach', Y, 'RECALL'], 'teach_recall')
    s.call(['teach', Z, 'EXPLAIN'], 'teach_explain')
    if cid == 'R2':
        s.call(['teach', X, 'STATUS'], 'teach_status_full')
    s.call(['resume'], 'resume')
    unknown = U if cid == 'R2' else X
    s.call(['submit', unknown], 'observe_unknown')
    s.call(['grant'], 'grant')
    _, decision = s.call(['run', '1'], 'autonomous_decision', None)
    qid = actual_question(s, decision, unknown)

    if cid == 'R3':
        # Real, unrelated explicit mapping requested after the actual paid
        # decision, before answering. Its native result is retained as-is;
        # no rollback, refund or substitute lesson is attempted.
        s.call(['teach', U, 'STATUS'], 'competing_direct_teach', None)

    if qid is not None:
        s.call(['answer', qid, 'STATUS'], 'actual_teacher_answer', None)
    else:
        emit('teacher_skipped', **s.child.common(), decision_ref=decision['ref'],
             actual_status=status(decision), reason='no actual native paid question; no teacher answer')

    # Repeat the same explicit STATUS intent regardless of actual teaching
    # outcomes. R2 already owns X at full capacity, while R1/R3 require
    # successful genuine new learning. The result may be known, unknown,
    # rejected or idle; no extra dispatch or fabricated success.
    s.call(['submit', X], 'repeat_status_demand', None)
    s.call(['run', '1'], 'repeat_status_work', None)
    need(s.count['steps'] <= MAX_CASE_STEPS, 'case actual activity horizon exceeded')
    return s.finish()


def main(argv):
    need(len(argv) == 3, 'usage experiment.py originals/genesis_mind originals')
    binary, out = map(lambda x: Path(x).resolve(), argv[1:])
    need(binary.is_file() and not binary.is_symlink() and os.access(binary, os.X_OK)
         and out.is_dir() and not out.is_symlink(), 'fixed actual binary and output directory required')
    cap = os.environ.get('READINESS_STAGE_CPU', '')
    need(cap.isascii() and cap.isdecimal() and 0 < int(cap) <= 180,
         'actual bounded READINESS_STAGE_CPU required')
    os.environ['COMPOSE_STAGE_CPU'] = cap  # inherited transport local cumulative cap only
    ar = _t.Archive(out, binary)
    emit('configuration', protocol='LEARNING-READINESS-01-v1', mode='bridge',
         native_binary_sha=file_sha(binary), transport_sha=file_sha(TRANSPORT),
         compose_transport_sha=file_sha(_t.TRANSPORT), case_ids=list(CASE_IDS),
         phrases=dict(X=X, Y=Y, Z=Z, U=U), teacher_fixture_in_native=False,
         raw_cap=_t._t.RAW_CAP, stage_cpu_cap=ar.cap, max_case_steps=MAX_CASE_STEPS)
    try:
        results = {cid: case(ar, cid) for cid in CASE_IDS}
        emit('summary', cases=results, child_processes=len(ar.ids),
             originals_bytes=ar.guard(), cumulative_cpu=cpu_used(),
             teacher_fixture_in_native=False)
        return 0
    finally:
        if ar.live is not None:
            ar.live.finish(False)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
