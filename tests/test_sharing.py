import pytest
import torch
from onnx import TensorProto, helper

from scripts.audit_sharing import partition, storage_counts
from scripts.study_conditioning import check_partition


def test_shared_storage_is_not_necessarily_tied():
    x = torch.zeros(8)
    result = storage_counts({"a": {"left": x[:4], "right": x[4:]},
                             "b": {"tie": x[:4].view(2, 2), "copy": x[:4].clone()}})
    assert result["allocations"] == 2
    assert result["aliases"] == [("a.left", "b.tie")]
    assert result["unique"] == 12
    assert result["groups"]["b"]["logical"] == 8
    assert result["groups"]["b"]["modules"] == {"copy": 4}


def test_ambiguous_storage_rejected():
    x = torch.zeros(8)
    with pytest.raises(ValueError, match="overlap"):
        storage_counts({"a": {"first": x[:5], "second": x[4:]}})
    with pytest.raises(ValueError, match="view"):
        storage_counts({"a": {"strided": x[::2]}})


def test_split_counts_distinct_conditions():
    rows = [{"split": split, "label": label} for split, label in
            [("train", 1), ("train", 1), ("train", 2), ("val", 1), ("test", 3)]]
    result = partition(rows, lambda r: r["label"])
    assert result["rows"]["train"] == 3
    assert result["distinct"]["train"] == 2
    assert result["overlap"] == {"test/train": 0, "test/val": 0, "train/val": 1}


def test_initializer_partition():
    def model(**params):
        weights = [helper.make_tensor(k, TensorProto.FLOAT, [1], [v]) for k, v in params.items()]
        return helper.make_model(helper.make_graph([], "weights", [], [], initializer=weights))

    original = model(a=1, b=2)
    a, b = model(a=1), model(b=2)
    check_partition(original, [b, a])
    with pytest.raises(ValueError, match="duplicated"):
        check_partition(original, [original, a])
    for parts in ([a], [a, model(b=3)]):
        with pytest.raises(ValueError, match="lost or altered"):
            check_partition(original, parts)
