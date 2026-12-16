#!/system/bin/sh
set -eu
here=$(dirname "$0")
cd "$here"
[ -f docker.cpio.zst ] && [ -f Image ] || exit 1
export HOME=$PWD TMPDIR=$PWD
mem=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
[ "$mem" -ge 2250000 ] || { echo "memory low"; exit 1; }
echo "VM_START $(date +%s) mem_before_kb=$mem"
echo $$ > running.pid
exec taskset 10 nice -n 16 ./lib/ld-musl-aarch64.so.1 --library-path ./lib:./usr/lib ./usr/bin/qemu-system-aarch64 -L "$PWD" -machine virt,gic-version=2 -cpu cortex-a57 -accel tcg,thread=single,tb-size=64 -smp 1 -m 768M -nodefaults -display none -serial stdio -monitor none -no-reboot -nic none -kernel Image -initrd docker.cpio.zst -append 'console=ttyAMA0 earlycon=pl011,0x9000000 loglevel=4 panic=1 rdinit=/init random.trust_cpu=on'
