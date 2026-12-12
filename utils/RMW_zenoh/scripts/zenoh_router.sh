#!/usr/bin/env bash
set -eu

router_profile=(
  'transport/link/tx/batch_size=16384'
  'transport/link/tx/queue/size/data=1'
  'transport/link/tx/queue/congestion_control/drop/wait_before_drop=100'
  'transport/link/tx/queue/congestion_control/drop/max_wait_before_drop_fragments=15000'
)

if [[ $# == 0 ]]; then
  prefix=$(ros2 pkg prefix rmw_zenoh_cpp)
  set -- "$prefix/lib/rmw_zenoh_cpp/rmw_zenohd"
fi

overrides=${ZENOH_CONFIG_OVERRIDE:-}
overrides=${overrides%;}
for setting in "${router_profile[@]}"; do
  overrides="${overrides:+$overrides;}$setting"
done
export ZENOH_CONFIG_OVERRIDE="$overrides"
exec "$1"
