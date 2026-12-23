#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $# == 1 && ! -e $1 && ! -L $1 ]] || { echo 'usage: build_continuous_world.sh NEW_DIR' >&2; exit 2; }
mkdir -- "$1"
dst=$(cd "$1" && pwd -P)
cd "$(dirname "$0")/.."
read -ra raw <<< "$(pkg-config --cflags Qt5Core sqlite3 jsoncpp)"
read -ra libs <<< "$(pkg-config --libs Qt5Core sqlite3 jsoncpp)"
flags=()
for x in "${raw[@]}"; do
 if [[ $x == -I* ]]; then flags+=(-isystem "${x#-I}"); else flags+=("$x"); fi
done
g++ -std=c++17 -O2 -Wall -Wextra -Werror -Inative/world tests/i2_continuous_individual_actor.cpp -o "$dst/actor"
g++ -std=c++17 -O2 -Wall -Wextra -Werror -fPIC -Inative/world -Inative/runtime "${flags[@]}" tests/i2_continuous_world.cpp -o "$dst/world" "${libs[@]}"
g++ -std=c++17 -O2 -Wall -Wextra -Werror -fPIC -Inative/world -Inative/runtime "${flags[@]}" tests/i2_branching_mount_world.cpp -o "$dst/legacy-world" "${libs[@]}"
g++ -std=c++17 -O2 -Wall -Wextra -Werror -DV01_DISJOINT_UNIT -fPIC -Inative/world -Inative/runtime "${flags[@]}" tests/i2_continuous_world.cpp -o "$dst/world-unit" "${libs[@]}"
