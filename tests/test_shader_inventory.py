import hashlib, struct, sys, tempfile, unittest, json
from pathlib import Path
root = Path(sys.argv.pop(1))
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/"nxnative/dm/android/tools"))
from port_shader_inventory import inventory
from porter.port_full_apk import validate_shader_bundle, validate_shader_inventory
def record(code):
    ctl=bytearray(0x880); ctl[:4]=bytes.fromhex("34127698")
    head=bytearray(0x38); head[:8]=b"BTCDBTCD"
    struct.pack_into("<2I",head,0x28,len(ctl),len(code))
    return bytes(head)+code+ctl, hashlib.sha256(ctl+code).hexdigest()[:16]
class Test(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); a,k=record(b"first"); b,j=record(b"second")
            (p/"vs_test.bin").write_bytes(a+b)
            m=p/"map.tsv"; m.write_text(f"vs_test.bin\t1\tvertex\t{k}\tsource\n")
            loc, missing, corrected=inventory(p,m)
            self.assertEqual(loc,{k:("vs_test.bin",0),j:("vs_test.bin",1)})
            self.assertFalse(missing); self.assertEqual(corrected,1)
            m.write_text("vs_test.bin\t0\tvertex\t0000000000000000\tsource\n")
            self.assertEqual(inventory(p,m)[1],{"0000000000000000"})
            (p/"vs_test.bin").write_bytes(a[:-1])
            with self.assertRaises(ValueError): inventory(p,m)
    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); b=p/"shaders.dmsv"; r=p/"report.json"
            b.write_bytes(struct.pack("<4sIIQ6I",b"DMSV",1,1,1,0,44,4,48,20,0)+bytes(24))
            self.assertEqual(validate_shader_bundle(b),1)
            def report(expected,failed):
                r.write_text(json.dumps(dict(schema=1,expected=expected,failed=failed)))
            report([["0000000000000001",0]],[])
            validate_shader_inventory(b,r)
            for key,stage,fail in [("0000000000000002",0,[]),("0000000000000001",1,[]),("0000000000000001",0,[["0000000000000001","failed"]])]:
                report([[key,stage]],fail)
                with self.assertRaises(ValueError): validate_shader_inventory(b,r)
if __name__=="__main__": unittest.main()
