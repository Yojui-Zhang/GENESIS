"""Offline C4. Aggregate one private episode at a time along the repeat axis."""
import torch


def aggregate(readings):
    """Batches of four reads of four historical cues and a current cue."""
    if (readings.ndim != 4 or readings.shape[1:] != (4, 5, 16)
            or readings.dtype != torch.float32 or not torch.isfinite(readings).all()):
        raise ValueError("expected finite FP32 repeated observations")
    variance, mean = torch.var_mean(readings, dim=1, unbiased=True)
    # The synthetic cue variance is one. No channel mask or group label enters.
    gain = torch.rsqrt(1 + variance.mean(dim=1, keepdim=True))
    return {"first": readings[:, 0], "mean": mean, "scaled": mean * gain}


def corroborate(values, roots):
    """Offline C5: one vote per trusted dependency root. Zero means abstain."""
    if values.ndim != 2 or values.shape[1] != 4 or values.dtype != torch.float32:
        raise ValueError("expected four binary FP32 observations per row")
    if roots is None:
        return torch.zeros_like(values[:, 0])
    if roots.shape != values.shape or roots.dtype != torch.int64:
        raise ValueError("expected matching integer dependency roots")
    same = roots[:, :, None] == roots[:, None, :]
    disagreement = values[:, :, None] != values[:, None, :]
    valid = ((values.abs() == 1) & (roots > 0)).all(1)
    valid &= ~(same & disagreement).any(dim=(1, 2))
    first = ~same.tril(-1).any(2)
    positive = (first & (values > 0)).sum(1) >= 3
    negative = (first & (values < 0)).sum(1) >= 3
    return torch.where(valid, positive.float()-negative.float(), 0.)
