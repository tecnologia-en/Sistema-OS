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
class Netboot(unittest.TestCase):
    def test_usb_unchanged(self):
        self.assertFalse(installer.verify_network_media('boot=live components'))
    def test_network_without_hash_and_streaming_denied(self):
        for arg in ('fetch=http://10.0.2.2/filesystem.squashfs','httpfs=http://10.0.2.2/filesystem.squashfs','netboot=nfs','enfoque.netboot.sha256='+'0'*64):
            with self.assertRaises(RuntimeError): installer.verify_network_media(arg)
    def test_hash_and_ram_required(self):
        with tempfile.TemporaryDirectory() as d:
            img=pathlib.Path(d)/'filesystem.squashfs';img.write_bytes(b'fixture')
            cmd='boot=live fetch=http://10.0.2.2/filesystem.squashfs enfoque.netboot.sha256='+hashlib.sha256(b'fixture').hexdigest()
            with patch.object(installer,'run',return_value=SimpleNamespace(stdout='ramfs\n')):
                self.assertTrue(installer.verify_network_media(cmd,img))
                img.write_bytes(b'corrupt')
                with self.assertRaisesRegex(RuntimeError,'SHA-256'): installer.verify_network_media(cmd,img)
            with patch.object(installer,'run',return_value=SimpleNamespace(stdout='ext4\n')):
                with self.assertRaisesRegex(RuntimeError,'RAM'): installer.verify_network_media(cmd,img)
    def test_verification_precedes_format(self):
        source=(ROOT/'config/includes.chroot/usr/local/sbin/enfoque-install-system').read_text().split('def install(disk, confirmation',1)[1].split('def main():',1)[0]
        self.assertLess(source.index('verify_network_media()'),source.index('prepare_target(disk)'))
if __name__=='__main__':unittest.main()
