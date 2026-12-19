"""Freeze the three independent G2 editor bundles for CPU inference. Never install over E0."""
import argparse
import json
from pathlib import Path
import tempfile

import onnx
import torch

from audit_bores import checked
from prepare_pairs import digest
from study_height import GeometryConfig, SpatialPrior
from study_sections import BASE, SEEDS, base, write
from study_span import SOURCE, section_model

HEIGHT_REPORT = "fdb6cc3b41cb170e62b2bdcd6eeb58eb9c77d82597fc16c8a398129e69bc1ddf"


def export(root, dest):
    frozen = json.loads(checked(root/"e2k/scores.json", BASE).read_bytes())
    sections = json.loads(checked(root/"e2l/scores.json", SOURCE).read_bytes())
    heights = json.loads(checked(root/"e2m/scores.json", HEIGHT_REPORT).read_bytes())
    if not all(s["advance"] for s in (frozen, sections, heights)) or heights["source"] != SOURCE:
        raise ValueError("unqualified section evidence")
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    manifest = dict(format="section-bundle-v1", opset=17, torch=str(torch.__version__),
                    reports=[BASE, SOURCE, HEIGHT_REPORT], flat_scale=frozen["calibration"]["scale"],
                    seeds=list(SEEDS), checkpoints={}, files={})
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/"bundle"
        stage.mkdir()
        for seed in SEEDS:
            ref = frozen["runs"][str(seed)]["calibrated"]
            local = sections["runs"][str(seed)]
            path = checked(root/"e2f"/f"delta-{seed}"/"prior.pt", ref["checkpoint"])
            payload = torch.load(path, map_location="cpu", weights_only=True)
            prior = SpatialPrior(GeometryConfig(**payload["config"]))
            prior.load_state_dict(payload["state"])
            _, fixed = base(root, seed, frozen)
            scaled = section_model(root, seed, local)
            manifest["checkpoints"][seed] = [ref["checkpoint"], ref["editor"]["checkpoint"],
                                            local["editor"]["checkpoint"]]
            for name, model in (("prior", prior), ("fixed", fixed), ("scaled", scaled)):
                file = stage/f"{name}-{seed}.onnx"
                sample = torch.zeros(1, 128) if name == "prior" else torch.zeros(576, 2)
                torch.onnx.export(model.eval(), sample, file, input_names=["features"],
                                  output_names=["prediction"], opset_version=17, dynamo=False)
                onnx.checker.check_model(str(file))
                manifest["files"][file.name] = digest(file)
        write(stage/"manifest.json", manifest)
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        stage.rename(dest)
    print(digest(dest/"manifest.json"), dest/"manifest.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    export(args.root, args.out)
