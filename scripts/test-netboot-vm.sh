#!/bin/bash
# CI only. No host block devices, no bridge, no privileged VM access.
set -euo pipefail
root="$(realpath "${1:?NetBoot bundle required}")"
log="$(realpath -m "${2:?Log directory required}")"
mkdir -p "$log"
(cd "$root"; sha256sum -c SHA256SUMS)
lsinitramfs "$root/initrd.img" > "$log/initrd-files.txt"
grep -Eq '(^|/)scripts/live$' "$log/initrd-files.txt"
grep -Eq '(^|/)e1000\.ko(\..*)?$' "$log/initrd-files.txt"
grep -Eq '(^|/)virtio_net\.ko(\..*)?$' "$log/initrd-files.txt"
digest="$(awk '$2=="filesystem.squashfs"{print $1}' "$root/SHA256SUMS")"
qemu-img create -f qcow2 "$log/test-disk.qcow2" 32G
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$root" > "$log/http.log" 2>&1 &
http_pid=$!
trap 'kill "$http_pid" 2>/dev/null || true' EXIT
for _ in {1..20}; do
  if curl -fsS http://127.0.0.1:8080/boot.ipxe >/dev/null; then break; fi
  sleep 1
done
# QEMU SLIRP exposes the host loopback at 10.0.2.2. Only the temporary disk is attached.
# Use a read-only diagnostic through systemd's kernel-command-line generator.
accel=tcg
if [ -r /dev/kvm ] && [ -w /dev/kvm ]; then accel=kvm; fi
args=( -machine "accel=$accel" -m 6144 -smp 2 -display none -monitor none -no-reboot
  -drive "file=$log/test-disk.qcow2,format=qcow2,if=virtio"
  -netdev user,id=net0,restrict=off -device e1000,netdev=net0
  -kernel "$root/vmlinuz" -initrd "$root/initrd.img"
  -append "boot=live components ip=dhcp fetch=http://10.0.2.2:8080/filesystem.squashfs enfoque.netboot.sha256=$digest console=ttyS0,115200n8 systemd.run=/usr/local/sbin/enfoque-netboot-smoke systemd.run_success_action=poweroff systemd.run_failure_action=poweroff"
  -serial "file:$log/netboot-serial.log" )
timeout 1200 qemu-system-x86_64 "${args[@]}"
grep -F ENFOQUE_NETBOOT_MEDIA_VERIFIED "$log/netboot-serial.log"
grep -F ENFOQUE_NETBOOT_READY "$log/netboot-serial.log"
grep -F '/dev/vda' "$log/netboot-serial.log"
grep -F 'GET /filesystem.squashfs HTTP/' "$log/http.log"
echo 'NETBOOT_VM_READONLY_OK'
