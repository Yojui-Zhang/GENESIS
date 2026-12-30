#!/bin/bash
set -u
export LC_ALL=C
export TMPDIR="$PWD/originals"
# This script is executed once under outer timeout/taskset. Stop on any failure.
ulimit -v 262144
ulimit -t 180
ulimit -f 1024
ulimit -c 0
stage() {
  local name=$1; shift
  /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
  local rc=$?
  printf '%s\t%s\n' "$name" "$rc" >> originals/stages.tsv
  return "$rc"
}
stage pins sha256sum -c FREEZE_SHA256 || exit $?
stage compile g++ -std=c++17 -Wall -Wextra -Werror -O2 source.cpp actor.cpp cli.cpp -lcrypto -o originals/nc15_cli || exit $?
stage cli originals/nc15_cli sources < commands.txt || exit $?
stage grade python3 -B grade_cli.py commands.txt originals/cli.stdout || exit $?
