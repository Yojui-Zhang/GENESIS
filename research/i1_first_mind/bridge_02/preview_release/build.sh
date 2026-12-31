#!/bin/bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd -P)
cd -- "$root/source/research/i1_first_mind/bridge_02"
common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp ../nc31/controller.cpp ../nc32/controller.cpp ../nc32/checkpoint.cpp ../nc32/runtime.cpp ../nc32/main.cpp)
g++ -DGENESIS_BRIDGE_02 -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" ../compose_01/compose.cpp ../compose_01/native_adapter.cpp experience.cpp codec.cpp -lcrypto -o "$root/bin/genesis_mind-rebuilt"
