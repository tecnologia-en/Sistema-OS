import hashlib
import importlib.machinery
import importlib.util
import pathlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
loader=importlib.machinery.SourceFileLoader('enfoque_netboot_installer',str(ROOT/'config/includes.chroot/usr/local/sbin/enfoque-install-system'))
spec=importlib.util.spec_from_loader(loader.name,loader); installer=importlib.util.module_from_spec(spec);loader.exec_module(installer)
spec=importlib.util.spec_from_file_location('netboot_package',ROOT/'scripts/package-netboot.py'); packager=importlib.util.module_from_spec(spec);spec.loader.exec_module(packager)
SOURCE='10.0.2.2:/srv/enfoque-netboot'
OPTIONS='ro,vers=3,proto=tcp,hard,timeo=50,retrans=3'
DIGEST=hashlib.sha256(b'fixture').hexdigest()
CMD=f'boot=live netboot=nfs nfsroot={SOURCE} enfoque.netboot.sha256={DIGEST}'
class Netboot(unittest.TestCase):
    def test_usb_unchanged(self):
        self.assertFalse(installer.verify_network_media('boot=live components'))
    def test_old_modes_and_missing_hash_denied(self):
        for arg in ('fetch=http://10.0.2.2/filesystem.squashfs','httpfs=http://10.0.2.2/filesystem.squashfs','netboot=nfs','enfoque.netboot.sha256='+'0'*64,CMD+' toram',CMD+' fetch=http://x/file'):
            with self.assertRaises(RuntimeError): installer.verify_network_media(arg)
    def test_hash_and_readonly_hard_nfs_required(self):
        with tempfile.TemporaryDirectory() as d:
            img=pathlib.Path(d)/'filesystem.squashfs';img.write_bytes(b'fixture')
            with patch.object(installer,'run',return_value=SimpleNamespace(stdout=f'{SOURCE} nfs {OPTIONS}\n')):
                self.assertTrue(installer.verify_network_media(CMD,img))
                img.write_bytes(b'corrupt')
                with self.assertRaisesRegex(RuntimeError,'SHA-256'): installer.verify_network_media(CMD,img)
            for mount in ('/dev/sda1 ext4 ro',f'{SOURCE} nfs rw,vers=3,proto=tcp,hard',f'{SOURCE} nfs ro,vers=3,proto=tcp,soft','10.0.2.3:/srv/enfoque-netboot nfs '+OPTIONS):
                with patch.object(installer,'run',return_value=SimpleNamespace(stdout=mount)):
                    with self.assertRaisesRegex(RuntimeError,'NFSv3'): installer.verify_network_media(CMD,img)
    def test_verification_precedes_format_and_extraction_is_bounded(self):
        source=(ROOT/'config/includes.chroot/usr/local/sbin/enfoque-install-system').read_text().split('def install(disk, confirmation',1)[1].split('def main():',1)[0]
        self.assertLess(source.index('verify_network_media()'),source.index('prepare_target(disk)'))
        self.assertIn('"-data-queue", "16", "-frag-queue", "16"',source)
    def test_boot_menu_only_lite(self):
        menu=packager.boot_script('10.0.2.2',8080,DIGEST)
        self.assertIn('netboot=nfs nfsroot='+SOURCE,menu)
        self.assertIn('nfsopts=vers=3,tcp,hard',menu)
        self.assertNotIn('fetch=',menu)
        self.assertNotIn('toram',menu)
        self.assertIn('systemd.mask=NetworkManager.service',menu)
        with self.assertRaises(ValueError): packager.boot_script('10.0.2.2',8080,DIGEST,'/../bad')
if __name__=='__main__':unittest.main()
