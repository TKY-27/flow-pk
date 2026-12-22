#!/bin/bash
# Records every voice, then gives the weakest lines two more rounds. Safe to stop and start again: finished takes are kept.
cd "$(dirname "$0")" || exit 1
for s in controller handler pilot net,mk,kp w1,w2,w3 i1,i2; do ./session.sh --ids $s || exit 1; done
./session.sh --worse-than 0.8 --takes 5 && ./session.sh --worse-than 1.0 --takes 9
