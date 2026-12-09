"""Scoped password-free local settings, never blanket root access."""
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
RULE = ROOT / "config/includes.chroot/etc/polkit-1/rules.d/60-enfoque-local-settings.rules"

class LocalSettingsTest(unittest.TestCase):
    def test_rule(self):
        js = """
        const assert = require('node:assert/strict');
        const fs = require('node:fs');
        const vm = require('node:vm');
        let policy;
        vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), {
          polkit: {Result: {YES: 'yes'}, addRule: f => policy = f}
        });
        const subject = {user: 'enfoque', local: true, active: true,
          isInGroup: g => g === 'sudo'};
        const allowed = [
          'org.freedesktop.NetworkManager.settings.modify.own',
          'org.freedesktop.NetworkManager.settings.modify.system',
          'org.freedesktop.NetworkManager.network-control',
          'org.freedesktop.NetworkManager.enable-disable-network',
          'org.freedesktop.NetworkManager.enable-disable-wifi',
          'org.freedesktop.NetworkManager.wifi.scan',
          'org.opensuse.cupspkhelper.mechanism.devices-get',
          'org.opensuse.cupspkhelper.mechanism.printer-set-default',
          'org.opensuse.cupspkhelper.mechanism.printer-enable',
          'org.opensuse.cupspkhelper.mechanism.printer-local-edit',
          'org.opensuse.cupspkhelper.mechanism.printer-remote-edit',
          'org.opensuse.cupspkhelper.mechanism.printeraddremove',
          'org.opensuse.cupspkhelper.mechanism.class-edit',
          'org.freedesktop.locale1.set-locale',
          'org.freedesktop.locale1.set-keyboard',
          'org.freedesktop.timedate1.set-timezone'
        ];
        const restricted = [
          'org.freedesktop.policykit.exec',
          'org.freedesktop.systemd1.manage-units',
          'org.freedesktop.packagekit.package-install',
          'org.freedesktop.packagekit.package-install-untrusted',
          'org.freedesktop.udisks2.filesystem-mount-system',
          'org.freedesktop.udisks2.modify-device-system',
          'org.freedesktop.timedate1.set-time',
          'org.freedesktop.hostname1.set-static-hostname',
          'org.opensuse.cupspkhelper.mechanism.server-settings',
          'org.opensuse.cupspkhelper.mechanism.all-edit',
          'org.freedesktop.NetworkManager.settings.modify.global-dns',
          'org.freedesktop.NetworkManager.settings.modify.system.extra'
        ];
        for (const id of allowed) {
          assert.equal(policy({id}, subject), 'yes', id);
          for (const override of [
            {local: false}, {active: false}, {isInGroup: () => false},
            {user: 'enfoque-kiosk'}, {user: 'enfoque-tef'}
          ]) {
            assert.equal(policy({id}, {...subject, ...override}), undefined, id);
          }
        }
        for (const id of restricted) assert.equal(policy({id}, subject), undefined, id);
        """
        subprocess.run(["node", "-e", js, str(RULE)], check=True)

    def test_packaging(self):
        script = (ROOT / "scripts/build-update-package.py").read_text()
        self.assertIn('"etc/polkit-1/rules.d/60-enfoque"', script)
        self.assertIn('"etc/polkit-1/rules.d/60-enfoque-local-settings.rules"', script)
        self.assertIn("cups-pk-helper", script)
        self.assertIn("cups-pk-helper", (ROOT / "config/package-lists/enfoque-base.list.chroot").read_text())

if __name__ == "__main__":
    unittest.main()
