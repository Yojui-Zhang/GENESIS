"""Compare a saved adapter against its own base on held-out semantic labels."""
from pathlib import Path
import json
import sys
from genesis_lite.config import Settings
from genesis_lite.language import LanguageModel
from genesis_lite.planning import Plan
from genesis_lite.training import jsonl
from genesis_lite.world.contracts import World


def main(run: Path):
    settings = Settings.model_validate_json(Path("configs/train_cuda.json").read_text())
    rows = jsonl(run / "test.jsonl")
    if not rows or any(row["split"] != "test" for row in rows):
        raise ValueError("expected held-out test rows")
    lm = LanguageModel(Path("models/qwen3-0.6b"),settings,adapter=run/"adapter")
    def score():
        pairs = [lm.nll(r["prompt"],World.model_validate(r["world"]),settings.object_budget,
                        Plan.model_validate(r["expected"])) for r in rows]
        return sum(x for x,_ in pairs)/sum(n for _,n in pairs)
    with lm.model.disable_adapter():
        base = score()
    result = dict(rows=len(rows),base_nll=base,adapter_nll=score())
    print(json.dumps(result,allow_nan=False),flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
