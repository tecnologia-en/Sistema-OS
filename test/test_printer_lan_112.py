"""Release 1.0.12: DHCP changes, verified discovery and release synchronization."""
from importlib.machinery import SourceFileLoader
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
S=SourceFileLoader("lan112",str(ROOT/"config/includes.chroot/usr/local/sbin/enfoque-printer-lan")).load_module()
V=SourceFileLoader("version112",str(ROOT/"scripts/sync-release-version.py")).load_module()
D=SourceFileLoader("sync112",str(ROOT/"scripts/sync-github-release.py")).load_module()
C="""Listen localhost:631
Listen 192.168.0.2:631
Listen /run/cups/cups.sock
Browsing Off
<Location />
  Order deny,allow
  Deny from all
  Allow from localhost
  Allow from 192.168.0.0/24
</Location>
<Location /admin>
  AuthType Default
  Require user @SYSTEM
  Order deny,allow
  Deny from all
  Allow from localhost
</Location>
<Location /admin/conf>
  Order deny,allow
  Deny from all
  Allow from localhost
</Location>
<Location /admin/log>
  Order deny,allow
  Deny from all
  Allow from localhost
</Location>
"""
F="""add table inet enfoque_guard
add rule inet enfoque_guard input ip saddr 192.168.0.0/24 ip daddr 192.168.0.2 tcp dport 631 accept
"""
ID="f7dee04b-b6f6-32d6-5564-44f794023086"
URI=f"dnssd://Pantum%20%40%20bancada._ipp._tcp.local/cups?uuid={ID}"

class PrinterLan112(unittest.TestCase):
    def test_dhcp_rebind_idempotent_and_private(self):
        r=S.lan_rule(C,F)
        c,f=S.render(C,F,r,"enp2s0","192.168.0.129")
        self.assertIn("Listen 192.168.0.129:631",c)
        self.assertNotIn("Listen 192.168.0.2:631",c)
        self.assertIn("Browsing Yes",c)
        self.assertIn("BrowseLocalProtocols dnssd",c)
        self.assertIn('iifname "enp2s0" ip saddr 192.168.0.0/24 ip daddr 192.168.0.129 tcp dport 631 accept',f)
        self.assertEqual((c,f),S.render(c,f,S.lan_rule(c,f),"enp2s0","192.168.0.129"))
        with self.assertRaises(ValueError): S.render(c,f,S.lan_rule(c,f),"enp2s0","192.168.1.129")
    def test_no_share_or_broad_acl_fails_closed(self):
        self.assertIsNone(S.lan_rule(C,""))
        for c,f in [(C.replace("Listen localhost:631","Port 631"),F),
                    (C.replace("Allow from localhost","Allow from all"),F),
                    (C,F+F)]:
            with self.subTest(c=c,f=f),self.assertRaises(ValueError):S.lan_rule(c,f)
    def test_unique_current_interface(self):
        net=S.approved_network("192.168.0.0/24")
        d={"ifname":"enp2s0","address":"00:f1:f3:a6:1d:d2","addr_info":[{"local":"192.168.0.129","prefixlen":24,"scope":"global"}]}
        self.assertEqual(S.select_address([d],net),("enp2s0","192.168.0.129","00:f1:f3:a6:1d:d2"))
        with self.assertRaises(ValueError):S.select_address([d,dict(d,ifname="enp3s0")],net)
        with self.assertRaises(ValueError):S.select_address([d],net,"enp3s0")
    def test_stable_discovery_requires_exact_uuid_and_local_service(self):
        self.assertEqual(S.stable_uri("network "+URI+"\nnetwork ipp://192.168.0.2:631/ipp",ID),URI)
        for bad in (URI.replace(ID,"deadbeef-0000-0000-0000-000000000000"),URI.replace(".local/",".example.com/"),URI+"\nnetwork "+URI.replace("bancada","outro")):
            with self.assertRaises(ValueError):S.stable_uri("network "+bad,ID)
    def test_client_enrollment_preserves_existing_queue_and_does_not_enable(self):
        calls=[]
        def run(*a,**kw):
            calls.append(a)
            response=mock.Mock(returncode=0,stdout="")
            if a==("lpinfo","-v"):response.stdout="network "+URI
            if a==("lpstat","-v","Pantum_Rede"):response.stdout="device for Pantum_Rede: ipp://192.168.0.2:631/printers/Pantum"
            if a==("lpstat","-p","Pantum_Rede"):response.stdout="printer Pantum_Rede is idle"
            return response
        with mock.patch.object(S,"run",side_effect=run),mock.patch.object(S,"avahi"),mock.patch.object(S,"destination",return_value=("192.168.0.129","Pantum")),mock.patch.object(S,"probe",return_value=ID):
            S.enroll_client("Pantum_Rede","ipp://bancada.local:631/printers/Pantum")
        self.assertIn(("lpadmin","-p","Pantum_Rede","-v",URI),calls)
        self.assertFalse(any("-E" in a for a in calls))
    def test_version_sync_from_single_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in [V.RELEASE,*V.TITLES]:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text((ROOT/name).read_text())
            self.assertEqual(V.synchronize(root,new="1.0.99"),"1.0.99")
            self.assertEqual(V.synchronize(root,check=True),"1.0.99")
            p=root/next(iter(V.TITLES));p.write_text(p.read_text().replace("1.0.99","1.0.12"))
            with self.assertRaises(ValueError):V.synchronize(root,check=True)
            V.synchronize(root);self.assertEqual(V.synchronize(root,check=True),"1.0.99")
    def test_driver_bank_compatible_floor(self):
        D.validate_printer_dependency("python3, enfoque-printer-drivers (>= 1.0.0-1), cups","1.0.12-1")
        with self.assertRaises(ValueError):D.validate_printer_dependency("enfoque-printer-drivers (>= 1.0.13-1)","1.0.12-1")
        with self.assertRaises(ValueError):D.validate_printer_dependency("cups","1.0.12-1")
if __name__=="__main__":unittest.main()
