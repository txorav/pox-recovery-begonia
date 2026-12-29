# POX Recovery 0.1 for the Redmi Note 8 Pro (begonia), on Linux 7.4

A recovery based on [OrangeFox](https://orangefox.tech) 16.0 (the newest branch, Android 16 base) that runs on mainline Linux 7.4 instead of the phone's 4.14 kernel, with the POX look.

> [!WARNING]
> Experimental, and **only for the 8 GB model**: the kernel has that model's memory map built in.
> Start it with `fastboot boot`. **Never flash it**: from the recovery partition it cannot start.
> No image from this repository has been started on a phone yet.

## Start it

1. Download the image from the newest [build](../../actions/workflows/build.yml) and unpack it.
2. Charge the phone above 30 % and put it in fastboot mode (Volume down + Power).
3. `fastboot boot pox-recovery-0.1-linux-7.4-begonia-ramboot.img`

It runs from memory. A restart brings back whatever is installed. If the kernel hangs, the phone restarts by itself.

## What to expect

| | |
| --- | --- |
| Storage | Read-only. Every disk is locked at start, because Linux 7.4 has not been tested writing to this phone. So no installing, wiping or restoring. The `writable` option of the workflow turns the lock off, at your own risk |
| Your files | Not readable. Android's data is encrypted with keys in the phone's secure chip, and the driver for it exists only for the 4.14 kernel |
| Touch | The driver is included. Volume and power keys also work the menus |
| USB | adb and fastbootd are set up, not tested |
| Patching Android | Off. This recovery never changes the installed system on its own |

For daily use, take the 4.14 recovery from [POX-project](https://github.com/POX-project/orangefox-begonia-build).

## Build

Run the **POX Recovery (begonia, Linux 7.4)** workflow. It compiles the recovery, then packs it with the kernel in `kernel/`.

- `device/` the device tree
- `kernel/` Linux 7.4 for begonia, built with the ramdisk slot that `fastboot boot` needs. `build-info.txt` says from what
- `theme/` the POX interface. It is a copy of `brand/` in [pox-site](https://github.com/POX-project/pox-site): change it there
- `tools/pack.py` puts the ramdisk, the kernel and its device tree in one image. With `--boot BOOT_IMG` it takes the bootloader's own device trees from a backup of your boot partition

## Maintainers

[POX Project](https://github.com/POX-project), [methylphetamine](https://github.com/methylphetamine) and [txorav](https://github.com/txorav).

Based on OrangeFox by the OrangeFox team, itself based on TWRP. The workflow comes from [orangefox-begonia-build](https://github.com/POX-project/orangefox-begonia-build).
