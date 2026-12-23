#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $# == 1 && ! -e $1 && ! -L $1 ]] || { echo 'usage: build_recall_predictor.sh NEW_DIR' >&2; exit 2; }
mkdir -- "$1"
dst=$(cd "$1" && pwd -P)
cd "$(dirname "$0")/.."
read -ra raw <<< "$(pkg-config --cflags Qt5Core sqlite3 jsoncpp)"
read -ra libs <<< "$(pkg-config --libs Qt5Core sqlite3 jsoncpp)"
flags=()
for x in "${raw[@]}"; do
  if [[ $x == -I* ]]; then flags+=(-isystem "${x#-I}"); else flags+=("$x"); fi
done
g++ -DGENESIS_RECALL_PROFILE -std=c++17 -O2 -Wall -Wextra -Werror -Inative/world tests/i1_online_actor.cpp -o "$dst/actor"
g++ -DGENESIS_RECALL_PROFILE -std=c++17 -O2 -Wall -Wextra -Werror -fPIC -Inative/world "${flags[@]}" tests/i1_online_world.cpp -o "$dst/world" "${libs[@]}"
