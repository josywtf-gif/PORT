import sys, tempfile, struct, unittest
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv.pop(1))))
from porter.port_mod_shaders import compare
class Test(unittest.TestCase):
    def test_mod_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); bundle=p/"bundle"; table=p/"map"
            bundle.write_bytes(struct.pack("<4sIIQ6I",b"DMSV",1,1,1,0,44,4,48,20,0)+bytes(24))
            table.write_text("vs_mod.bin\t0\tvertex\t0000000000000001\tmod\n")
            self.assertEqual(compare(table,bundle),1)
            table.write_text("vs_mod.bin\t0\tvertex\t0000000000000002\tmod\n")
            with self.assertRaises(ValueError): compare(table,bundle)
            table.write_text("ps_mod.bin\t0\tpixel\t0000000000000001\tmod\n")
            with self.assertRaises(ValueError): compare(table,bundle)
if __name__=="__main__": unittest.main()
