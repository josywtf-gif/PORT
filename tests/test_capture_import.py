import hashlib, struct, tempfile, unittest, zipfile, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv.pop(1))))
from porter.port_capture_import import import_captures
from unittest.mock import patch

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

    def test_shared_snapshot_auto_import(self):
        title="0100CCF012E9A000"
        ctl=bytes.fromhex("34127698")+bytes(0x760-4)
        code=b"shader"
        name=hashlib.sha256(ctl+code).hexdigest()[:16]+".bin"
        b=struct.pack("<4sII",b"DMSC",len(ctl),len(code))+ctl+code
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/"source"; folder.mkdir()
            shared=root/"PORT"/title; shared.mkdir(parents=True)
            archive=shared/f"PORT-shaders-{title}-0123456789abcdef (1).zip"
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("title-id.txt",title); z.writestr(name,b)
            dest=root/"captures"
            with patch.dict("os.environ",{"PORT_SHARED_RECOVERY":str(root/"PORT")}):
                self.assertEqual(import_captures(folder,title,dest),1)
                self.assertEqual(import_captures(folder,title,dest),0)
                self.assertEqual((dest/name).read_bytes(),b)
                self.assertTrue(archive.exists()) # retain until installed game confirms recovery

if __name__=="__main__": unittest.main()
