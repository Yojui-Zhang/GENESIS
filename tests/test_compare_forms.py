import pytest

from scripts.compare_forms import compare


def test_paired_rejections_and_prompt_mismatch():
    row = dict(id="x", prompt="chair", label="chair", split="known", wording="en", seed=42,
               steps=16, iterations=0, guidance=1.5, offset=0, valid=True, watertight=True,
               nonmanifold_vertices=0, intersection_pairs=0, one_body=True, clip_top1=True, clip_top3=True)
    rejected = dict(row, rejected="empty", valid=False)
    base = ({}, {}, [row])
    result = compare(base, ({}, {}, [rejected]))["groups"]["all"]
    assert result["n"] == 1
    assert result["clean"] == result["one_body"] == result["clip_top1"] == [1, 0]
    assert result["clip_top1_paired"]["losses"] == 1
    with pytest.raises(ValueError, match="unpaired"):
        compare(base, ({}, {}, [dict(row, prompt="table")]))
    with pytest.raises(ValueError, match="unpaired"):
        compare(base, ({"slope_offset": True}, {}, [row]))
