#!/bin/sh
# Reference only. This benchmark owns PID 1 of a disposable VM or container.
[ "$$" -eq 1 ] || { echo 'Do not run on a host.' >&2; exit 1; }
set -eu
export PATH=/bin HOME=/tmp
umask 077
read -r entry idle </proc/uptime
echo "ENTER $entry"
# Only the inner sandbox runs Redis. No published port or network interface.
export REDISCLI_AUTH=$(/bin/busybox cat /proc/sys/kernel/random/uuid)
test -n "$REDISCLI_AUTH"
echo "requirepass $REDISCLI_AUTH" >/tmp/redis.conf
redis-server /tmp/redis.conf --bind 127.0.0.1 --port 47417 --dir /tmp --save "" --appendonly no --maxmemory 16mb --loglevel notice >/tmp/redis.log 2>&1 &
pid=$!
trap 'kill -TERM "$pid" 2>/dev/null || :' EXIT
n=0
until [ "$(redis-cli --raw -h 127.0.0.1 -p 47417 PING 2>/dev/null)" = PONG ]; do
 n=$((n+1))
 if [ "$n" -ge 40 ] || ! kill -0 "$pid" 2>/dev/null; then
  /bin/busybox tail -12 /tmp/redis.log
  exit 1
 fi
 /bin/busybox sleep 0.1
done
read -r up idle </proc/uptime
echo "PONG $up"
test "$(redis-cli -h 127.0.0.1 -p 47417 --raw set jogak:test ok)" = OK
test "$(redis-cli -h 127.0.0.1 -p 47417 --raw get jogak:test)" = ok
redis-server --version
/bin/busybox sleep 1
for n in 1 2 3; do
 echo "REDIS_RUN index=$n"
 redis-benchmark --csv -a "$REDISCLI_AUTH" -h 127.0.0.1 -p 47417 -t ping_mbulk,set,get -n 5000 -c 4 -d 16 -P 1
done
redis-cli -h 127.0.0.1 -p 47417 --raw shutdown nosave
wait "$pid"
trap - EXIT
echo CLEAN_REDIS
