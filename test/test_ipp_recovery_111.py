import datetime as dt
import gzip
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
loader=importlib.machinery.SourceFileLoader("recovery",str(ROOT/"config/includes.chroot/usr/local/sbin/enfoque-ipp-recovery"))
spec=importlib.util.spec_from_loader(loader.name,loader)
m=importlib.util.module_from_spec(spec);loader.exec_module(m)
NOW=int(dt.datetime(2026,12,2,12,30,20,tzinfo=dt.timezone.utc).timestamp())
CHANGED=int(dt.datetime(2026,12,1,21,28,17,tzinfo=dt.timezone.utc).timestamp())
LINE="W [01/Dec/2026:18:28:17 -0300] [Job 661] Backend ipp returned status 4 (stop printer)"
ACCESS='localhost [01/Dec/2026:18:28:00 -0300] Print-Job successful-ok'
NAME="Canon_GX7100_Ilha"

class FakeCups:
    def __init__(self):
        self.p={"printer-state":5,"printer-state-reasons":["paused","media-jam-error","marker-supply-low-warning"],
                "printer-state-change-time":CHANGED,"printer-is-accepting-jobs":True,
                "device-uri":"ipp://192.168.0.31/ipp/print","printer-error-policy":"retry-job"}
        self.jobs={661:{"job-printer-uri":"ipp://localhost/printers/"+NAME,"job-state":3,"job-state-reasons":"printer-stopped"},
                   662:{"job-printer-uri":"ipp://localhost/printers/"+NAME,"job-state":3,"job-state-reasons":"none"},
                   663:{"job-printer-uri":"ipp://localhost/printers/"+NAME,"job-state":4,"job-state-reasons":"job-hold-until-specified"},
                   4:{"job-printer-uri":"ipp://localhost/printers/Elgin","job-state":3}}
        self.actions=[]
    def getPrinterAttributes(self,*args,**kw): return self.p.copy()
    def getJobAttributes(self,j,**kw): return self.jobs[j].copy()
    def setJobHoldUntil(self,j,hold):
        self.actions.append(("hold",j,hold));self.jobs[j]["job-state"]=4
    def enablePrinter(self,name):
        self.actions.append(("enable",name));self.p["printer-state"]=3
    def setPrinterErrorPolicy(self,name,policy):
        self.actions.append(("policy",name,policy));self.p["printer-error-policy"]=policy

class Recovery(unittest.TestCase):
    def run_case(self,c=None,errors=None,access=None,attempts=None,access_check=None):
        c=c or FakeCups()
        save=Mock()
        result=m.recover(c,NAME,[LINE] if errors is None else errors,
                         [ACCESS] if access is None else access,
                         {} if attempts is None else attempts,save,NOW,access_check)
        return result,c,save
    def test_old_stop_with_physical_error_and_low_ink(self):
        ok,c,save=self.run_case()
        self.assertTrue(ok);save.assert_called_once()
        self.assertEqual(c.actions,[("hold",661,"indefinite"),("enable",NAME)])
        self.assertEqual(c.jobs[662]["job-state"],3)
        self.assertEqual(c.jobs[663]["job-state"],4)
    def test_any_local_backend_even_when_offline(self):
        for backend,uri in (("usb","usb://ELGIN/i9"),("socket","socket://192.168.1.8"),
                            ("lpd","lpd://192.168.1.7/lp"),("dnssd","dnssd://printer._ipp._tcp.local/"),
                            ("ipp","ipp://printserver.local/printers/other"),("vendor","vendor://model")):
            c=FakeCups();c.p["device-uri"]=uri;c.p["printer-state-reasons"]=["paused","offline-report"]
            with self.subTest(backend=backend):
                self.assertTrue(self.run_case(c=c,errors=[LINE.replace("Backend ipp","Backend "+backend)])[0])
    def test_filter_failure(self):
        self.assertTrue(self.run_case(errors=[LINE.replace("Backend ipp returned status 4 (stop printer)",
                                                           "Job stopped due to filter errors; please consult the error_log file.")])[0])
    def test_manual_pause_or_reject(self):
        for op in ("Pause-Printer","Pause-Printer-After-Current-Job","Disable-Printer","Reject-Jobs","CUPS-Reject-Jobs"):
            ok,c,save=self.run_case(access=[ACCESS,f'localhost - root [01/Dec/2026:18:29:00 -0300] "POST /admin/" 200 1 {op} successful-ok'])
            self.assertFalse(ok);self.assertFalse(c.actions);save.assert_not_called()
        c=FakeCups();c.p["printer-is-accepting-jobs"]=False
        self.assertFalse(self.run_case(c=c)[0]);self.assertFalse(c.actions)
    def test_missing_evidence(self):
        for lines in ([],[LINE.replace("18:28:17","18:27:03")],[LINE.replace("661","4")]):
            ok,c,_=self.run_case(errors=lines);self.assertFalse(ok);self.assertFalse(c.actions)
        self.assertFalse(self.run_case(access=[])[0])
    def test_cooldown_only_same_incident(self):
        attempts={NAME:{"job":661,"changed":CHANGED,"at":NOW-2}}
        self.assertFalse(self.run_case(attempts=attempts)[0])
        attempts={NAME:{"job":660,"changed":CHANGED-12,"at":NOW-2}}
        self.assertTrue(self.run_case(attempts=attempts)[0])
    def test_job_already_held_or_finished(self):
        for state in (4,7,8,9):
            c=FakeCups();c.jobs[661]["job-state"]=state
            self.assertTrue(self.run_case(c=c)[0]);self.assertEqual(c.actions,[("enable",NAME)])
    def test_active_job_not_replayed(self):
        c=FakeCups();c.jobs[661]["job-state"]=5
        self.assertFalse(self.run_case(c=c)[0]);self.assertFalse(c.actions)
    def test_hold_not_confirmed(self):
        c=FakeCups();c.setJobHoldUntil=lambda j,h:None
        self.assertFalse(self.run_case(c=c)[0]);self.assertFalse(c.actions)
    def test_new_job_during_hold_does_not_block_recovery(self):
        c=FakeCups();old=c.setJobHoldUntil
        def hold(j,h):
            old(j,h);c.jobs[664]={"job-printer-uri":"ipp://localhost/printers/"+NAME,"job-state":3}
        c.setJobHoldUntil=hold
        self.assertTrue(self.run_case(c=c)[0]);self.assertEqual(c.jobs[664]["job-state"],3)
    def test_manual_pause_race(self):
        c=FakeCups()
        fresh=Mock(side_effect=[[ACCESS],[ACCESS,'localhost [01/Dec/2026:18:30:05 -0300] Pause-Printer successful-ok']])
        self.assertFalse(self.run_case(c=c,access_check=fresh)[0])
        self.assertNotIn(("enable",NAME),c.actions)
    def test_retry_policy_only_idle_local_queue(self):
        c=FakeCups();c.p.update({"printer-state":3,"printer-error-policy":"stop-printer"})
        self.assertTrue(m.set_retry_policy(c,NAME,c.p));self.assertEqual(c.actions,[("policy",NAME,"retry-job")])
        self.assertFalse(m.set_retry_policy(c,NAME,c.p))
        for state in (4,5):
            c.p.update({"printer-state":state,"printer-error-policy":"stop-printer"})
            self.assertFalse(m.set_retry_policy(c,NAME,c.p))
        c.p.update({"printer-state":3,"device-uri":""})
        self.assertFalse(m.set_retry_policy(c,NAME,c.p))
    def test_rotated_compressed_logs(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"error_log").write_text("new\n")
            (path/"error_log.1").write_text("middle\n")
            with gzip.open(path/"error_log.2.gz","wt") as f:f.write(LINE+"\n")
            self.assertEqual(m.read_recent("error_log",path),[LINE,"middle","new"])
    def test_package_hooks(self):
        s=(ROOT/"scripts/build-update-package.py").read_text()
        h=(ROOT/"config/hooks/normal/106-enfoque-print-pages.hook.chroot").read_text()
        timer=(ROOT/"config/includes.chroot/etc/systemd/system/enfoque-ipp-recovery.timer").read_text()
        self.assertIn("enfoque-ipp-recovery.timer",s)
        self.assertIn("enfoque-ipp-recovery.timer",h)
        self.assertIn("OnUnitInactiveSec=10s",timer)
