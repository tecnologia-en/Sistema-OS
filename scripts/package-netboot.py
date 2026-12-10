#!/usr/bin/env python3
"""Package the verified ISO's matching kernel, initrd and NFS filesystem for iPXE."""
import argparse
import hashlib
import ipaddress
import json
import pathlib
import re
import shutil
import subprocess
import tempfile

def sha(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()

def boot_script(ip, port, digest, export="/srv/enfoque-netboot", extra=""):
    ip = str(ipaddress.IPv4Address(ip))
    if not 1 <= port <= 65535 or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid HTTP endpoint or digest")
    if not re.fullmatch(r"/[A-Za-z0-9_./-]+", export) or ".." in export.split("/"):
        raise ValueError("Invalid NFS export")
    base = f"http://{ip}:{port}"
    return ("#!ipxe\n"
            f"set base {base}\n"
            "echo Enfoque OS 1.0.16 NetBoot Lite - ambiente Live, sem formatacao automatica\n"
            "kernel ${base}/vmlinuz initrd=initrd.img boot=live components ip=dhcp locales=pt_BR.UTF-8 keyboard-layouts=br keyboard-model=abnt2 timezone=America/Sao_Paulo username=user user-default-groups=audio,cdrom,dip,floppy,video,plugdev,sudo "
            f"netboot=nfs nfsroot={ip}:{export} nfsopts=vers=3,tcp,hard,timeo=50,retrans=3 "
            "net.ifnames=0 biosdevname=0 systemd.mask=NetworkManager.service systemd.mask=networking.service systemd.mask=systemd-networkd.service "
            f"enfoque.netboot.sha256={digest} {extra} || goto failed\n"
            "initrd --name initrd.img ${base}/initrd.img || goto failed\n"
            "boot || goto failed\n"
            ":failed\n"
            "echo Falha no NetBoot. Nenhum disco foi formatado.\n"
            "sleep 5\nexit\n")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--iso",type=pathlib.Path,required=True)
    p.add_argument("--output",type=pathlib.Path,required=True)
    p.add_argument("--server-ip",default="10.0.2.2")
    p.add_argument("--port",type=int,default=8080)
    p.add_argument("--nfs-export",default="/srv/enfoque-netboot")
    args=p.parse_args()
    out=args.output
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as t:
        live=pathlib.Path(t)/"live"
        subprocess.run(["xorriso","-osirrox","on","-indev",str(args.iso.resolve()),"-extract","/live",str(live)],check=True)
        for pattern, dest in (("vmlinuz*","vmlinuz"),("initrd*","initrd.img"),("filesystem.squashfs","filesystem.squashfs")):
            choices=[x for x in live.glob(pattern) if x.is_file()]
            if not choices:
                raise RuntimeError("Missing ISO component: "+pattern)
            # Alias names and versioned names are often identical.
            hashes={sha(x) for x in choices}
            if len(hashes)!=1:
                raise RuntimeError("Ambiguous ISO component: "+pattern)
            # Rock Ridge may restore /live with mode 0555. Rename/unlink
            # from that directory fails for an unprivileged CI runner.
            source=sorted(choices,key=lambda x: (x.is_symlink(),-len(x.name)))[0]
            target=out/dest
            shutil.copyfile(source,target)
            target.chmod(0o644)
            if sha(target) != next(iter(hashes)):
                raise RuntimeError("Extracted component checksum mismatch: "+dest)
    (out/"live").mkdir(exist_ok=True)
    shutil.move(str(out/"filesystem.squashfs"),out/"live/filesystem.squashfs")
    digest=sha(out/"live/filesystem.squashfs")
    (out/"boot.ipxe").write_text(boot_script(args.server_ip,args.port,digest,args.nfs_export))
    entries=[out/name for name in ("vmlinuz","initrd.img","live/filesystem.squashfs")]
    (out/"SHA256SUMS").write_text("".join(f"{sha(x)}  {x.relative_to(out)}\n" for x in entries))
    (out/"manifest.json").write_text(json.dumps({"version":"1.0.16","variant":"netboot-lite","source_iso_sha256":sha(args.iso),"files":{str(x.relative_to(out)):{"sha256":sha(x),"size":x.stat().st_size} for x in entries},"ram_test_targets_gib":[2,4],"transport":"NFSv3 TCP hard read-only"},indent=2)+"\n")
    print("NETBOOT_BUNDLE_READY",digest)
if __name__=="__main__":main()
