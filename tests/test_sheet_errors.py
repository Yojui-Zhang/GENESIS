"""Offline GXL1 attribution with known ground truth, independent of native weights."""
import numpy as np

from genesis_lite.gre.layers.directed import DirectedEdges
from genesis_lite.gre.layers.face_links import SHIFT, SurfaceTopology
from scripts.audit_sheet_errors import arc_flags, compare_arcs, face_exposure


def four_hits(mate):
    # Same edge, four ordered events. Normals alternate at hits 0 and 1.
    data = DirectedEdges(8, np.array([[2, 2, 2, 0]]), np.array([0, 4]),
                         np.array([.1, .3, .5, .8]), np.array([[1., 0, 0], [-1., 0, 0],
                                                              [.6, .8, 0], [-.6, .8, 0]]))
    face = 3*((2*8+2)*8+2)+2
    return SurfaceTopology(data, np.full(4, face), np.arange(4), np.array(mate))


def test_false_closure_is_not_a_missing_link():
    top = four_hits([-1, -1, 3, 2])
    counts = compare_arcs(top, np.array([1, 0, 3, 2]), np.array([True]))
    assert counts["fn"] == 0 and counts["fp"] == counts["fp_multi"] == counts["fp_exposed"] == 1
    assert counts["truth_unused"] == 2 and counts["truth_pieces"] == 1
    assert counts["pieces"] == 2 and counts["fp_between_truth"] == 1


def test_omission_of_isolated_hit_does_not_count_as_visible_cut():
    top = four_hits([1, 0, 3, 2])
    counts = compare_arcs(top, np.array([-1, -1, 3, 2]), np.array([False]))
    assert counts["fn"] == counts["fn_isolated"] == counts["fn_blocked"] == counts["fn_strict"] == 1
    assert counts["cut"] == counts["fp"] == counts["fn_exposed"] == 0


def test_pair_swap_counts_both_sides_and_classifies_crossing():
    top = four_hits([2, 3, 0, 1])
    counts = compare_arcs(top, np.array([1, 0, 3, 2]), np.array([False]))
    assert counts["cut"] == counts["fn"] == counts["fp"] == 2
    assert counts["cut_orientation"] == counts["cut_crossing"] == 2
    assert counts["cut_legal"] == 0
    _, nested = arc_flags(four_hits([3, 2, 1, 0]))
    assert nested["legal"].all() and not nested["crossing"].any()


def test_exposure_is_local_to_overlapping_face_boxes():
    v = np.array([[2.1, 2.1, 1.7], [2.2, 2.9, 2.3], [2.7, 2.1, 2.2],
                  [2.2, 2.1, 1.9], [2.7, 2.6, 2.1], [2.1, 2.9, 2.3]])
    f = np.arange(6).reshape(2, 3)
    grid = (v+SHIFT)/3.5-1
    faces = four_hits([-1]*4).face[0]+np.array([0, 3, 24, 192])
    assert face_exposure(faces, 8, grid, f, np.array([[0, 1]])).tolist() == [True, False, False, False]
    assert not face_exposure(faces, 8, grid, f, []).any()


def test_open_boundary_scores_segments_in_meters_and_handles_empty_loops():
    import trimesh
    from genesis_lite.gre.layers.metrics import open_boundary_metrics

    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
    original = trimesh.Trimesh(v, [[0, 1, 2]], process=False)
    refined = trimesh.Trimesh(np.vstack([v, [.5, 0, 0]]), [[0, 3, 2], [3, 1, 2]], process=False)
    dist = np.array([.5, 1., 3., 6.])
    exact = open_boundary_metrics(original, refined, dist, dist)
    assert exact["boundary_f5"] == 1 and exact["precision5"] == exact["recall5"] == .75
    assert exact["f1"] == .5
    refined.apply_translation([0, 0, .0051])
    assert open_boundary_metrics(original, refined, dist, dist)["boundary_f5"] == 0
    solid = trimesh.creation.box()
    assert open_boundary_metrics(original, solid, dist, dist)["boundary_f5"] == 0
    assert open_boundary_metrics(solid, solid, dist, dist)["boundary_f5"] is None


def test_bridge_bound_preserves_independent_sheets_and_checks_occupied_ends():
    def bound(mate, prediction):
        return compare_arcs(four_hits(mate), np.array(prediction), np.array([False]))

    separate = bound([3, 2, 1, 0], [3, 2, 1, 0])
    assert separate["visible_floor"] == 2 and separate["bridge_candidates"] == 0
    assert bound([3, 2, 1, 0], [1, 0, 3, 2])["bridge_occupied"] == 2
    top = four_hits([2, -1, 0, -1])
    top.edges.normal[2, 0] *= -1
    row = compare_arcs(top, np.array([-1, 3, -1, 1]), np.array([False]))
    assert row["bridge_crossing"] == 1 and row["bridge_accepted"] == 0


def test_bridge_upper_bound_includes_isolated_intermediate_hits():
    top = four_hits([3, -1, -1, 0])
    # Two visible edges 0-1 and 2-3, joined via isolated hit 4 on two faces.
    data = DirectedEdges(8, top.edges.edges, np.array([0, 5]),
                         np.array([.1, .3, .5, .8, .9]),
                         np.vstack([top.edges.normal, [-.6, -.8, 0]]))
    face = top.face[0]
    chain = SurfaceTopology(data, np.array([face]*4 + [face+3]*2 + [face+6]*2),
                            np.array([0, 1, 2, 3, 0, 4, 2, 4]),
                            np.array([1, 0, 3, 2, 4, 0, 4, 2]))
    row = compare_arcs(chain, np.array([1, 0, 3, 2, -1, -1, -1, -1]), np.zeros(3, bool))
    assert row["bridge_blocked"] == 1 and row["visible_floor"] == 2
    data.normal[4] = [-.6, .8, 0]
    row = compare_arcs(chain, np.array([1, 0, 3, 2, -1, -1, -1, -1]), np.zeros(3, bool))
    assert row["pieces"] == 2 and row["visible_floor"] == 1
    assert row["bridge_accepted"] == 2


def test_rewire_locks_and_no_false_component_gain():
    from scripts.audit_sheet_errors import graph
    from scripts.audit_sheet_rewire import candidates, outcome, proposals
    truth = four_hits([3, 2, 1, 0])
    labels, sizes = graph(truth.hit, np.array([1, 0, 3, 2]), 4)
    key = int(truth.face[0])
    assert candidates(truth, labels) == [key]
    assert candidates(truth, labels, locked=[key]) == []
    assert outcome(truth, truth.mate, labels, sizes) == dict(split=2, lost=0, pieces=2)
    assert outcome(truth, np.array([3, -1, -1, 0]), labels, sizes) == dict(split=2, lost=2, pieces=1)
    assert candidates(truth, graph(truth.hit, truth.mate, 4)[0]) == []
    assert candidates(four_hits([2, 3, 0, 1]), labels) == []
    assert list(proposals([1, 2])) == [(1,), (2,), (1, 2)]
    assert len(list(proposals([1, 2, 3]))) == 7


def test_atomic_swap_removes_crossings_and_preserves_nested_links():
    from scripts.audit_sheet_rewire import swap, swap_options
    top = four_hits([3, 2, 1, 0])
    order = top.edges.fraction
    assert swap_options(top, np.arange(4), locked=top.face) == []
    assert swap_options(top, np.arange(4)) == [0, 1]
    original = np.array([1, 0, 3, 2])
    assert swap(top, original, order, [0]).tolist() == [3, -1, -1, 0]
    assert swap(top, original, order, [0, 1]).tolist() == [3, 2, 1, 0]
    assert swap(top, np.array([-1, 2, 1, -1]), order, [0]).tolist() == [3, 2, 1, 0]
    crossing = four_hits([2, 3, 0, 1])
    assert swap(crossing, original, order, [0, 1]) is None
    assert swap(crossing, np.array([-1, 3, -1, 1]), order, [0]).tolist() == [2, -1, 0, -1]
    assert original.tolist() == [1, 0, 3, 2]
