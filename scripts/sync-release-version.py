#!/usr/bin/env python3
"""Synchronize boot screens from the one canonical OS version."""
import argparse
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
RELEASE="config/includes.chroot/etc/enfoque-os-release"
SEMVER=r"[0-9]+\.[0-9]+\.[0-9]+"
TITLES={
 "config/bootloaders/grub-pc/live-theme/theme.txt": (r'(?m)^title-text: "Enfoque OS '+SEMVER+r' - Modo Live"$', 'title-text: "Enfoque OS {version} - Modo Live"'),
 "config/bootloaders/syslinux_common/menu.cfg": (r'(?m)^menu title ENFOQUE OS \| Piloto '+SEMVER+r'$', 'menu title ENFOQUE OS | Piloto {version}'),
}
def synchronize(root=ROOT,new=None,check=False):
    release=root/RELEASE
    original=release.read_text()
    m=re.search(r'(?m)^VERSION="('+SEMVER+r')"$',original)
    if not m:raise ValueError("Canonical VERSION missing")
    version=new or m[1]
    if not re.fullmatch(SEMVER,version):raise ValueError("Invalid OS version")
    changes={}
    if new:changes[release]=original[:m.start(1)]+version+original[m.end(1):]
    for name,(pattern,template) in TITLES.items():
        path=root/name;text=path.read_text()
        updated,count=re.subn(pattern,lambda _:template.format(version=version),text)
        if count!=1:raise ValueError("Unexpected boot title: "+name)
        if updated!=text:changes[path]=updated
    if check and changes:raise ValueError("Stale version references: "+", ".join(str(p.relative_to(root)) for p in changes))
    for path,text in changes.items():path.write_text(text)
    return version
if __name__=="__main__":
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group()
    g.add_argument("--set");g.add_argument("--check",action="store_true");a=p.parse_args()
    print("ENFOQUE_VERSION",synchronize(new=a.set,check=a.check))
