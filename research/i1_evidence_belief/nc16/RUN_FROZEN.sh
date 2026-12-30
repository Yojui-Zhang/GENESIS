#!/bin/bash
set -u
export LC_ALL=C
export TMPDIR="$PWD/originals"
ulimit -v 262144
ulimit -t 180
ulimit -f 2048
ulimit -c 0
stage() {
  local name=$1; shift
  /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
  local rc=$?
  printf '%s\t%s\n' "$name" "$rc" >> originals/stages.tsv
  return "$rc"
}
stage pins sha256sum -c FREEZE_SHA256 || exit $?
stage compile_eval g++ -std=c++17 -Wall -Wextra -Werror -O2 ../source.cpp ../actor.cpp inquiry.cpp eval.cpp -lcrypto -o originals/nc16_eval || exit $?
stage compile_cli g++ -std=c++17 -Wall -Wextra -Werror -O2 ../source.cpp ../actor.cpp inquiry.cpp active_cli.cpp -lcrypto -o originals/nc16_cli || exit $?
stage eval originals/nc16_eval ../sources || exit $?
stage cli originals/nc16_cli ../sources < commands.txt || exit $?
stage grade_eval python3 -B grade_eval.py originals/eval.stdout ../sources || exit $?
stage grade_cli python3 -B grade_cli.py commands.txt originals/cli.stdout || exit $?
