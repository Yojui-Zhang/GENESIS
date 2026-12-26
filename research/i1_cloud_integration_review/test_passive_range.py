"""Prospective checks on synthetic snapshots only; no trajectory."""
import math
import unittest
from genesis_lite.world.autonomy import AgentState, decide
from genesis_lite.world.contracts import Definition, Object, Part, World
from passive_range import RangeView, inspect_range


def snapshot(*positions, yaw=0., primitive='box'):
    box = Definition(parts=[Part(id='box', primitive='box', half=(.1, .1, .1))])
    blocker = Definition(parts=[Part(id='blocker', primitive=primitive, half=(.1, .1, .1))])
    actor = Object(id='actor', kind='box', position=(0., 0., 1.), rotation=(0., 0., yaw),
                   agent=AgentState(mode='seek', waypoints=[(3., 0., 1.)]))
    objects = [actor] + [Object(id=f'other{i}', kind='blocker', position=p, dynamic=False)
                         for i, p in enumerate(positions)]
    return World(definitions={'box': box, 'blocker': blocker}, objects=objects)


def legacy_preview(world):
    # Existing preview's neighbor input and decide call; detached local state.
    # Never execute its proposed motion.
    actor = world.objects[0]
    state = actor.agent.model_copy(deep=True)
    decide(state, actor.position, 0., actor.emotion, [o.position for o in world.objects[1:]])
    return state.intent, state.memory


class PassiveRangeChecks(unittest.TestCase):
    def test_off_beam_same_visible_world(self):
        empty = snapshot()
        overhead = snapshot((.3, 0., 101.))
        self.assertEqual(inspect_range(empty, 'actor'), RangeView('NO_RETURN'))
        self.assertEqual(inspect_range(overhead, 'actor'), inspect_range(empty, 'actor'))
        self.assertEqual(legacy_preview(empty), ('move', ()))
        self.assertEqual(legacy_preview(overhead), ('avoid', ('nearby obstacle',)))

    def test_first_hit_and_occluded(self):
        visible = snapshot((.3, 0., 1.))
        occluded = snapshot((.3, 0., 1.), (.7, 0., 1.))
        hit = inspect_range(visible, 'actor')
        self.assertEqual(hit.status, 'HIT')
        self.assertAlmostEqual(hit.distance_m, .2, places=9)
        self.assertEqual(inspect_range(occluded, 'actor'), hit)
        self.assertEqual(inspect_range(snapshot((2., 0., 1.)), 'actor'), RangeView('NO_RETURN'))

    def test_body_frame_and_purity(self):
        world = snapshot((0., .3, 1.), yaw=math.pi / 2)
        before = world.model_dump_json()
        result = inspect_range(world, 'actor')
        self.assertEqual(result.status, 'HIT')
        self.assertAlmostEqual(result.distance_m, .2, places=9)
        self.assertEqual(inspect_range(world, 'actor'), result)
        self.assertEqual(world.model_dump_json(), before)

    def test_unknown(self):
        self.assertEqual(inspect_range(snapshot((.3, 0., 1.), primitive='ellipsoid'), 'actor'), RangeView('UNKNOWN'))
        self.assertEqual(inspect_range(snapshot((.05, 0., 1.)), 'actor'), RangeView('UNKNOWN'))
        self.assertEqual(inspect_range(snapshot(), 'missing'), RangeView('UNKNOWN'))
        self.assertEqual(inspect_range(snapshot(*[(i + 1., 0., 1.) for i in range(8)]), 'actor'), RangeView('UNKNOWN'))
