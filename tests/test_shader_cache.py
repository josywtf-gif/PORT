import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv.pop(1))/"nxnative/dm/android/tools"))
from port_shader_cache import TranslationCache
class Test(unittest.TestCase):
    def test_resume_and_invalidate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); tool=root/"tool"; tool.mkdir(); dll=tool/"translator.dll"; dll.write_bytes(b"v1")
            w=root/"work"; w.mkdir(); code=w/"code"; code.write_bytes(b"a")
            cache=TranslationCache(root/"cache",dll,sys.executable)
            job={"key":"aa","code":str(code),"attr":{}}
            def validate(w,k,s):
                return (Path(w)/(k+".spv")).read_bytes(), json.loads((Path(w)/(k+".res.json")).read_text())
            (w/"aa.spv").write_bytes(b"SPV"); (w/"aa.res.json").write_text("{}")
            cache.store(job,w,0,validate)
            (w/"aa.spv").unlink(); (w/"aa.res.json").unlink()
            self.assertTrue(cache.restore(job,w,0,validate))
            self.assertFalse(cache.restore({**job,"attr":{"0":"uint"}},w,0,validate))
            self.assertTrue(cache.restore(job,w,0,validate))
            (cache.entry(job)/"result.spv").write_bytes(b"corrupt")
            self.assertFalse(cache.restore(job,w,0,validate))
if __name__=="__main__": unittest.main()
