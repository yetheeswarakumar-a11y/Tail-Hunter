#!/bin/sh
for m in inherit fixed; do
  echo "##### IPC $m"
  ./ipc_pi -m $m -d 12 -o pi_$m.csv & P=$!
  sleep 3; ./cpu_hog -n 4 -d 4 -p 30; wait $P
done
for n in 2 4 8; do
  echo "##### SPORADIC threads=$n"
  ./safety_loop -d 12 -r 50 -o sp_$n.csv > sp_$n.txt 2>&1 & P=$!
  sleep 3; ./sporadic_hog -n $n -d 4 -p 60 -L 5 -b 3 -T 10; wait $P; cat sp_$n.txt
done
