#!/system/bin/sh
[ "$(getprop ro.boot.pox_rw)" = 1 ] && exit 0
n=0
for d in /sys/class/block/sd*; do
	name=${d##*/}
	blockdev --setro "/dev/block/$name" && n=$((n + 1))
done
echo "pox: storage locked read-only, $n block devices" > /dev/kmsg
