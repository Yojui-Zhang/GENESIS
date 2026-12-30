#!/bin/bash
# Explicit clean allowlist, built artifact only; no experiment input or user data.
set -euo pipefail
export LC_ALL=C
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(cd -- "$here/../../.." && pwd -P)
out="$here/originals/FirstMind-Candidate"
[[ -d "$here/originals" && ! -e "$out" && ! -L "$out" ]]
[[ -f "$here/originals/genesis_mind" && -x "$here/originals/genesis_mind" && ! -L "$here/originals/genesis_mind" ]]
mkdir -- "$out"
mkdir -- "$out/bin"
docs=(README.md README.zh-TW.md BUILD.md CAPABILITIES.md LIMITATIONS.md LICENSE build.sh launch.sh)
sources=(
 research/i1_first_mind/individual.cpp research/i1_first_mind/individual.hpp
 research/i1_first_mind/checkpoint.cpp research/i1_first_mind/teaching.cpp
 research/i1_first_mind/nc18/curiosity.cpp research/i1_first_mind/nc19/autobio.cpp research/i1_first_mind/nc19/self_model.cpp research/i1_first_mind/nc20/activity.cpp
 research/i1_first_mind/nc31/controller.cpp research/i1_first_mind/nc31/controller.hpp
 research/i1_first_mind/nc32/controller.cpp research/i1_first_mind/nc32/controller.hpp research/i1_first_mind/nc32/checkpoint.cpp research/i1_first_mind/nc32/checkpoint.hpp research/i1_first_mind/nc32/runtime.cpp research/i1_first_mind/nc32/runtime.hpp research/i1_first_mind/nc32/main.cpp
 research/i1_evidence_belief/evidence.hpp research/i1_evidence_belief/source.cpp research/i1_evidence_belief/actor.cpp research/i1_evidence_belief/nc16/inquiry.cpp research/i1_evidence_belief/nc16/inquiry.hpp
)
paths=()
for f in "${docs[@]}"; do
    src="$here/release/$f"; [[ -f "$src" && ! -L "$src" ]]
    case "$f" in build.sh|launch.sh) mode=0755;; *) mode=0644;; esac
    install -m "$mode" -- "$src" "$out/$f"
    paths+=("$f")
done
for f in "${sources[@]}"; do
    src="$repo/$f"; [[ -f "$src" && ! -L "$src" ]]
    install -D -m 0644 -- "$src" "$out/source/$f"
    paths+=("source/$f")
done
install -m 0755 -- "$here/originals/genesis_mind" "$out/bin/genesis_mind"
paths+=(bin/genesis_mind)
{
    printf 'Build platform: '; uname -s -m
    printf 'Compiler: '; g++ --version | sed -n '1p'
    printf '%s\n' 'Normal native build: C++17 -Wall -Wextra -Werror -O2; linked system libcrypto. See BUILD.md.'
    printf '%s\n' 'This is the measured build platform, not a guarantee of binary compatibility across distributions.'
} > "$out/BUILD_PLATFORM.txt"
paths+=(BUILD_PLATFORM.txt)
(cd -- "$out" && sha256sum -- "${paths[@]}" > SHA256SUMS && sha256sum -c SHA256SUMS)
printf 'Package: FirstMind-Candidate\nBinary SHA256: '; sha256sum -- "$out/bin/genesis_mind" | cut -d' ' -f1
