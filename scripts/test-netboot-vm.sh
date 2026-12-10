#!/bin/bash
# CI only: localhost NFS export, disposable virtual disks; no host disks or LAN bridge.
set -euo pipefail
root="$(realpath "${1:?NetBoot bundle required}")"
log="$(realpath -m "${2:?Log directory required}")"
mkdir -p "$log"
(cd "$root"; sha256sum -c SHA256SUMS)
lsinitramfs "$root/initrd.img" > "$log/initrd-files.txt"
grep -Eq '(^|/)scripts/live$' "$log/initrd-files.txt"
for module in nfs e1000 virtio_net; do
  grep -Eq "(^|/)$module\\.ko(\\..*)?$" "$log/initrd-files.txt"
done
digest="$(awk '$2=="live/filesystem.squashfs"{print $1}' "$root/SHA256SUMS")"
[[ "$digest" =~ ^[a-f0-9]{64}$ ]]
export_dir=/srv/enfoque-netboot
test ! -e "$export_dir" || { echo "Unexpected existing NFS export"; exit 1; }
sudo mkdir -p "$export_dir"
sudo mount --bind "$root" "$export_dir"
sudo mount -o remount,bind,ro "$export_dir"
cleanup() {
  sudo exportfs -u "127.0.0.1:$export_dir" 2>/dev/null || true
  sudo umount "$export_dir" 2>/dev/null || true
  sudo rmdir "$export_dir" 2>/dev/null || true
}
trap cleanup EXIT
sudo systemctl start rpcbind nfs-kernel-server
sudo exportfs -i -o ro,insecure,no_subtree_check,all_squash,fsid=116 "127.0.0.1:$export_dir"
sudo exportfs -v | tee "$log/nfs-export.txt"
rpcinfo -p 127.0.0.1 | tee "$log/rpcinfo.txt"
grep -Eq '[[:space:]]100003[[:space:]]+3[[:space:]]+tcp' "$log/rpcinfo.txt"
accel=tcg
if [ -r /dev/kvm ] && [ -w /dev/kvm ]; then accel=kvm; fi
cmdline="boot=live components ip=dhcp netboot=nfs nfsroot=10.0.2.2:$export_dir nfsopts=vers=3,tcp,hard,timeo=50,retrans=3 net.ifnames=0 biosdevname=0 systemd.mask=NetworkManager.service systemd.mask=networking.service systemd.mask=systemd-networkd.service enfoque.netboot.sha256=$digest console=ttyS0,115200n8"
for ram in 2048 4096; do
  disk="$log/test-disk-${ram}.qcow2"
  serial="$log/netboot-${ram}-serial.log"
  qemu-img create -f qcow2 "$disk" 32G
  args=( -machine "accel=$accel" -m "$ram" -smp 2 -display none -monitor none -no-reboot
    -drive "file=$disk,format=qcow2,if=virtio"
    -netdev user,id=net0 -device e1000,netdev=net0
    -kernel "$root/vmlinuz" -initrd "$root/initrd.img"
    -append "$cmdline systemd.run=/usr/local/sbin/enfoque-netboot-smoke systemd.run_success_action=poweroff systemd.run_failure_action=poweroff"
    -serial "file:$serial" )
  timeout 1500 qemu-system-x86_64 "${args[@]}"
  grep -F ENFOQUE_NETBOOT_MEDIA_VERIFIED "$serial"
  grep -F ENFOQUE_NETBOOT_READY "$serial"
  grep -F '/dev/vda' "$serial"
  rm -- "$disk"
  echo "NETBOOT_LITE_VM_${ram}_READONLY_OK"
done
# A third VM installs only onto its newly created qcow2 disk. Never distribute
# this CI-only automatic confirmation in the iPXE menu.
disk="$log/install-test-2048.qcow2"
serial="$log/netboot-install-2048-serial.log"
qemu-img create -f qcow2 "$disk" 32G
args=( -machine "accel=$accel" -m 2048 -smp 2 -display none -monitor none -no-reboot
  -drive "file=$disk,format=qcow2,if=virtio"
  -netdev user,id=net0 -device e1000,netdev=net0
  -kernel "$root/vmlinuz" -initrd "$root/initrd.img"
  -append "$cmdline systemd.run=\"/bin/sh -c 'exec /usr/local/sbin/enfoque-install-system --disk /dev/vda --confirm APAGAR >/dev/ttyS0 2>&1'\" systemd.run_success_action=poweroff systemd.run_failure_action=poweroff"
  -serial "file:$serial" )
timeout 3600 qemu-system-x86_64 "${args[@]}"
grep -F ENFOQUE_NETBOOT_MEDIA_VERIFIED "$serial"
grep -F ENFOQUE_INSTALL_OK "$serial"
rm -- "$disk"
echo NETBOOT_LITE_VM_2048_INSTALL_OK
