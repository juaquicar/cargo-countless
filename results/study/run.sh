#!/bin/bash
# Scaled study: 150 crates (top 300 by downloads with >= 4 features), 30 uniform builds from
# the declared model and 30 from the repaired one, 4 workers with their own target dirs.
cd "$(dirname "$0")/../.."
K=30; W=4; T=${STUDY_TARGET:-$HOME/.cache/cargo-countless/study-target}
mapfile -t ALL < results/study/crates.txt
for w in $(seq 0 $((W-1))); do
  mine=(); for i in "${!ALL[@]}"; do (( i % W == w )) && mine+=("${ALL[$i]}"); done
  ( .venv/bin/python -u -m cargo_countless.check $K results/study/uniform_w$w.json $T/w$w "${mine[@]}"
    .venv/bin/python -u -m cargo_countless.repair $K results/study/repaired_w$w.json $T/w$w "${mine[@]}"
  ) > results/study/log_w$w.txt 2>&1 &
done
wait
echo done
