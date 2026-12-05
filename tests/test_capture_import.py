import hashlib, struct, tempfile, unittest, zipfile, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv.pop(1))))
from porter.port_capture_import import import_captures
from porter.port_shader_preflight import capture

class ImportTest(unittest.TestCase):
    def test_import_and_reject(self):
        title="0100CCF012E9A000"
        ctl=bytes.fromhex("34127698")+b"control"
        code=b"shader"
        name=hashlib.sha256(ctl+code).hexdigest()[:16]+".bin"
        b=struct.pack("<4sII",b"DMSC",len(ctl),len(code))+ctl+code
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); archive=folder/f"PORT-shaders-{title}.zip"; dest=folder/"captures"
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("title-id.txt",title); z.writestr(name,b)
            self.assertEqual(import_captures(folder,title,dest),1)
            self.assertEqual(import_captures(folder,title,dest),0)
            self.assertEqual((dest/name).read_bytes(),b)
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("title-id.txt",title); z.writestr("../bad.bin",b)
            with self.assertRaises(ValueError): import_captures(folder,title,dest)
            self.assertFalse((folder/"bad.bin").exists())
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("title-id.txt","0000000000000000"); z.writestr(name,b)
            with self.assertRaises(ValueError): import_captures(folder,title,dest)

    def test_internal_probe_requires_present_and_valid_captures(self):
        title="0100CCF012E9A000"
        ctl=bytes.fromhex("34127698")+bytes(0x760-4)
        code=b"shader"
        name=hashlib.sha256(ctl+code).hexdigest()[:16]+".bin"
        b=struct.pack("<4sII",b"DMSC",len(ctl),len(code))+ctl+code
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); host=root/"host"; work=root/"scratch"; dest=root/"captures"; log=root/"log"
            def invoke():
                return capture(host,root,root,None,root/"map",dest,work,log,dict(__import__("os").environ),require_present=True,timeout=5)
            host.write_text("#!"+sys.executable+"\nprint('no present')\n")
            with self.assertRaises(ValueError): invoke()
            self.assertFalse(work.exists())
            host.write_text("#!"+sys.executable+"\nimport os,pathlib\nprint('PORT_PREFLIGHT_PRESENT 120')\npathlib.Path(os.environ['PORT_SHADER_CAPTURE_DIR'], "+repr(name)+").write_bytes("+repr(b)+")\n")
            count, detail=invoke()
            self.assertEqual(count,1)
            self.assertIn("120 presentations",detail)
            self.assertEqual((dest/name).read_bytes(),b)
            self.assertFalse(work.exists())
            host.write_text("#!"+sys.executable+"\nprint('PORT_PREFLIGHT_PRESENT 1')\nprint('PORT_PREFLIGHT_CAPTURE_LIMIT')\n")
            with self.assertRaises(ValueError): invoke()
            self.assertFalse(work.exists())

if __name__=="__main__": unittest.main()
