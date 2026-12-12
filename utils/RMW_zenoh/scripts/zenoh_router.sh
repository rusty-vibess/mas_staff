#!/usr/bin/env bash
set -eu

if [[ $# == 0 ]]; then
  prefix=$(ros2 pkg prefix rmw_zenoh_cpp)
  set -- "$prefix/lib/rmw_zenoh_cpp/rmw_zenohd"
fi
existing=${ZENOH_CONFIG_OVERRIDE:-}
existing=${existing%;}
queue="transport/link/tx/queue"
drop="$queue/congestion_control/drop"
export ZENOH_CONFIG_OVERRIDE="${existing:+$existing;}transport/link/tx/batch_size=16384;$queue/size/data=1;$drop/wait_before_drop=100;$drop/max_wait_before_drop_fragments=15000"
exec "$1"
