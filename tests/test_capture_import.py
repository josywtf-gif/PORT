import hashlib, struct, tempfile, unittest, zipfile, sys, zlib
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv.pop(1))))
from porter.port_capture_import import import_captures
from porter.port_shader_preflight import capture, recover_capture
from pathlib import Path
# Tools are copied into the prepared upstream tree by the normal build.
sys.path.insert(0,str(Path(__import__("porter").__file__).resolve().parents[1]/"nxnative/dm/gfx/tools"))
from port_engine import detect, scan_ue4, inflate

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

    def test_crash_after_present_is_not_ready_even_on_zero_exit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); host=root/"host"; work=root/"scratch"
            for exit_code in (0,139):
                host.write_text("#!"+sys.executable+"\nprint('PORT_PREFLIGHT_PRESENT 120')\nprint('[dm] CRASH sig=11 addr=0')\nraise SystemExit("+str(exit_code)+")\n")
                with self.assertRaisesRegex(ValueError, "CRASH sig=11"):
                    capture(host,root,root,None,root/"map",root/"captures",work,root/"log",dict(__import__("os").environ),require_present=True,timeout=5)
                self.assertFalse(work.exists())

    def test_recovery_is_signature_gated_bounded_and_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); host=root/"host"; work=root/"scratch"; log=root/"log"
            import os
            def invoke():
                return recover_capture(host,root,root,None,root/"map",root/"captures",work,log,dict(os.environ),timeout=5)
            host.write_text("#!"+sys.executable+"\nprint('PORT_PREFLIGHT_PRESENT 120')\n")
            self.assertEqual(invoke()[2], {})
            self.assertFalse((root/"log-sparse").exists())
            host.write_text("#!"+sys.executable+"\nimport os\nif os.getenv('DM_PORT_SPARSE_RETRY') != '1':\n print('[RED] MapVirtual: non-contiguous mapping')\n raise SystemExit(139)\nprint('PORT_PREFLIGHT_PRESENT 120')\n")
            self.assertEqual(invoke()[2], {"DM_PORT_SPARSE_RETRY":"1"})
            self.assertTrue((root/"log-sparse").exists())
            (root/"log-sparse").unlink()
            host.write_text("#!"+sys.executable+"\nprint('unrelated crash')\nraise SystemExit(139)\n")
            with self.assertRaises(ValueError): invoke()
            self.assertFalse((root/"log-sparse").exists())
            host.write_text("#!"+sys.executable+"\nprint('[RED] MapVirtual: non-contiguous mapping')\nraise SystemExit(139)\n")
            with self.assertRaises(ValueError): invoke()
            self.assertFalse(work.exists())

    def test_existing_nvn_progress_is_recognized(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); host=root/"host"; work=root/"scratch"
            host.write_text("#!"+sys.executable+"\nprint('[dm] 47.515s [nvn] timing up to frame 2700: frame time p50 16.75')\n")
            n, detail=capture(host,root,root,None,root/"map",root/"captures",work,root/"log",dict(__import__("os").environ),require_present=True,timeout=5)
            self.assertEqual(n,0); self.assertIn("2700",detail); self.assertFalse(work.exists())

    def test_ue4_iostore_two_compressed_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); toc=root/"game.utoc"
            raw=[b"abcdefgh",b"ijklmnop"]
            packed=[zlib.compress(x) for x in raw]
            h=bytearray(144); h[:16]=b"-==--==--==--==-"; h[16]=2
            struct.pack_into("<9I",h,20,144,1,2,12,1,32,8,0,1)
            rec=b""
            for off,block in zip((0,len(packed[0])),packed):
                rec+=off.to_bytes(5,"little")+len(block).to_bytes(3,"little")+(8).to_bytes(3,"little")+b"\1"
            toc.write_bytes(h+bytes(12)+(3).to_bytes(5,"big")+(10).to_bytes(5,"big")+rec+b"Zlib"+bytes(28))
            toc.with_suffix(".ucas").write_bytes(b"".join(packed))
            engines, tocs=detect(root)
            self.assertIn("Unreal IoStore",engines); self.assertEqual(tocs,[(toc,2)])
            result=[]
            stats=scan_ue4(toc,lambda data,label: result.append(data),lambda _:None)
            self.assertEqual(result,[b"defghijklm"]); self.assertEqual(stats["chunks"],1)
            self.assertEqual(stats["decoded_blocks"],2)
            toc.with_suffix(".ucas").write_bytes(packed[0])
            with self.assertRaises(ValueError): scan_ue4(toc,lambda *_:None,lambda _:None)
            with self.assertRaises(ValueError): inflate(packed[0],7,"Zlib")

if __name__=="__main__": unittest.main()

