#!/bin/sh
# usage: sh guardian_demo.sh with|without   (run in the folder holding the binaries)
# Loop (FIFO 50, heartbeat, 5000 us deadline) runs 12 s. At about t=3 s, hogs at priority 60 run for 4 s.
# "with": the guardian (priority 90) launches the hogs and kills them when the heartbeat stalls.
MODE=${1:-without}
rm -f /dev/shmem/ub_demo demo_$MODE.csv demo_$MODE.json demo_$MODE.txt
./safety_loop -d 12 -r 50 -l 5000 -H /ub_demo -o demo_$MODE.csv > demo_$MODE.txt 2>&1 &
LP=$!
if [ "$MODE" = "with" ]; then
  ./guardian -n /ub_demo -r 90 -t 50 -w 3 -d 9 -B 1000 -M 2 -o demo_$MODE.json -x "./cpu_hog -n 4 -d 4 -p 60"
else
  sleep 3
  ./cpu_hog -n 4 -d 4 -p 60
fi
wait $LP
echo "== $MODE guardian =="
cat demo_$MODE.txt
[ -f demo_$MODE.json ] && cat demo_$MODE.json
exit 0
