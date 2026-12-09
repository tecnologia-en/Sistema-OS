#!/usr/bin/env python3
"""Build versioned Enfoque OS core .deb from the very same files used in the ISO.

The package permits future signed APT upgrades of Enfoque applications,
services, themes and helper scripts without reinstalling the OS.
"""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TREE = ROOT / "config/includes.chroot"
RELEASE = TREE / "etc/enfoque-os-release"
PACKAGE = "enfoque-os-core"
# The existing signed printer bank remains compatible with core-only releases.
PRINTER_BANK_BASELINE = "1.0.0-1"


def package_revision():
    match = re.search(r'^PACKAGE_REVISION="([1-9][0-9]*)"$',
                      RELEASE.read_text("utf8"), re.MULTILINE)
    return match.group(1) if match else "1"


def version():
    match = re.search(r'^VERSION="(\d+\.\d+\.\d+)"$',
                      RELEASE.read_text("utf8"), re.MULTILINE)
    if not match:
        raise ValueError("Enfoque OS version not found")
    return match.group(1)


def managed(name):
    """Only paths controlled by Enfoque. Never package generated host identity."""
    if (name.endswith(".pyc") or "/__pycache__/" in name or
            name.endswith("~") or "/.git/" in name):
        return False
    dirs = (
        "opt/enfoque/canfoque-pilot.AppImage",
        "usr/local/bin/enfoque-",
        "usr/libexec/xfce4-screensaver/enfoque-",
        "usr/local/sbin/enfoque-",
        "usr/local/lib/enfoque-",
        "usr/local/libexec/enfoque-",
        "usr/lib/cups/filter/enfoque-",
        "usr/share/applications/enfoque-",
        "usr/share/applications/screensavers/enfoque-",
        "usr/share/backgrounds/enfoque-os/",
        "usr/share/enfoque-monitora/",
        "etc/opt/chrome/policies/managed/40-enfoque-monitora.json",
        "etc/opt/chrome/policies/managed/82-enfoque-thermal-print.json",
        "etc/enfoque-os/drivers/",
        "etc/udev/rules.d/72-enfoque-",
        "etc/udev/rules.d/88-enfoque-",
        "etc/udev/rules.d/89-enfoque-",
        "etc/xdg/mimeapps.list",
        "etc/X11/xorg.conf.d/90-enfoque-tela-ligada.conf",
        "etc/X11/Xsession.d/45enfoque-visual",
        "usr/share/icons/EnfoqueFluent/",
        "usr/share/icons/windows-modern/",
        "usr/share/themes/EnfoqueModern/",
        "usr/share/themes/Aerobird-",
        "usr/share/doc/enfoque-os/",
        "usr/share/plymouth/themes/enfoque-os/",
        "usr/share/keyrings/enfoque-os-archive-keyring.gpg",
        "usr/lib/systemd/user/enfoque-",
        "etc/systemd/system/enfoque-",
        "etc/systemd/system/anydesk.service.d/20-enfoque-x11.conf",
        "etc/xdg/autostart/enfoque-",
        "etc/skel/",
        "etc/logrotate.d/enfoque-",
        "etc/sysctl.d/90-enfoque",
        "etc/systemd/journald.conf.d/90-enfoque",
        "etc/default/grub.d/90-enfoque",
        "etc/enfoque-os/lojas-ip.json",
        "etc/enfoque-os/firewall.nft",
        "etc/tmpfiles.d/enfoque-remote.conf",
        "etc/xdg/xfce4/panel/docklike.rc",
        "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml",
        "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-desktop.xml",
        "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml",
        "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfwm4.xml",
        "etc/xdg/xfce4/kiosk/kioskrc",
        "etc/ssh/sshd_config.d/95-enfoque-suporte.conf",
        "etc/enfoque-ssh/vps-known-hosts",
        "etc/sudoers.d/97-enfoque-ti",
        "etc/apt/sources.list.d/enfoque-os.sources",
        "etc/apt/apt.conf.d/90enfoque",
        "etc/apt/apt.conf.d/91enfoque",
        "etc/lightdm/lightdm-gtk-greeter.conf.d/50-enfoque",
        "etc/polkit-1/rules.d/60-enfoque",
        "usr/share/polkit-1/actions/org.enfoque.os.",
    )
    return (
        name == "etc/enfoque-os-release"
        or name == "usr/share/xsessions/enfoque-kiosk.desktop"
        or any(name.startswith(prefix) for prefix in dirs)
        or (name.startswith("usr/share/icons/hicolor/")
            and "/apps/enfoque-" in name)
    )


def manifest():
    paths = []
    for path in sorted(TREE.rglob("*")):
        if path.is_file() and (
            path.name.lower() in ("agent.json", "identity.json", ".env", "private.key", "id_ed25519")
            or (path.name.lower() == "br.txt" and "n960k-tef-inativa" in path.parts)
        ):
            raise ValueError("Sensitive file in ISO overlay: " + str(path))
        if path.is_symlink():
            raise ValueError("Unexpected symlink in source overlay: " + str(path))
        if not path.is_file():
            continue
        rel = path.relative_to(TREE).as_posix()
        if managed(rel):
            paths.append((rel, path))
    if len(paths) < 70:
        raise RuntimeError("Suspiciously small Enfoque package")
    required = (
        "etc/enfoque-os-release",
        "etc/polkit-1/rules.d/60-enfoque-local-settings.rules",
        "etc/systemd/system/anydesk.service.d/20-enfoque-x11.conf",
        "usr/local/sbin/enfoque-anydesk-x11-ready",
        "usr/local/sbin/enfoque-anydesk-maintenance",
        "opt/enfoque/canfoque-pilot.AppImage",
        "usr/local/bin/enfoque-canfoque",
        "usr/local/bin/enfoque-meu-computador",
        "usr/local/lib/enfoque-my-computer/info.py",
        "usr/share/applications/enfoque-meu-computador.desktop",
        "usr/share/icons/EnfoqueFluent/scalable/apps/enfoque-my-computer.svg",
        "usr/share/icons/EnfoqueFluent/scalable/apps/enfoque-computer-small.svg",
        "usr/share/icons/windows-modern/index.theme",
        "usr/share/themes/Aerobird-Sky-hdpi/gtk-3.0/gtk.css",
        "usr/share/themes/Aerobird-Sky-hdpi/xfwm4/themerc",
        "usr/lib/cups/filter/enfoque-bematech-fit",
        "usr/local/sbin/enfoque-canfoque-firstboot",
        "usr/local/sbin/enfoque-print-pages",
        "usr/local/lib/enfoque-printer-meter/collector.py",
        "usr/local/lib/enfoque-printer-meter/snmp.py",
        "usr/local/sbin/enfoque-print-cups-setup",
        "usr/local/sbin/enfoque-ipp-recovery",
        "usr/local/sbin/enfoque-printer-lan",
        "etc/systemd/system/enfoque-printer-lan.service",
        "etc/systemd/system/enfoque-printer-lan.timer",
        "etc/systemd/system/enfoque-ipp-recovery.service",
        "etc/systemd/system/enfoque-ipp-recovery.timer",
        "usr/share/applications/enfoque-canfoque.desktop",
        "etc/systemd/system/enfoque-canfoque-firstboot.timer",
        "etc/systemd/system/enfoque-print-pages.timer",
        "etc/systemd/system/enfoque-print-cups-setup.timer",
        "etc/xdg/xfce4/kiosk/kioskrc",
        "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml",
        "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-desktop.xml",
        "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml",
        "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfwm4.xml",
        "usr/local/bin/enfoque-animacoes-piloto",
        "usr/local/bin/enfoque-animacoes-desativar",
        "usr/local/lib/enfoque-animations/picom-pilot.conf",
        "etc/xdg/autostart/enfoque-animacoes-piloto.desktop",
        "usr/local/sbin/enfoque-update",
        "usr/local/sbin/enfoque-update-control",
        "usr/local/sbin/enfoque-update-nextboot",
        "usr/local/sbin/enfoque-recovery-image",
        "etc/systemd/system/enfoque-update-nextboot.timer",
        "etc/systemd/system/enfoque-update-nextboot.service",
        "etc/systemd/system/enfoque-update-control.service",
        "etc/systemd/system/enfoque-update-control.timer",
        "etc/systemd/system/enfoque-firewall.service",
        "etc/enfoque-os/firewall.nft",
        "usr/local/bin/enfoque-proteger-tela",
        "usr/local/bin/enfoque-screensaver-watchdog",
        "usr/local/bin/enfoque-tela-de-bloqueio",
        "usr/local/sbin/enfoque-tela-ativa",
        "usr/local/sbin/enfoque-monitora-provision",
        "usr/share/enfoque-monitora/monitora-1.1.0.crx",
        # N960K TEF files are embedded but deliberately NOT enabled in Chrome.
        "usr/share/enfoque-monitora/n960k-tef-inativa/manifest.json",
        "usr/share/enfoque-monitora/n960k-tef-inativa/n960k-discovery-worker.js",
        "usr/share/enfoque-monitora/n960k-tef-inativa/n960k-boot-ready.js",
        "usr/share/enfoque-monitora/n960k-tef-inativa/n960k-pdv.js",
        "usr/share/enfoque-monitora/n960k-tef-inativa/n960k-background.js",
        "usr/share/enfoque-monitora/n960k-tef-inativa/n960k-logic.js",
        "usr/share/enfoque-monitora/n960k-tef-inativa/n960k-discovery-watch.js",
        "usr/share/enfoque-monitora/n960k-tef-inativa/n960k-discovery.js",
        "usr/local/lib/enfoque-n960k/N960K-Local-Bridge.py",
        "usr/local/lib/enfoque-n960k/N960K-HID-Headless.py",
        "usr/local/lib/enfoque-n960k/Enfoque-N960K-Discovery.py",
        "usr/lib/systemd/user/enfoque-n960k-discovery.service",
        "usr/lib/systemd/user/enfoque-n960k-bridge.service",
        "usr/local/bin/enfoque-n960k-session-start",
        "etc/xdg/autostart/enfoque-n960k-servicos.desktop",
        "etc/udev/rules.d/72-enfoque-n960k.rules",
        "etc/opt/chrome/policies/managed/40-enfoque-monitora.json",
        "etc/xdg/mimeapps.list",
        "etc/opt/chrome/policies/managed/82-enfoque-thermal-print.json",
        "etc/enfoque-os/drivers/catalog.json",
        "etc/udev/rules.d/88-enfoque-printer-autodetect.rules",
        "etc/udev/rules.d/89-enfoque-plugplay.rules",
        "usr/local/sbin/enfoque-thermal-print",
        "usr/local/sbin/enfoque-thermal-chrome",
        "usr/local/sbin/enfoque-plugplay",
        "usr/local/sbin/enfoque-printer-autosetup",
        "usr/local/lib/enfoque-printer-library/lookup.py",
        "etc/enfoque-os/drivers/printer-catalog.json",
        "etc/systemd/system/enfoque-printer-autosetup.timer",
        "usr/local/libexec/enfoque-thermal-raster-trim",
        "usr/lib/cups/filter/enfoque-thermal-raster",
        "etc/systemd/system/enfoque-thermal-print.timer",
        "etc/systemd/system/enfoque-thermal-chrome.timer",
        "etc/systemd/system/enfoque-plugplay-scan.timer",
        "etc/X11/xorg.conf.d/90-enfoque-tela-ligada.conf",
        "etc/X11/Xsession.d/45enfoque-visual",
        "etc/systemd/system/enfoque-monitora-provision.timer",
        "etc/systemd/system/enfoque-monitora-provision.service",
        "etc/xdg/autostart/enfoque-screensaver-watchdog.desktop",
        "usr/local/bin/enfoque-papel-parede-ocioso",
        "usr/libexec/xfce4-screensaver/enfoque-wallpaper-dim",
        "usr/share/applications/screensavers/enfoque-wallpaper-dim.desktop",
        "usr/local/bin/enfoque-admin-status",
        "etc/xdg/autostart/enfoque-proteger-tela.desktop",
        "usr/local/sbin/enfoque-ssh-support",
        "usr/local/sbin/enfoque-zero-touch",
        "usr/local/sbin/enfoque-tunnel",
        "usr/share/keyrings/enfoque-os-archive-keyring.gpg",
        "etc/ssh/sshd_config.d/95-enfoque-suporte.conf",
        "etc/enfoque-ssh/vps-known-hosts",
        "etc/sudoers.d/97-enfoque-ti",
        "etc/apt/sources.list.d/enfoque-os.sources",
        "etc/systemd/system/enfoque-update-check.timer",
        "etc/systemd/system/enfoque-update-apply.timer",
        "usr/local/sbin/enfoque-live-session",
        "etc/systemd/system/enfoque-live-session.service",
        "usr/local/sbin/enfoque-manutencao",
        "usr/local/sbin/enfoque-saude",
        "usr/local/sbin/enfoque-docklike-install",
        "usr/local/bin/enfoque-recuperacao",
        "etc/systemd/system/enfoque-saude.timer",
        "etc/systemd/system/enfoque-backup.timer",
        "etc/systemd/system/enfoque-limpeza.timer",
        "usr/local/bin/enfoque-rede-painel",
        "usr/local/bin/enfoque-rede-painel-migrar",
        "usr/local/sbin/enfoque-rede-painel-sessoes",
        "etc/xdg/autostart/enfoque-rede-painel.desktop",
        "usr/local/bin/enfoque-bateria-painel",
        "usr/local/bin/enfoque-bateria-migrar",
        "etc/xdg/autostart/enfoque-bateria-migrar.desktop",
        "usr/local/bin/enfoque-session-agent",
        "usr/local/lib/enfoque-session/bridge.py",
        "etc/tmpfiles.d/enfoque-remote.conf",
        "etc/xdg/autostart/enfoque-session-agent.desktop",
    )
    included = {rel for rel, _ in paths}
    for name in required:
        if name not in included:
            raise RuntimeError("Required packaged component missing: " + name)
    return paths


def create(output):
    target = Path(output).resolve()
    target.mkdir(parents=True, exist_ok=True)
    release = version()
    revision = package_revision()
    dest = target / f"{PACKAGE}_{release}-{revision}_all.deb"
    if dest.exists():
        raise FileExistsError("Package will not overwrite existing file: " + str(dest))
    # Ensure the same pinned visual inputs are used by the ISO and the APT upgrade.
    subprocess.run(["python3",str(ROOT / "scripts/stage-visual-assets.py")],
                   check=True, timeout=120)
    files = manifest()
    with tempfile.TemporaryDirectory(prefix="enfoque-package-") as tmp:
        root = Path(tmp)
        confiles = []
        for rel, source in files:
            target_file = root / rel
            target_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target_file, follow_symlinks=False)
            if (rel.startswith("etc/") and rel not in (
                    "etc/enfoque-os-release",
                    "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml")):
                confiles.append("/" + rel)
        debian = root / "DEBIAN"
        debian.mkdir()
        (debian / "control").write_text(
            f"Package: {PACKAGE}\nVersion: {release}-{revision}\n"
            "Section: admin\nPriority: optional\nArchitecture: all\n"
            "Maintainer: Enfoque TI <tecnologia@enfoquepapelaria.com.br>\n"
            f"Depends: enfoque-printer-drivers (>= {PRINTER_BANK_BASELINE}), pciutils, printer-driver-all, printer-driver-brlaser, printer-driver-c2050, printer-driver-c2esp, printer-driver-cjet, printer-driver-dymo, printer-driver-escpr, printer-driver-foo2zjs, printer-driver-fujixerox, printer-driver-gutenprint, printer-driver-hpcups, printer-driver-indexbraille, printer-driver-m2300w, printer-driver-min12xxw, printer-driver-oki, printer-driver-pnm2ppa, printer-driver-postscript-hp, printer-driver-ptouch, printer-driver-pxljr, printer-driver-sag-gdi, printer-driver-splix, foomatic-db-compressed-ppds, foomatic-db-engine, openprinting-ppds, python3, python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, apt, systemd, ca-certificates, gpgv, openssh-client, openssh-server, picom, xfce4-genmon-plugin, xfce4-appfinder, xfce4-docklike-plugin, papirus-icon-theme, arc-theme, xfce4-taskmanager, xfce4-screenshooter, galculator, brightnessctl, timeshift, rsync, restic, smartmontools, mate-polkit, pkexec, xfce4-screensaver, xdotool, nftables, network-manager, network-manager-gnome, wpasupplicant, rfkill, xdg-desktop-portal, xdg-desktop-portal-gtk, onboard, firmware-iwlwifi, firmware-realtek, firmware-atheros, firmware-brcm80211, firmware-mediatek, xarchiver, thunar-archive-plugin, 7zip, zip, unzip, bluez, bluez-obexd, blueman, pulseaudio-module-bluetooth, python3-cups, cups, cups-pk-helper, cups-ipp-utils, avahi-daemon, avahi-utils, cups-filters, ghostscript, poppler-utils, evince, xdg-utils, libcupsimage2t64, firmware-amd-graphics, firmware-intel-graphics, kmod, v4l-utils, libusb-1.0-0, udev\n"
            "Description: Enfoque OS corporate system components and updater\n"
            " Replaces custom Enfoque OS files on managed workstations using\n"
            " individually signed APT repository updates.\n",
            encoding="utf8",
        )
        (debian / "conffiles").write_text(
            "\n".join(sorted(confiles)) + "\n", encoding="utf8")
        # The official xfce4-settings package also owns xsettings.xml.
        # Divert the vendor config before unpacking our root-owned policy.
        # This avoids force-overwrite or untracked mutation of Debian's files.
        xsettings = "/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml"
        preinst = debian / "preinst"
        preinst.write_text(
            "#!/bin/sh\nset -eu\n"
            "case \"$1\" in\n"
            "  install|upgrade)\n"
            f"    current=\"$(dpkg-divert --listpackage {xsettings} 2>/dev/null || true)\"\n"
            "    if [ -z \"$current\" ]; then\n"
            f"      dpkg-divert --package enfoque-os-core --add --rename --divert {xsettings}.distrib {xsettings}\n"
            "    elif [ \"$current\" != enfoque-os-core ]; then\n"
            "      echo 'Refusing to replace XFCE policy diversion owned by another package' >&2\n"
            "      exit 1\n"
            "    fi\n"
            "    ;;\n"
            "esac\n", encoding="utf8",
        )
        preinst.chmod(0o755)
        postrm = debian / "postrm"
        postrm.write_text(
            "#!/bin/sh\nset -eu\n"
            "if [ \"$1\" = remove ] || [ \"$1\" = purge ]; then\n"
            f"  current=\"$(dpkg-divert --listpackage {xsettings} 2>/dev/null || true)\"\n"
            "  if [ \"$current\" = enfoque-os-core ]; then\n"
            f"    dpkg-divert --package enfoque-os-core --remove --rename --divert {xsettings}.distrib {xsettings}\n"
            "  fi\n"
            "fi\n", encoding="utf8",
        )
        postrm.chmod(0o755)
        postinst = debian / "postinst"
        postinst.write_text(
            "#!/bin/sh\nset -e\n"
            "if [ \"$1\" = configure ] && command -v systemctl >/dev/null 2>&1; then\n"
            "  systemctl daemon-reload >/dev/null 2>&1 || true\n"
            "  /usr/local/sbin/enfoque-rede-painel-sessoes >/dev/null 2>&1 || true\n"
            "  getent group enfoque-remote >/dev/null 2>&1 || groupadd --system enfoque-remote\n"
            "  for u in enfoque enfoque-kiosk; do if id -u \"$u\" >/dev/null 2>&1; then usermod -a -G enfoque-remote \"$u\"; fi; done\n"
            "  systemd-tmpfiles --create /etc/tmpfiles.d/enfoque-remote.conf >/dev/null 2>&1 || true\n"            "  install -d -m 0700 /var/lib/enfoque-os/print-telemetry >/dev/null 2>&1 || true\n"
            "  systemctl disable --now cups-browsed.service >/dev/null 2>&1 || true\n"
            "  systemctl try-restart enfoque-remote-agent.service >/dev/null 2>&1 || true\n"
            "  if [ -s /usr/local/lib/enfoque-docklike/libdocklike.so ]; then /usr/local/sbin/enfoque-docklike-install; fi\n"
            # Important: never create a regular account from a package postinst.
            # live-build installs this .deb into the image chroot; creating
            # enfoque-ti here consumes UID 1000, breaking Debian Live's user.
            # The disk installer explicitly provisions enfoque-ti afterward.
            "  systemctl enable enfoque-update-check.timer enfoque-update-control.timer enfoque-update-nextboot.timer enfoque-zero-touch.timer enfoque-saude.timer enfoque-backup.timer enfoque-limpeza.timer enfoque-monitora-provision.timer >/dev/null 2>&1 || true\n"
            "  systemctl disable --now enfoque-update-apply.timer >/dev/null 2>&1 || true\n"
            "  systemctl enable enfoque-firewall.service >/dev/null 2>&1 || true\n"
            "  systemctl enable bluetooth.service >/dev/null 2>&1 || true\n"
            "  systemctl enable enfoque-plugplay-scan.timer enfoque-thermal-print.timer enfoque-thermal-chrome.timer enfoque-printer-autosetup.timer >/dev/null 2>&1 || true\n"
            "  systemctl enable enfoque-canfoque-firstboot.timer enfoque-print-pages.timer enfoque-print-cups-setup.timer enfoque-ipp-recovery.timer enfoque-printer-lan.timer >/dev/null 2>&1 || true\n"
            # The user units run outside Chrome and never enable the TEF extension.
            "  systemctl --global enable enfoque-n960k-discovery.service enfoque-n960k-bridge.service >/dev/null 2>&1 || true\n"
            "  command -v udevadm >/dev/null 2>&1 && udevadm control --reload >/dev/null 2>&1 || true\n"
            "  if [ -d /run/systemd/system ] && [ ! -e /run/live/medium ]; then\n"
            "    systemctl start enfoque-monitora-provision.timer enfoque-canfoque-firstboot.timer enfoque-print-pages.timer enfoque-print-cups-setup.timer enfoque-ipp-recovery.timer enfoque-printer-lan.timer enfoque-printer-autosetup.timer >/dev/null 2>&1 || true\n"
            "    if [ -d /sys/class/bluetooth ] && [ -n \"$(ls -A /sys/class/bluetooth 2>/dev/null)\" ]; then systemctl start bluetooth.service >/dev/null 2>&1 || true; fi\n"
            "    for u in enfoque enfoque-kiosk; do if id -u \"$u\" >/dev/null 2>&1; then runuser -u \"$u\" -- env XDG_CURRENT_DESKTOP=XFCE /usr/local/bin/enfoque-pdf-padrao || echo \"AVISO: associacao PDF pendente para $u\" >&2; fi; done\n"
            "    /usr/local/sbin/enfoque-tela-ativa >/dev/null 2>&1 || true\n"
            "    /usr/local/sbin/enfoque-hostname-repair >/dev/null 2>&1 || true\n"
            "    if ! systemctl start enfoque-firewall.service; then echo \"AVISO: verifique o firewall Enfoque OS\" >&2; fi\n"
            "  fi\n"
            "  if [ ! -s /etc/enfoque-ssh/authorized_keys ]; then\n"
            "    systemctl disable --now ssh.service ssh.socket >/dev/null 2>&1 || true\n"
            "  fi\n"
            "  systemctl mask ssh.socket >/dev/null 2>&1 || true\n"
            "fi\n", encoding="utf8",
        )
        postinst.chmod(0o755)
        subprocess.run(
            ["dpkg-deb", "--root-owner-group", "--build", str(root), str(dest)],
            check=True,
        )
    print("ENFOQUE_DEB_READY", dest, dest.stat().st_size)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    create(args.output)
