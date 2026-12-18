import pytest

from scripts.summarize_wear import summarize


def test_contact_and_rejection_stay_in_denominator():
    def valid(f, mm):
        return dict(status="PASS", volume=True, f10=f, original_surface_pairs=0, mean_mm=mm)
    a, b = valid(.9, 2.), valid(.85, 3.)
    c = dict(valid(1., 1.), original_surface_pairs=1)
    d = dict(status="REJECTED", f10=0.)
    rows = [dict(id=str(i), category="x", observations="view", source="test", cropped_vertices=0,
                 methods={"candidate": x, "control": b}) for i, x in enumerate((a, c, d))]
    data = dict(format="wear-mesh-eval-v1", subjects=["0", "1", "2"], original=True, cases=rows,
                variants=["candidate", "control"], summary={"candidate": {}, "control": {}})
    out = summarize(data, "candidate")
    result = out["summary"]["candidate"]
    assert result["passes_both"] == 1 and result["distance_n"] == 2
    assert result["pass_f10"] == pytest.approx(.3)
    delta = out["delta_vs"]["control"]
    assert delta["mean_mm"]["n"] == 2 and delta["f10"]["n"] == 3
    assert delta["pass_f10"]["mean"] == pytest.approx(-.55)
    with pytest.raises(ValueError, match="incomplete"):
        summarize(dict(data, subjects=["0", "1"]), "candidate")
    with pytest.raises(ValueError, match="incomplete"):
        summarize(dict(data, original=False), "candidate")
