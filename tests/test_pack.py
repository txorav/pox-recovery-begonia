"""The packer, on a made-up kernel. The device tree of the 4.14 kernel serves as the tree to edit."""
import gzip, struct, subprocess, sys, tempfile, unittest, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import pack
DTB = (ROOT / 'device/xiaomi/begonia/prebuilt/dtb/mtk.dtb').read_bytes()


class Pack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Path(self.tmp.name); k = self.d / 'kernel'; k.mkdir()
        image = bytearray(1 << 20); image[56:60] = b'ARMd'; struct.pack_into('<QQ', image, 8, 0, 1 << 21)
        image[4096:4096 + 10] = pack.SLOT; image[-4:] = b'TAIL'
        (k / 'Image.gz').write_bytes(gzip.compress(image)); (k / 'begonia.dtb').write_bytes(DTB)
        (k / 'bootstub.bin').write_bytes(b'\0' * 64 + b'ESFFOBTDESFFOIMGEXWDTLEN')
        (k / 'build-info.txt').write_text('ramslot_bytes=65536\nbanner=Linux version test\n')
        self.ramdisk = gzip.compress(b'recovery ramdisk' * 99)

    def tearDown(self): self.tmp.cleanup()

    def run_pack(self, *args, ramdisk=None):
        ramdisk = ramdisk or self.ramdisk; head = bytearray(2048)
        struct.pack_into('<8s10I', head, 0, b'ANDROID!', 5, 0, len(ramdisk), 0, 0, 0, 0, 2048, 2, 0); struct.pack_into('<I', head, 1648, len(DTB))
        (self.d / 'recovery.img').write_bytes(bytes(head) + b''.join(x.ljust(pack.up(len(x)), b'\0') for x in (b'dummy', ramdisk, DTB)))
        return subprocess.run([sys.executable, ROOT / 'tools/pack.py', self.d / 'recovery.img', self.d / 'out.img', '--kernel', self.d / 'kernel', *args], capture_output=True, text=True)

    def payload(self):
        kernel, ramdisk, dtb = pack.sections((self.d / 'out.img').read_bytes())
        z = zlib.decompressobj(31); return z.decompress(kernel), z.unused_data, ramdisk, dtb

    def test_layout(self):
        r = self.run_pack(); self.assertEqual(r.returncode, 0, r.stderr)
        blob, appended, ramdisk, dtb = self.payload(); at = pack.IMAGE + (1 << 21)
        self.assertEqual(appended, DTB); self.assertEqual(dtb, DTB); self.assertIn(b'TRAILER!!!', gzip.decompress(ramdisk))
        self.assertEqual(struct.unpack_from('<QQQ', blob, 64), (at, pack.IMAGE, 30 << 11 | 8))
        self.assertEqual(blob[pack.IMAGE + 4096:pack.IMAGE + 4096 + len(self.ramdisk)], self.ramdisk)
        self.assertEqual(blob[pack.IMAGE + (1 << 20) - 4:pack.IMAGE + (1 << 20)], b'TAIL')
        self.assertEqual(struct.unpack_from('>II', blob, at), (0xd00dfeed, len(blob) - at))
        self.assertIn('storage  read-only', r.stdout); self.assertNotIn(b'pox_rw=1', blob)

    def test_device_tree(self):
        new, _ = pack.bootargs(DTB, lambda old: old + ' added=1'); again, text = pack.bootargs(new, lambda old: old)
        self.assertTrue(text.endswith(' added=1')); self.assertEqual(new, again); self.assertEqual(len(new) % 4, len(DTB) % 4)
        back, _ = pack.bootargs(new, lambda old: old[:-8]); a, b = struct.unpack_from('>10I', back), struct.unpack_from('>10I', DTB)
        self.assertEqual(back[a[2]:a[2] + a[9]], DTB[b[2]:b[2] + b[9]]); self.assertEqual(back[a[3]:a[3] + a[8]], DTB[b[3]:b[3] + b[8]])

    def test_writable(self):
        self.assertEqual(self.run_pack('--writable').returncode, 0); self.assertIn(b'androidboot.pox_rw=1', self.payload()[0])

    def test_refuses(self):
        self.assertIn('the slot', self.run_pack(ramdisk=b'\x1f\x8b' + b'x' * 70000).stderr)
        self.assertIn('neither gzip', self.run_pack(ramdisk=b'plain').stderr)


if __name__ == '__main__': unittest.main()
