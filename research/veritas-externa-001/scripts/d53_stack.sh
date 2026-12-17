#!/bin/bash
# usage: stack.sh <base_tree> <new_tree> <list of patch names...>
P=/home/claude/vx/research/veritas-externa-001/patches
base=$1; new=$2; shift 2
rm -rf $new; cp -a $base $new; find $new -name __pycache__ -prune -exec rm -rf {} +
cd $new
for p in "$@"; do
  if patch -p1 --dry-run -s -f < $P/$p >/tmp/st.out 2>&1; then
    patch -p1 -s -f < $P/$p >/dev/null && echo "OK   $p"
  else
    echo "FAIL $p :: $(head -c 300 /tmp/st.out | tr '\n' ' ')"
  fi
done
