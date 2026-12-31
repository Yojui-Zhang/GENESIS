#!/usr/bin/env python3
"""STATE-CONTINUITY-01: fixed actual ordinary bridge save/reopen intents.

Both phases use the same case sequence. Continue only from an actual
accepted save and a genuine fresh process open; never fabricate a file,
question, receipt, owner, resource, historical event or operation.
"""
from pathlib import Path
import importlib.util
import os
import shutil
import sys

TRANSPORT = Path(__file__).resolve().parent.parent / 'bridge_02' / 'experiment.py'
_spec = importlib.util.spec_from_file_location('continuity_preserved_bridge_transport', TRANSPORT)
_t = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_t)
_t._t.RAW_CAP = 32 * 1024 * 1024
need, emit, file_sha, cpu_used = _t.need, _t.emit, _t.file_sha, _t.cpu_used
status, steps = _t.status, _t.steps
X = '顯示我的目前狀態'
Y = '回想我的實際學習紀錄'
Z = '說明我現在的實際理由'
U = '這個問題尚未學會'
CASES = ('S1', 'S2', 'S3', 'S4')
MAX_CASE_STEPS = 8
NAME = 'mind.bridge'


def actual_question(s, decision, phrase):
    """Only a genuine accepted native paid request authorizes an answer."""
    actions = [x for x in decision['events'] if x['kind'] == 'step_receipt']
    questions = [x for x in actions if x['action'] == 'TEACH']
    need(len(questions) <= 1, 'at most one actual paid opportunity')
    if not questions:
        return None
    x = questions[0]
    d = x['learning']
    state = decision['result']['state']
    o = state['owners'][0]
    q = o['state']['resource']
    need(len(actions) == 1 and status(decision) == 'accepted' and steps(decision) == 1
         and x['accepted'] and not x['work_id'] and not x['valid_work']
         and state['owner_count'] == 1 and o['owner'] == x['owner'] == 'A'
         and o['context'] == x['context'] and x['phrase'] == d['phrase'] == phrase
         and d['action'] == 'REQUEST_TEACHING' and isinstance(d['question_id'], str)
         and d['question_id'] and d['budget_before'] == 1 and d['budget_after'] == 0
         and q['pending_id'] == d['question_id'] and q['pending_phrase'] == phrase
         and q['total_granted'] == q['spent'] == q['serial'] == 1 and q['remaining'] == 0,
         'actual paid receipt not bound to current pending authority')
    emit('qid_bound', **s.child.common(), question_id=d['question_id'],
         question_ref=decision['ref'])
    return d['question_id']


def skip_teacher(s, decision, why):
    emit('teacher_skipped', **s.child.common(), decision_ref=decision['ref'],
         actual_status=status(decision), reason=why)


def finish_null(s, terminal):
    """A truthful rejected open in a blank process has no owner to inspect."""
    need(terminal['result']['state'] is None, 'rejected open unexpectedly installed owner')
    ex = s.close()
    report = dict(s.count)
    emit('case_end', case_id=s.cid, scope=s.scope, command_refs=s.refs,
         terminal_ref=terminal['ref'], exit_ref=ex, **report)
    return report


def finish_owner(s):
    need(s.count['steps'] <= MAX_CASE_STEPS, 'case actual step budget exceeded')
    return s.finish()


def boundary(s):
    """Pause and attempt save; only actual success earns a fresh reopen."""
    _, paused = s.call(['pause', 'continuity-' + s.cid + '-paused'], 'boundary_pause')
    _, saved = s.call(['save', NAME], 'boundary_save', None)
    checkpoint = (_t.archive_checkpoint(s.child, NAME, s.cid + '-boundary')
                  if status(saved) == 'accepted' else _t.cp_meta(s.child, NAME))
    emit('save_outcome', **s.child.common(), status=status(saved),
         pause_ref=paused['ref'], save_ref=saved['ref'], checkpoint=checkpoint)
    if status(saved) != 'accepted':
        return False, False, checkpoint, finish_owner(s)

    old_pid = s.child.pid
    exit_ref = s.close()
    s.fresh()
    _, opened = s.call(['open', NAME, 'A', 'continuity-' + s.cid + '-fresh'],
                       'boundary_open', None)
    current = _t.cp_meta(s.child, NAME)
    need(current['exists'] and current['sha256'] == checkpoint['sha256']
         and current['bytes'] == checkpoint['bytes'],
         'actual open must leave the exact saved file unchanged')
    emit('restart', **s.child.common(), old_pid=old_pid, new_pid=s.child.pid,
         exit_ref=exit_ref, open_ref=opened['ref'], before_checkpoint=checkpoint,
         after_checkpoint=current, status=status(opened))
    if status(opened) != 'accepted':
        return True, False, checkpoint, finish_null(s, opened)
    return True, True, checkpoint, None


def case(ar, cid):
    s = _t.Session(ar, cid, 'formal')
    epoch = 'continuity-' + cid + '-origin'
    s.call(['create', 'A', epoch, 'X', 'Y', 'Z'], 'create')
    if cid in ('S1', 'S2'):
        s.call(['teach', Y, 'RECALL'], 'teach_recall')
        s.call(['teach', Z, 'EXPLAIN'], 'teach_explain')
    if cid in ('S2', 'S3', 'S4'):
        s.call(['teach', X, 'STATUS'], 'teach_status')
    s.call(['resume'], 'resume')
    old_qid = None
    decision = None
    if cid != 'S1':
        s.call(['submit', U], 'observe_unknown')
    s.call(['grant'], 'grant')
    if cid != 'S1':
        _, decision = s.call(['run', '1'], 'autonomous_decision', None)
        old_qid = actual_question(s, decision, U)
        if cid == 'S3':
            if old_qid:
                s.call(['decline', old_qid], 'actual_decline', None)
            else:
                skip_teacher(s, decision, 'no actual pending question; no fabricated decline')
        # S2 must idle at full capacity; if an unexpected actual TEACH occurs
        # preserve it (including real expiry), never invent a lawful answer.
        # S4 deliberately leaves the actual pending request for normal pause.
    saved, restored, cp, report = boundary(s)
    if not restored:
        return dict(saved=saved, restored=restored, checkpoint=cp, report=report)

    if cid == 'S1':
        s.call(['resume'], 'resume_after_open')
        s.call(['submit', X], 'observe_status_unknown', None)
        _, ask = s.call(['run', '1'], 'postopen_ask', None)
        qid = actual_question(s, ask, X)
        if qid:
            s.call(['answer', qid, 'STATUS'], 'actual_teacher_answer', None)
        else:
            skip_teacher(s, ask, 'no actual paid question; no fabricated answer')
        s.call(['submit', X], 'repeat_status_demand', None)
        s.call(['run', '1'], 'repeat_status_work', None)
        s.call(['grant'], 'second_grant', None)
    elif cid in ('S2', 'S3'):
        s.call(['resume'], 'resume_after_open')
        if cid == 'S3':
            s.call(['submit', U], 'repeat_unknown', None)
        s.call(['run', '1'], 'repeat_unknown_decision', None)
        # S2 reconsiders its retained original observation without adding a
        # new demand; S3 explicitly repeats the previously declined one.
        # No teaching response is supplied for the same unresolved/full or
        # genuinely declined prior need. An unexpected request is evidence.
        s.call(['submit', X], 'repeat_status_demand', None)
        s.call(['run', '1'], 'repeat_status_work', None)
        if cid == 'S2':
            s.call(['grant'], 'second_grant', None)
    else:
        # The prior actual pending qid was expired by the normal pause.
        # Reopen remains paused; no new work or retrospective dispatch.
        if old_qid:
            s.call(['answer', old_qid, 'STATUS'], 'expired_qid_answer', None)
        else:
            skip_teacher(s, decision, 'no actual old qid existed to test expiry')
        s.call(['grant'], 'second_grant', None)
    return dict(saved=saved, restored=restored, checkpoint=cp, report=finish_owner(s))


def corruption_control(ar, s1):
    """One genuine saved-state semantic copy, then a fresh normal refusal."""
    s = _t.Session(ar, 'C1', 'control', True)
    cp = s1['checkpoint']
    original = ar.out / cp['path']
    need(original.is_file() and not original.is_symlink()
         and original.stat().st_size == cp['bytes'] and file_sha(original) == cp['sha256'],
         'actual original S1 checkpoint required for isolated copy')
    working = s.child.cwd / 'source.bridge'
    with original.open('rb') as src, working.open('xb') as dst:
        shutil.copyfileobj(src, dst)
    copied = _t.cp_meta(s.child, 'source.bridge')
    need(copied['sha256'] == cp['sha256'] and copied['bytes'] == cp['bytes'],
         'isolated genuine input copy must be exact')
    ar.guard()
    emit('mutation_source', **s.child.common(), original=cp, source=copied)
    _, m = s.call(['test_negative_resource', 'source.bridge', 'bad.bridge'],
                  'actual_resource_mismatch_copy', None)
    after_source = _t.cp_meta(s.child, 'source.bridge')
    dst = (_t.archive_checkpoint(s.child, 'bad.bridge', 'C1-bad')
           if status(m) == 'accepted' else _t.cp_meta(s.child, 'bad.bridge'))
    need(after_source == copied and file_sha(original) == cp['sha256'],
         'original and isolated source remain immutable')
    emit('mutation_capture', **s.child.common(), mutation_ref=m['ref'], original=cp,
         source=copied, source_after=after_source, destination=dst)
    if status(m) != 'accepted':
        return finish_null(s, m)
    old_pid = s.child.pid
    exit_ref = s.close()
    s.fresh()
    _, opened = s.call(['open', 'bad.bridge', 'A', 'continuity-C1-bad'],
                       'resource_mismatch_open', None)
    mutated_after = _t.cp_meta(s.child, 'bad.bridge')
    source_after_open = _t.cp_meta(s.child, 'source.bridge')
    need(mutated_after['sha256'] == dst['sha256'] and source_after_open == copied
         and file_sha(original) == cp['sha256'],
         'negative open preserves exact original and negative bytes')
    emit('negative_open', **s.child.common(), old_pid=old_pid, new_pid=s.child.pid,
         exit_ref=exit_ref, open_ref=opened['ref'], original=cp, source=copied,
         source_after=source_after_open, mutated=dst, mutated_after=mutated_after,
         status=status(opened))
    # An accepted corrupted open is itself a failure, not permission to
    # resume or inspect new activity. Preserve and close it without work.
    if opened['result']['state'] is not None:
        ex = s.close()
        report = dict(s.count)
        emit('case_end', case_id=s.cid, scope=s.scope, command_refs=s.refs,
             terminal_ref=opened['ref'], exit_ref=ex, **report)
        return report
    return finish_null(s, opened)


def main(argv):
    need(len(argv) == 4 and argv[3] in ('B0', 'B2'),
         'usage experiment.py BINARY OUT B0|B2')
    binary, out = map(lambda x: Path(x).resolve(), argv[1:3])
    phase = argv[3]
    need(binary.is_file() and not binary.is_symlink() and os.access(binary, os.X_OK)
         and out.is_dir() and not out.is_symlink(), 'fixed actual binary and output directory required')
    cap = os.environ.get('CONTINUITY_STAGE_CPU', '')
    need(cap.isascii() and cap.isdecimal() and 0 < int(cap) <= 180,
         'actual bounded CONTINUITY_STAGE_CPU required')
    os.environ['COMPOSE_STAGE_CPU'] = cap
    ar = _t.Archive(out, binary)
    emit('configuration', protocol='STATE-CONTINUITY-01-v1', mode='bridge', phase=phase,
         native_binary_sha=file_sha(binary), transport_sha=file_sha(TRANSPORT),
         compose_transport_sha=file_sha(_t.TRANSPORT), case_ids=list(CASES),
         phrases=dict(X=X, Y=Y, Z=Z, U=U), teacher_fixture_in_native=False,
         raw_cap=_t._t.RAW_CAP, checkpoint_cap=_t.CHECKPOINT_CAP,
         stage_cpu_cap=ar.cap, max_case_steps=MAX_CASE_STEPS)
    try:
        results = {cid: case(ar, cid) for cid in CASES}
        saved_count = sum(x['saved'] for x in results.values())
        restored_count = sum(x['restored'] for x in results.values())
        negative = (corruption_control(ar, results['S1'])
                    if phase == 'B2' and restored_count == len(CASES) else None)
        emit('summary', phase=phase, cases=results, saved_count=saved_count,
             restored_count=restored_count, negative_control=negative,
             child_processes=len(ar.ids), originals_bytes=ar.guard(),
             cumulative_cpu=cpu_used(), teacher_fixture_in_native=False)
        return 0
    finally:
        if ar.live is not None:
            ar.live.finish(False)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
