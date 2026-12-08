#!/bin/sh
# PID 1 on an isolated read-only virtual reference rootfs.
fail() { echo "ZARC_LINUX_FAIL $1"; poweroff -f; while :; do sleep 60; done; }
mount -t proc proc /proc || fail proc
mount -t sysfs sysfs /sys || fail sysfs
[ -b /dev/vda ] || mount -t devtmpfs devtmpfs /dev || fail devtmpfs
[ -b /dev/vda ] || fail block
case " $(cat /proc/cmdline) " in
    *' zarc_profile=linux-a53 '*)
        [ "$(uname -m)" = aarch64 ] || fail arch
        case "$(readlink -f /sys/class/block/vda/device)" in
            */pci[0-9]*/*) : ;;
            *) fail pci ;;
        esac
        profile=linux-a53 ;;
    *' zarc_profile=linux-rv64 '*)
        [ "$(uname -m)" = riscv64 ] || fail arch
        profile=linux-rv64 ;;
    *) fail profile ;;
esac
magic=$(dd if=/dev/vda bs=1 skip=1080 count=2 2>/dev/null | od -An -tx1 | tr -d ' \n')
[ "$magic" = 53ef ] || fail filesystem-magic
printf 'ZARC_LINUX_PASS %s\n' "$profile"
poweroff -f
while :; do sleep 60; done
