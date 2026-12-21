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
