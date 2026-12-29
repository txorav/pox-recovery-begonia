#!/usr/bin/env python3
"""Pack an image that `fastboot boot` can start: Linux 7.4 with the recovery ramdisk inside it.

  pack.py RECOVERY_IMG OUT_IMG [--kernel DIR] [--boot BOOT_IMG] [--writable] [--debug]

RECOVERY_IMG   what the Android build made; only its ramdisk is used
--kernel DIR   Image.gz, begonia.dtb, bootstub.bin (default: ../kernel)
--boot IMG     take the bootloader's own device trees from a backup of this phone's boot partition
               instead of the 4.14 tree in the repository
--writable     let the recovery write to the phone's storage (off: every disk starts read-only)
--debug        full kernel log

The bootloader neither passes a ramdisk to a `fastboot boot` kernel nor knows a mainline device tree.
So the ramdisk goes in a slot the kernel keeps for it, and a small stub starts the kernel with our tree:
stub at 0x40080000, Image at 0x40200000, device tree after it. Never flash the result.
"""
import argparse, gzip, hashlib, struct, zlib
from pathlib import Path

BASE, RAMDISK, IMAGE, PAGE = 0x40080000, 0x47c80000, 0x180000, 2048
SLOT = b'POXRAMSLOT'
RAMOOPS = 'ramoops.mem_address=0x4d010000 ramoops.mem_size=0xa0000 ramoops.console_size=0x40000 ramoops.pmsg_size=0x10000'
ARGS = ('panic=5 log_buf_len=4M audit=0 pox_deadman.timeout=300 pox_logd_prio=7 pox_hold=0 pox_fblog=off '
        'androidboot.hardware=mt6785 androidboot.boot_devices=bootdevice,11270000.ufshci androidboot.selinux=permissive '
        'androidboot.verifiedbootstate=orange androidboot.veritymode=disabled androidboot.init_fatal_reboot_target=bootloader ')


def need(ok, why):
    if not ok: raise SystemExit('pack: ' + why)


def up(n, a=PAGE): return (n + a - 1) // a * a


def sections(img):
    """kernel, ramdisk and dtb of a version 2 boot or recovery image"""
    need(img[:8] == b'ANDROID!' and struct.unpack_from('<I', img, 40)[0] == 2, 'not a version 2 boot image')
    page = struct.unpack_from('<I', img, 36)[0]
    need(page and not page & (page - 1), 'bad page size')
    out, at = [], page
    for field in (8, 16, 24, 1632, 1648):
        size = struct.unpack_from('<I', img, field)[0]
        need(at + size <= len(img), 'truncated boot image')
        out.append(img[at:at + size]); at += up(size, page)
    return out[0], out[1], out[4]


def bootargs(dtb, change):
    """The tree with /chosen/bootargs replaced by change(old)."""
    head = list(struct.unpack_from('>10I', dtb))
    need(head[0] == 0xd00dfeed and head[1] <= len(dtb), 'not a device tree')
    st, strs, n_strs, n_st = head[2], head[3], head[8], head[9]
    p, path = st, []
    while True:
        tok, = struct.unpack_from('>I', dtb, p); p += 4
        if tok == 1:
            e = dtb.index(b'\0', p); path.append(dtb[p:e]); p = up(e + 1, 4)
        elif tok == 2: path.pop()
        elif tok == 3:
            size, name = struct.unpack_from('>II', dtb, p)
            if path == [b'', b'chosen'] and dtb[strs + name:dtb.index(b'\0', strs + name)] == b'bootargs': break
            p = up(p + 8 + size, 4)
        else: need(tok == 4, 'the device tree has no bootargs')
    text = change(dtb[p + 8:p + 8 + size].rstrip(b'\0').decode())
    new = struct.pack('>II', len(text) + 1, name) + text.encode() + b'\0'
    body = dtb[st:p] + new.ljust(up(len(new), 4), b'\0') + dtb[up(p + 8 + size, 4):st + n_st]
    rsv = dtb[head[4]:min(x for x in (st, strs) if x > head[4])]
    need(not head[4] % 8, 'unaligned reserve map')
    head[4] = 40; head[2] = up(40 + len(rsv), 4); head[3] = head[2] + len(body); head[9] = len(body); head[1] = head[3] + n_strs
    return struct.pack('>10I', *head) + rsv.ljust(head[2] - 40, b'\0') + body + dtb[strs:strs + n_strs], text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('recovery'); ap.add_argument('out')
    ap.add_argument('--kernel', type=Path, default=Path(__file__).resolve().parent.parent / 'kernel')
    ap.add_argument('--boot'); ap.add_argument('--writable', action='store_true'); ap.add_argument('--debug', action='store_true')
    a = ap.parse_args()
    _, ramdisk, stock = sections(Path(a.recovery).read_bytes())
    need(ramdisk[:2] == b'\x1f\x8b' or ramdisk[:4] in (b'\x02\x21\x4c\x18', b'\x04\x22\x4d\x18'), 'the ramdisk is neither gzip nor lz4')
    if ramdisk[:4] == b'\x04\x22\x4d\x18': raise SystemExit('pack: the kernel reads legacy lz4 only (lz4 -l)')

    image = bytearray(gzip.decompress((a.kernel / 'Image.gz').read_bytes()))
    need(image[56:60] == b'ARMd' and struct.unpack_from('<Q', image, 8)[0] == 0, 'not an arm64 Image')
    memory = struct.unpack_from('<Q', image, 16)[0]
    at = image.find(SLOT + bytes(64))
    need(at > 0, 'the kernel has no ramdisk slot')
    info = dict(x.split('=', 1) for x in (a.kernel / 'build-info.txt').read_text().splitlines() if '=' in x)
    room = int(info['ramslot_bytes'])
    need(not any(image[at + len(SLOT):at + room]), 'the ramdisk slot is not empty')
    need(len(ramdisk) < room, f'the ramdisk is {len(ramdisk)} bytes, the slot {room}')
    image[at:at + room] = ramdisk.ljust(room, b'\0')

    def args(old):
        drop = ('ramoops.', 'panic=', 'console=tty0', 'fbcon=') + (() if a.debug else ('ignore_loglevel', 'loglevel='))
        keep = [x for x in old.split() if not x.startswith(drop)]
        return ' '.join(keep + ([] if a.debug else ['loglevel=4']) + ARGS.split() + RAMOOPS.split() + (['androidboot.pox_rw=1'] if a.writable else []))
    dtb, cmdline = bootargs((a.kernel / 'begonia.dtb').read_bytes(), args)
    dtb_at = up(IMAGE + memory, 0x10000)
    need(BASE + dtb_at + len(dtb) < RAMDISK, 'kernel and device tree reach the ramdisk address')

    stub = bytearray((a.kernel / 'bootstub.bin').read_bytes())
    # The stub starts the hardware watchdog (30 s): a kernel that dies at once still ends in a normal reboot.
    for mark, value in ((b'ESFFOBTD', dtb_at), (b'ESFFOIMG', IMAGE), (b'EXWDTLEN', 30 << 11 | 8)):
        need(stub.count(mark) == 1, 'unexpected boot stub'); i = stub.index(mark); stub[i:i + 8] = struct.pack('<Q', value)
    blob = bytearray(dtb_at + len(dtb))
    blob[:len(stub)] = stub; blob[IMAGE:IMAGE + len(image)] = image; blob[dtb_at:] = dtb

    appended = stock
    if a.boot:
        k, _, stock = sections(Path(a.boot).read_bytes())
        z = zlib.decompressobj(31); z.decompress(k); appended = z.unused_data
    need(appended[:4] == stock[:4] == b'\xd0\x0d\xfe\xed', 'no device tree for the bootloader')
    kernel = gzip.compress(bytes(blob), 9, mtime=0) + appended
    empty = gzip.compress(b'070701' + b'0' * 32 + b'00000001' + b'0' * 48 + b'0000000B' + b'0' * 8 + b'TRAILER!!!\0' + bytes(3), mtime=0)

    head = bytearray(PAGE)
    struct.pack_into('<8s10I', head, 0, b'ANDROID!', len(kernel), BASE, len(empty), RAMDISK, 0, 0, 0x4bc80000, PAGE, 2, 0)
    head[64:64 + 26] = b'bootopt=64S3,32N2,64N2'.ljust(26, b'\0')
    struct.pack_into('<IQIIQ', head, 1632, 0, 0, 1660, len(stock), 0x4bc80000)
    digest = hashlib.sha1()
    for part in (kernel, empty, b'', b'', stock): digest.update(part); digest.update(struct.pack('<I', len(part)))
    head[576:596] = digest.digest()
    img = bytes(head) + b''.join(x.ljust(up(len(x)), b'\0') for x in (kernel, empty, stock))
    Path(a.out).write_bytes(img)
    print(f"{info.get('banner', '')}\nramdisk  {len(ramdisk)} of {room} bytes\nstorage  {'WRITABLE' if a.writable else 'read-only'}"
          f"\ncmdline  {cmdline}\nwrote    {a.out}, {len(img)} bytes\nsha256   {hashlib.sha256(img).hexdigest()}")


if __name__ == '__main__': main()
