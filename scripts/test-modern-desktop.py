#!/usr/bin/env python3
"""Run inside isolated Xvfb + session bus; no production devices or services."""
import importlib.util
import os
import shlex
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# AnyDesk is installed by the ISO chroot hook, not in this host-test container.
# Provide a real, harmless desktop entry in an isolated XDG data directory.
# Do not install or launch the real remote-support application in CI.
fixture = tempfile.TemporaryDirectory(prefix="enfoque-tray-test-")
fixture_root = Path(fixture.name)
apps = fixture_root / "applications"
apps.mkdir()
marker = fixture_root / "activated"
launcher = fixture_root / "anydesk-fixture"
launcher.write_text("#!/bin/sh\nprintf ok > " + shlex.quote(str(marker)) + "\n")
launcher.chmod(0o755)
(apps / "anydesk.desktop").write_text(
    "[Desktop Entry]\nType=Application\nName=AnyDesk CI fixture\n"
    f"Exec={launcher}\nIcon=application-x-executable\nTerminal=false\n")
os.environ["XDG_DATA_HOME"] = str(fixture_root)
import gi
gi.require_version("Gtk","3.0")
from gi.repository import Gtk, Gio, GLib, Gdk

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("tray",ROOT/"config/includes.chroot/usr/local/lib/enfoque-background/tray.py")
tray=importlib.util.module_from_spec(spec);spec.loader.exec_module(tray)
failures=[]
class Owner:
    def header(self,*args):
        return Gtk.Label(label="Em segundo plano")
window=Gtk.Window()
with patch.object(tray.subprocess, "run", return_value=SimpleNamespace(returncode=1)) as probe:
    drawer=tray.BackgroundDrawer(Owner(),window)
    probe.assert_called_once()
assert not drawer.legacy_shortcuts, "Inactive AnyDesk shown in drawer"
assert not hasattr(drawer, "legacy"), "Removed XEmbed integration was restored"
window.show_all()
bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
xml=Gio.DBusNodeInfo.new_for_xml("""<node><interface name="org.kde.StatusNotifierItem">
<property name="IconName" type="s" access="read"/><property name="Title" type="s" access="read"/>
<property name="Status" type="s" access="read"/>
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
</interface></node>""")
activations=[]
def method(conn,sender,path,interface,name,args,invocation):
    activations.append(name);invocation.return_value(None)
def prop(conn,sender,path,interface,name):
    return GLib.Variant("s",{"Title":"Enfoque SNI test","IconName":"network-wireless","Status":"Active"}[name])
reg=bus.register_object("/StatusNotifierItem",xml.interfaces[0],method,prop,None)
def register():
    bus.call("org.kde.StatusNotifierWatcher","/StatusNotifierWatcher",
             "org.kde.StatusNotifierWatcher","RegisterStatusNotifierItem",
             GLib.Variant("(s)",("/StatusNotifierItem",)),None,Gio.DBusCallFlags.NONE,1500,None,None)
    return False
GLib.timeout_add(150,register)
def assert_ui():
    try:
        assert len(drawer.items)==1, "SNI item not registered"
        item=next(iter(drawer.items.values()))
        assert item["props"].get("Title")=="Enfoque SNI test",item
        assert not drawer.empty.get_visible(),"Empty label still visible"
        class Event:
            button=1;x_root=10;y_root=10
        drawer.activate(item["button"],Event(),next(iter(drawer.items)))
        # Slider visible only with both a battery and adjustable backlight.
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);power=root/"power";lights=root/"backlight"
            power.mkdir();lights.mkdir()
            assert tray.laptop_backlight(power,lights) is None
            battery=power/"BAT0";battery.mkdir()
            (battery/"type").write_text("Battery");(battery/"present").write_text("1")
            assert tray.laptop_backlight(power,lights) is None
            screen=lights/"intel_backlight";screen.mkdir()
            (screen/"max_brightness").write_text("200");(screen/"brightness").write_text("100")
            assert tray.laptop_backlight(power,lights)==("intel_backlight",50)
            previous=tray.laptop_backlight
            tray.laptop_backlight=lambda:("intel_backlight",50)
            drawer.prepare();window.show_all()
            assert drawer.brightness_box.get_visible(),"Notebook slider hidden"
            tray.laptop_backlight=lambda:None
            drawer.prepare();window.show_all()
            assert not drawer.brightness_box.get_visible(),"Desktop has a brightness slider"
            tray.laptop_backlight=previous
        # The 1.0.15+ drawer uses a launcher for active legacy applications,
        # never embeds foreign X11 windows. Simulate the running-process probe
        # while exercising the actual Gio lookup, GTK button and desktop launch.
        with patch.object(tray.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as probe:
            drawer.install_legacy_shortcuts()
            drawer.install_legacy_shortcuts()
            probe.assert_called_once()
            assert probe.call_args.args[0][-1] == "/usr/bin/anydesk --tray"
        assert set(drawer.legacy_shortcuts) == {"anydesk"}
        shortcut=drawer.legacy_shortcuts["anydesk"]
        assert shortcut.get_tooltip_text() == "AnyDesk - abrir aplicativo"
        drawer.changed()
        shortcut.emit("clicked")
        assert not window.get_visible(), "Drawer stays open after shortcut activation"
    except Exception as exc:
        failures.append(str(exc))
    GLib.timeout_add(1200,finish)
    return False
def finish():
    try:
        assert activations==["Activate"],activations
        assert marker.exists() and marker.read_text()=="ok", "AnyDesk desktop shortcut did not launch fixture"
    except Exception as exc:
        failures.append(str(exc))
    Gtk.main_quit()
    return False
GLib.timeout_add(1300,assert_ui)
GLib.timeout_add_seconds(8,lambda: (failures.append("Timeout"),Gtk.main_quit(),False)[-1])
Gtk.main()
if failures:
    raise SystemExit("FAILED: "+"; ".join(failures))
fixture.cleanup()
print("PASS: real SNI registration/activation, active/inactive AnyDesk shortcut and launch, notebook/desktop slider visibility; no XEmbed")
