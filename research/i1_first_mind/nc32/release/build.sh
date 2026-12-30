#!/bin/bash
set -eu
root=$(cd -- "$(dirname -- "$0")" && pwd -P)
mkdir -p -- "$root/bin"
cd -- "$root/source/research/i1_first_mind/nc32"
common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp ../nc31/controller.cpp)
g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" controller.cpp checkpoint.cpp runtime.cpp main.cpp -lcrypto -o "$root/bin/genesis_mind"
