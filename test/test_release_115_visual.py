"""Approved 1.0.15 desktop preview: release paths, battery states and focus."""
import ast
import base64
import hashlib
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import Mock
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
TREE=ROOT/'config/includes.chroot'
BIN=TREE/'usr/local/bin'
STATUS=TREE/'usr/share/icons/EnfoqueFluent/scalable/status'

def load(path,name):
    loader=importlib.machinery.SourceFileLoader(name,str(path))
    spec=importlib.util.spec_from_loader(name,loader)
    mod=importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod

class Visual115(unittest.TestCase):
    def test_charge_icon_keeps_same_battery_level_and_real_state(self):
        battery=load(BIN/'enfoque-bateria-painel','battery115')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            bat=root/'BAT0';bat.mkdir()
            ac=root/'AC';ac.mkdir()
            for p,v in [(bat/'type','Battery'),(bat/'present','1'),(ac/'type','Mains'),(ac/'online','1')]:
                p.write_text(v)
            for percentage,level in [(5,0),(20,1),(40,2),(60,3),(100,4)]:
                (bat/'capacity').write_text(str(percentage))
                for state in ['Charging','Discharging','Full','Not charging']:
                    (bat/'status').write_text(state)
                    name=f'enfoque-battery-{level}'+('-charging' if state=='Charging' else '')+'.svg'
                    self.assertIn('/usr/share/icons/EnfoqueFluent/scalable/status/'+name,battery.battery_markup(root))
                    svg=ET.parse(STATUS/name).getroot()
                    ns='{http://www.w3.org/2000/svg}'
                    self.assertTrue(list(svg.iter(ns+'rect')))
                    self.assertEqual(any(p.get('paint-order')=='stroke' for p in svg.iter(ns+'path')),state=='Charging')
            (bat/'present').write_text('0')
            self.assertEqual(battery.battery_markup(root),'')
    def test_mascot_is_exact_pilot_asset(self):
        root=ET.parse(TREE/'usr/share/icons/hicolor/scalable/apps/enfoque-start.svg').getroot()
        image=root.find('{http://www.w3.org/2000/svg}image')
        data=base64.b64decode(image.get('{http://www.w3.org/1999/xlink}href').split(',',1)[1],validate=True)
        self.assertEqual(data[:8],b'\x89PNG\r\n\x1a\n')
        self.assertEqual(hashlib.sha256(data).hexdigest()[:12],'14cacf1cd6b1')
    def test_popup_never_presents_or_embeds_xembed(self):
        shell=(BIN/'enfoque-desktop-shell').read_text()
        tray=(TREE/'usr/local/lib/enfoque-background/tray.py').read_text()
        ast.parse(shell);ast.parse(tray)
        self.assertIn('Gtk.WindowType.POPUP if name=="background"',shell)
        self.assertIn('win.set_accept_focus(False)',shell)
        self.assertIn('win.set_focus_on_map(False)',shell)
        self.assertIn('self._watch_background(win)\n        else:\n            win.present()',shell)
        self.assertNotIn('Gtk.Socket(',tray)
        self.assertNotIn('self.window.present()',tray)
        self.assertIn('org.kde.StatusNotifierWatcher',tray)
        self.assertIn('Gio.DesktopAppInfo.new("anydesk.desktop")',tray)
        self.assertIn('scale.handler_block(self.scale_handler)',tray)
        self.assertNotIn('visual-preview-feira1',shell)
        self.assertNotIn('/home/enfoque/',tray)
    def test_toggle_existing_window_closes_before_redisplay(self):
        tree=ast.parse((BIN/'enfoque-desktop-shell').read_text())
        klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='DesktopShell')
        method=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=='toggle')
        ns={}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'<toggle>','exec'),ns)
        for name in ('menu','background'):
            win=Mock();win.get_visible.return_value=True
            obj=SimpleNamespace(windows={name:win},hide_all=Mock())
            ns['toggle'](obj,name)
            obj.hide_all.assert_called_once()
            win.show_all.assert_not_called()
            win.present.assert_not_called()
    def test_preview_migration_preserves_other_launcher_fields(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d);config=home/'.config';preview=config/'enfoque-os/visual-preview-feira1'
            preview.mkdir(parents=True)
            launcher=config/'xfce4/panel/launcher-1/enfoque-menu.desktop'
            launcher.parent.mkdir(parents=True)
            launcher.write_text(f'Name=Custom name\nIcon={preview}/icons/enfoque-start-mascote.png\n')
            autostart=config/'autostart/enfoque-desktop-shell.desktop';autostart.parent.mkdir()
            autostart.write_text(f'Exec={preview}/enfoque-desktop-shell daemon\n')
            rc=config/'xfce4/panel/genmon-13.rc';rc.write_text(f'Command={preview}/enfoque-bateria-painel\nUpdatePeriod=12345\n')
            css=config/'gtk-3.0/gtk.css';css.parent.mkdir();css.write_text('/* custom CSS */')
            env={**os.environ,'HOME':str(home)}
            for _ in range(2):
                subprocess.run(['python3',str(BIN/'enfoque-visual-migrate')],env=env,check=True)
            self.assertEqual(launcher.read_text(),'Name=Custom name\nIcon=enfoque-start\n')
            self.assertEqual(rc.read_text(),'Command=/usr/local/bin/enfoque-bateria-painel\nUpdatePeriod=12345\n')
            self.assertFalse(autostart.exists())
            self.assertTrue((preview/'backup/official-1.0.15/autostart__enfoque-desktop-shell.desktop').exists())
            self.assertEqual(css.read_text(),'/* custom CSS */')
    def test_all_themes_have_silhouette_glow(self):
        for css in (TREE/'usr/share/themes').glob('Aerobird-*-hdpi/gtk-3.0/enfoque-panel.css'):
            text=css.read_text()
            self.assertIn('-gtk-icon-shadow: -1px',text)
            self.assertIn('-gtk-icon-transform: scale(1.16)',text)
            self.assertIn('-gtk-icon-transform: scale(.92)',text)
        for rel in ('etc/skel/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml','etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml'):
            root=ET.parse(TREE/rel).getroot()
            prop=root.find("./property[@name='panels']/property[@name='panel-1']/property[@name='background-rgba']")
            self.assertEqual(float(prop.findall('value')[-1].get('value')),0.76)

if __name__=='__main__': unittest.main()
