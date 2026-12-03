#!/usr/bin/env bash
# after the main run: uniform retries for provider timeouts and 32k cutoffs, then the report
while [ ! -f /root/ev/v2/ALLDONE ]; do sleep 60; done
cd /root/ev; set -a; . ~/secrets/eval.env; set +a
for s in public hidden variance; do python3 rerun_infra.py $s >> v2/rerun.log 2>&1; done
python3 analyze2.py > v2/report.md 2>> v2/rerun.log
echo done > v2/FINISHED
