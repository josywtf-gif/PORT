import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, sys.argv.pop(1))
from porter.port_auto_profile import survey_fingerprint, reusable_profile, record_profile

class AutoProfileTest(unittest.TestCase):
    def test_cache_identity_and_invalidation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            base=root/"base.nsp"; base.write_bytes(b"test")
            update=root/"update.nsz"; update.write_bytes(b"update")
            analyzer=root/"analyzer.py"; analyzer.write_text("version=1")
            family={"base":base,"updates":[]}
            identity=survey_fingerprint(family,[analyzer])
            profile=root/"profile"; profile.mkdir()
            exefs=root/"ExeFS"; exefs.mkdir()
            (profile/"game.tsv").write_text("generated")
            record_profile(profile,identity)
            self.assertFalse(reusable_profile(profile,exefs,identity))
            (exefs/"main").write_bytes(b"test")
            (exefs/"main.npdm").write_bytes(b"test")
            self.assertTrue(reusable_profile(profile,exefs,identity))
            family["updates"]=[(65536,update)]
            self.assertNotEqual(identity,survey_fingerprint(family,[analyzer]))
            family["updates"]=[]
            analyzer.write_text("version=2")
            self.assertNotEqual(identity,survey_fingerprint(family,[analyzer]))
            base.write_bytes(b"different")
            self.assertNotEqual(identity,survey_fingerprint(family,[analyzer]))
if __name__=="__main__":
    unittest.main()
