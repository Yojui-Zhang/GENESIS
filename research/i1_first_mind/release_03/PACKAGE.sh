#!/bin/bash
# Only called after the primary and all independent raw reviews approve.
# Publication never changes the immutable originals and never rebuilds/runs.
set -euo pipefail
export LC_ALL=C
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(cd -- "$here/../../.." && pwd -P)
[[ "${RELEASE03_PACKAGE_APPROVED:-}" == 1 ]]
[[ -f "$here/RESULT.md" && ! -L "$here/RESULT.md" && -f "$here/ORIGINALS_SHA256" ]]
(cd -- "$here" && sha256sum -c SOURCE_FREEZE_SHA256 >/dev/null && sha256sum -c ORIGINALS_SHA256 >/dev/null)
python3 -B - "$here/originals/grade.stdout" <<'PY'
import json,sys
from pathlib import Path
assert json.loads(Path(sys.argv[1]).read_text())['status']=='PASS'
PY
out="$here/preview/FirstMind-Preview-v0.3"
[[ ! -e "$out" && ! -L "$out" ]] && mkdir -p -- "$out/bin"
[[ -f "$here/originals/genesis_mind" && -x "$here/originals/genesis_mind" && ! -L "$here/originals/genesis_mind" ]]
# Exact native source closure only. No raw experiment/fixture/evaluator,
# no owner checkpoint, no credentials, no private path or source corpus.
sources=(
 research/i1_first_mind/individual.cpp research/i1_first_mind/individual.hpp research/i1_first_mind/checkpoint.cpp research/i1_first_mind/teaching.cpp
 research/i1_first_mind/nc18/curiosity.cpp research/i1_first_mind/nc19/autobio.cpp research/i1_first_mind/nc19/self_model.cpp research/i1_first_mind/nc20/activity.cpp
 research/i1_first_mind/nc31/controller.cpp research/i1_first_mind/nc31/controller.hpp
 research/i1_first_mind/nc32/controller.cpp research/i1_first_mind/nc32/controller.hpp research/i1_first_mind/nc32/checkpoint.cpp research/i1_first_mind/nc32/checkpoint.hpp research/i1_first_mind/nc32/runtime.cpp research/i1_first_mind/nc32/runtime.hpp research/i1_first_mind/nc32/main.cpp
 research/i1_evidence_belief/evidence.hpp research/i1_evidence_belief/source.cpp research/i1_evidence_belief/actor.cpp research/i1_evidence_belief/nc16/inquiry.cpp research/i1_evidence_belief/nc16/inquiry.hpp
 research/i1_first_mind/compose_01/compose.cpp research/i1_first_mind/compose_01/compose.hpp research/i1_first_mind/compose_01/native_adapter.cpp research/i1_first_mind/compose_01/native_adapter.hpp
 research/i1_first_mind/bridge_02/experience.cpp research/i1_first_mind/bridge_02/experience.hpp research/i1_first_mind/bridge_02/codec.cpp research/i1_first_mind/bridge_02/codec.hpp
)
files=()
for f in README.md BUILD.md LIMITATIONS.md CHANGELOG.md build.sh launch.sh; do
  src="$here/preview_release/$f"; [[ -f "$src" && ! -L "$src" ]]
  mode=0644; [[ "$f" != *.sh ]] || mode=0755
  install -m "$mode" -- "$src" "$out/$f"; files+=("$f")
done
for f in USAGE_ZH_TW.md RESULT.md; do install -m 0644 -- "$here/$f" "$out/$f"; files+=("$f"); done
for f in "${sources[@]}"; do
  [[ -f "$repo/$f" && ! -L "$repo/$f" ]]
  install -D -m 0644 -- "$repo/$f" "$out/source/$f"; files+=("source/$f")
done
install -m 0755 -- "$here/originals/genesis_mind" "$out/bin/genesis_mind"; files+=(bin/genesis_mind)
[[ "$(sha256sum "$here/originals/genesis_mind" | cut -d' ' -f1)" == "$(sha256sum "$out/bin/genesis_mind" | cut -d' ' -f1)" ]]
{ printf 'Packaging platform: '; uname -s -m; printf 'Installed compiler (packaging only): '; g++ --version | sed -n '1p'; printf '%s\n' 'Actual STATE-CONTINUITY-01 tested build: -DGENESIS_BRIDGE_02 -std=c++17 -Wall -Wextra -Werror -O2 -lcrypto; no rebuild for this package.'; } > "$out/BUILD_PLATFORM.txt"
files+=(BUILD_PLATFORM.txt)
(cd -- "$out" && sha256sum -- "${files[@]}" > SHA256SUMS && sha256sum -c SHA256SUMS)
printf 'Preview: %s\n' 'FirstMind-Preview-v0.3'; sha256sum "$out/bin/genesis_mind"
