#!/usr/bin/env bash
# Builds sumo/intersection.net.xml from the node and edge files.
# Requires SUMO's netconvert on PATH (installed by `pip install eclipse-sumo`).
set -euo pipefail
cd "$(dirname "$0")"
netconvert \
  --node-files=nodes.nod.xml \
  --edge-files=edges.edg.xml \
  --output-file=intersection.net.xml \
  --no-turnarounds=true \
  --tls.default-type=static \
  --junctions.corner-detail=0 \
  --no-warnings=true
echo "Wrote sumo/intersection.net.xml"
