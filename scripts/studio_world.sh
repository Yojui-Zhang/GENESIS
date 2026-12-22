#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/studio workspace/studio
bin=build/studio/genesis-world
if [[ ! -x $bin ]] || find native/world native/studio native/runtime -newer "$bin" -print -quit | grep -q .; then
    tmp=$(mktemp build/studio/compile-XXXXXXXX)
    g++ -std=c++17 -pthread -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -DQT_NO_KEYWORDS -Inative/runtime native/studio/world.cpp \
        $(pkg-config --cflags --libs Qt5Widgets Qt5OpenGL jsoncpp sqlite3) -lGL -o "$tmp"
    mv "$tmp" "$bin"
fi
caseid=${1:-17-flat-0}
if [[ $caseid == --pull ]]; then
    shift
    id=17-flat-0
    if [[ $# -gt 0 && $1 != --capture ]]; then id=$1; shift; fi
    [[ $# == 0 || ( $# == 1 && $1 == --capture ) ]] || exit 2
    dir=$(mktemp -d workspace/studio/wf3b-XXXXXXXX)
    echo "$dir"
    exec "$bin" --pull "$dir" "$id" "$@"
fi
if [[ $caseid == --phase3 || $caseid == --axial || $caseid == --section ]]; then
    phase=wf3a
    if [[ $caseid == --phase3 ]]; then phase=phase3; fi
    if [[ $caseid == --section ]]; then phase=wf3b; fi
    [[ $# == 1 || ( $# == 2 && ( $2 == --capture || ( $phase == phase3 && $2 == --capture-live ) ) ) ]] || exit 2
    dir=$(mktemp -d workspace/studio/"$phase"-XXXXXXXX)
    echo "$dir"
    exec "$bin" "$caseid" "$dir" "${@:2}"
fi
if [[ $# -ge 2 && $2 != --capture ]]; then
    dir=$2
    [[ -f "$dir/history.db" && $# == 2 ]] || exit 2
else
    dir=$(mktemp -d workspace/studio/wf2-XXXXXXXX)
fi
echo "$caseid $dir"
if [[ ${2:-} == --capture ]]; then exec "$bin" "$caseid" "$dir/history.db" --capture; fi
exec "$bin" "$caseid" "$dir/history.db"
