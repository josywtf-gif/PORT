import importlib.util
import pathlib
import unittest

spec=importlib.util.spec_from_file_location("prune_releases", pathlib.Path(__file__).resolve().parents[1]/"scripts/prune_releases.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class ReleaseRetentionTest(unittest.TestCase):
    def release(self,n,draft=False):
        return {"id":n,"tag_name":f"v0.1.{n}","draft":draft,"published_at":f"2026-12-05T00:{n:02d}:00Z" if not draft else None}
    def test_keep_three(self):
        self.assertEqual(module.obsolete([self.release(n) for n in (1,5,2,4,3)]+[self.release(6,True)]),["v0.1.2","v0.1.1"])
    def test_fewer_than_three(self):
        self.assertEqual(module.obsolete([self.release(1),self.release(2)]),[])
if __name__=="__main__":
    unittest.main()
