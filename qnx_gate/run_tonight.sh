#!/bin/bash
# Run from ~/Tail-Hunter in WSL:
#   bash qnx_gate/run_tonight.sh 2>&1 | tee results/real/tonight.txt
cd "$(dirname "$0")" || exit 1
source ~/qnx800/qnxsdp-env.sh > /dev/null
sed -i 's/\r$//' ./*.sh
SSH="ssh -n -p 2222 -o ConnectTimeout=10 root@localhost"
OUT=../results/real/core
mkdir -p "$OUT"

echo "##### 0 ENV"
$SSH 'uname -a; pidin info | head -4; pidin | head -4; which on tracelogger slay'

echo "##### 1 BUILD"
for f in safety_loop cpu_hog ipc_pi sporadic_hog guardian; do
  if [ ! -f $f.c ]; then echo "MISSING $f.c (ask B to push it)"; continue; fi
  qcc -Vgcc_ntox86_64 -o $f $f.c 2>&1 | tail -5
  [ -x $f ] && scp -q -P 2222 $f root@localhost:/tmp/ || echo "NOT BUILT $f"
done
$SSH 'chmod +x /tmp/safety_loop /tmp/cpu_hog /tmp/ipc_pi /tmp/sporadic_hog /tmp/guardian 2>/dev/null; ls /tmp | head -30'

echo "##### 2 MESSAGE PASSING: priority inheritance on vs off (server 10, client 50, hogs 30)"
for m in inherit fixed; do
  echo "--- $m"
  ssh -p 2222 root@localhost 'sh -s' <<EOS
cd /tmp
./ipc_pi -m $m -d 12 -o pi_$m.csv &
P=\$!
sleep 3
./cpu_hog -n 4 -d 4 -p 30
wait \$P
EOS
  sleep 6
done

echo "##### 3 KERNEL CPU BUDGET: SCHED_SPORADIC hogs at 60 (loop FIFO 50, 5000us deadline)"
for n in 2 4 8; do
  echo "--- sporadic threads=$n"
  ssh -p 2222 root@localhost 'sh -s' <<EOS
cd /tmp
./safety_loop -d 12 -r 50 -l 5000 -o sp_$n.csv > sp_$n.txt 2>&1 &
P=\$!
sleep 3
./sporadic_hog -n $n -d 4 -p 60 -L 5 -b 3 -T 10
wait \$P
cat sp_$n.txt
EOS
  sleep 6
done

echo "##### 4 AFFINITY: hogs at 60 pinned to CPU 1 with 'on -C 1'"
ssh -p 2222 root@localhost 'sh -s' <<'EOS'
cd /tmp
./safety_loop -d 12 -r 50 -l 5000 -o aff.csv > aff.txt 2>&1 &
P=$!
sleep 3
on -C 1 ./cpu_hog -n 4 -d 4 -p 60 || echo "on -C failed"
wait $P
cat aff.txt
EOS
sleep 6

echo "##### 5 KERNEL TRACE availability (needs an instrumented kernel)"
$SSH 'cd /tmp; tracelogger -w -s 2 -f /tmp/t.kev 2>&1 | head -5; ls -l /tmp/t.kev'
scp -q -P 2222 root@localhost:/tmp/t.kev "$OUT/t.kev" && (traceprinter "$OUT/t.kev" | head -12)

echo "##### 6 SAVE"
scp -q -P 2222 'root@localhost:/tmp/pi_*.csv' 'root@localhost:/tmp/sp_*' 'root@localhost:/tmp/aff.*' "$OUT/"
ls -l "$OUT"
echo "##### DONE - commit results/real"
