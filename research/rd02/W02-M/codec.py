"""W02-M pure preproject check of the sole admitted world cut; no actor or solver."""
import json
import math

CAP = 16 * 1024
SCHEMA = 'W02-M-world-v1'


def need(ok, code):
    if not ok:
        raise ValueError(code)


def keys(v, names, code):
    need(type(v) is dict and set(v) == set(names.split()), code)


def exact(v, e):
    """JSON equality without bool/int or int/float coercion."""
    if type(v) is not type(e):
        return False
    if type(e) is dict:
        return v.keys() == e.keys() and all(exact(v[k], x) for k, x in e.items())
    if type(e) is list:
        return len(v) == len(e) and all(exact(x, y) for x, y in zip(v, e, strict=True))
    return v == e


def safe_tree(v, depth=0):
    need(depth <= 24, 'depth')
    t = type(v)
    if t is dict:
        need(len(v) <= 64 and all(type(k) is str and len(k) <= 128 for k in v), 'keys')
        for x in v.values():
            safe_tree(x, depth + 1)
    elif t is list:
        need(len(v) <= 64, 'width')
        for x in v:
            safe_tree(x, depth + 1)
    elif t is str:
        need(len(v) <= 1024, 'string')
    elif t is int:
        need(abs(v) <= 1 << 53, 'integer')
    elif t is float:
        need(math.isfinite(v), 'nonfinite')
    else:
        need(v is None or t is bool, 'type')


def canonical(v):
    return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def num(v, e):
    return type(v) in (int, float) and v == e


def vec(v, e, scale=1):
    return type(v) is list and len(v) == len(e) and all(type(a) in (int, float) and a * scale == b for a, b in zip(v, e, strict=True))


def check_own(v, i, tick, reserve, alive, pose, vel, stock, cmd, outcome):
    e = dict(id=i, tick=tick, reserve=reserve, alive=alive,
             pose=list(pose), velocity=list(vel), local_stock=list(stock), ray=None,
             previous=cmd, outcome=outcome, amount=0)
    need(exact(v, e), 'own_cut')


def check_ledger(l):
    keys(l, 'reserve body left right spent registry locked pending', 'ledger_schema')
    need(exact(l['registry'], [['A', 0, [], None], ['B', 0, [], 2], ['C', 1, ['A', 'B'], None]]), 'registry')
    need(exact(l['pending'], [['B', 'R', 4]]), 'pending_release')
    need(exact(l['reserve'], [2, 0, 3]) and exact(l['body'], [2, 0, 2]) and exact(l['locked'], [0, 1, 0]) and exact(l['left'], 0) and exact(l['right'], 1) and exact(l['spent'], 7), 'account')
    need(sum(l['reserve'] + l['body'] + l['locked']) + l['left'] + l['right'] + l['spent'] == 18, 'conservation')


def check_world(w, current, retired):
    keys(w, 'version definitions objects environment lights camera dt', 'world_schema')
    need(exact(w['version'], 2) and num(w['dt'], 1/32), 'world_clock')
    keys(w['definitions'], 'box', 'definitions')
    d = w['definitions']['box']
    keys(d, 'description joints parts emotion_motors', 'definition')
    need(d['description'] == '' and exact(d['joints'], []) and exact(d['emotion_motors'], {}), 'definition_scope')
    need(type(d['parts']) is list and len(d['parts']) == 1, 'parts')
    part = d['parts'][0]
    keys(part, 'id joint primitive offset rotation half mass material mesh sdf visible collision', 'part')
    need(part['id'] == 'body' and part['primitive'] == 'box' and part['visible'] is True and part['collision'] is True and vec(part['offset'], [0, 0, 0]) and vec(part['rotation'], [0, 0, 0]) and vec(part['half'], [8, 8, 8], 64) and num(part['mass'], 1) and all(part[k] is None for k in ('joint', 'material', 'mesh', 'sdf')), 'surface')
    env = w['environment']
    keys(env, 'sky ground ambient ground_enabled checker fog_density fog_color gravity hdri hdri_strength', 'environment')
    need(env['ground_enabled'] is False and vec(env['gravity'], [0, 0, 0]) and env['hdri'] is None, 'environment_scope')
    keys(w['camera'], 'eye target fov', 'camera')
    need(type(w['lights']) is list and len(w['lights']) == 1, 'lights')
    keys(w['lights'][0], 'id type vector color intensity', 'light')
    need(type(w['objects']) is list and len(w['objects']) == 3, 'objects')
    for o, i in zip(w['objects'], ('A', 'B', 'C'), strict=True):
        keys(o, 'id kind position rotation scale velocity angular_velocity mass dynamic restitution friction material part_materials motors emotion motion motion_start motion_loop drive_acceleration agent morph_weights', 'object_schema')
        p = retired[i] if i == 'B' else current[i]
        need(o['id'] == i and o['kind'] == 'box' and o['dynamic'] is (i != 'B'), 'object_identity')
        need(vec(o['position'], p['pose'], 64) and vec(o['velocity'], p['velocity'], 64), 'body_own_mismatch')
        need(vec(o['rotation'], [0, 0, 0]) and vec(o['angular_velocity'], [0, 0, 0]) and vec(o['scale'], [1, 1, 1]) and num(o['mass'], 1) and num(o['restitution'], 0) and num(o['drive_acceleration'], 64) and o['motion_loop'] is False, 'body_scope')
        need(all(exact(o[k], {}) for k in ('part_materials', 'motors', 'morph_weights')), 'body_parts')
        keys(o['material'], 'color color_lock prompt roughness metallic skin_scatter texture roughness_map metallic_map normal_map', 'material')
        need(all(o['material'][k] is None for k in ('texture', 'roughness_map', 'metallic_map', 'normal_map')), 'asset_scope')
        keys(o['emotion'], 'joy sadness anger fear surprise stress trust', 'emotion')
        need(all(num(x, 0) for x in o['emotion'].values()), 'emotion_scope')
        if i == 'B':
            need(o['agent'] is None and exact(o['motion'], []) and num(o['motion_start'], 1/32), 'marker')
        else:
            a = o['agent']
            keys(a, 'mode waypoints index speed arrival_radius interval next_decision desired energy drain_per_meter distance decisions memory memory_budget intent internal_fear', 'agent_shell')
            need(a['mode'] == a['intent'] == 'idle' and exact(a['memory'], []) and exact(a['waypoints'], []) and exact(a['index'], 0) and exact(a['decisions'], 0) and vec(a['desired'], [0, 0, 0]) and num(a['next_decision'], 0) and num(a['distance'], 0) and num(a['energy'], 1) and num(a['internal_fear'], 0), 'agent_scope')
            need(num(o['motion_start'], 2/32) and type(o['motion']) is list and len(o['motion']) == 1, 'motion')
            m = o['motion'][0]
            keys(m, 'time targets velocity', 'keyframe')
            need(num(m['time'], 0) and exact(m['targets'], {}) and vec(m['velocity'], [int(i == 'C'), 0, 0]), 'motion_scope')


def validate_snapshot(snapshot):
    """Check the exact cut; return the same JSON-native object; no restoration."""
    safe_tree(snapshot)
    need(0 < len(canonical(snapshot)) <= CAP, 'size')
    keys(snapshot, 'schema cut next settled pending_proposal last_ack active world ledger current retired', 'snapshot_schema')
    need(snapshot['schema'] == SCHEMA and exact(snapshot['cut'], 3) and exact(snapshot['next'], 4) and snapshot['settled'] is True and snapshot['pending_proposal'] is None, 'cut')
    need(exact(snapshot['last_ack'], {'A': 3, 'B': 2, 'C': 3}) and exact(snapshot['active'], ['A', 'C']), 'receipt_roster')
    check_ledger(snapshot['ledger'])
    cur, ret = snapshot['current'], snapshot['retired']
    keys(cur, 'A C', 'live_roster')
    keys(ret, 'B', 'retired_roster')
    check_own(cur['A'], 'A', 3, 2, True, (0,0,64), (0,0,0), (0,None), 'H', 'HELD')
    check_own(cur['C'], 'C', 3, 3, True, (13,0,84), (64,0,0), (None,None), 'MOVE+', 'MOVED')
    check_own(ret['B'], 'B', 2, 0, False, (22,0,64), (0,0,0), (None,None), 'H', 'EXPIRED')
    check_world(snapshot['world'], cur, ret)
    return snapshot
