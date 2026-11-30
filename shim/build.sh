#!/bin/bash
# Build the shim and wrap it in a boot.img v2 that mirrors the stock PixelOS header.
set -euo pipefail
cd "$(dirname "$0")"
CC=${CROSS_CC:-aarch64-linux-gnu-gcc}
OBJCOPY=${CROSS_OBJCOPY:-aarch64-linux-gnu-objcopy}
READELF=${CROSS_READELF:-aarch64-linux-gnu-readelf}
NM=${CROSS_NM:-aarch64-linux-gnu-nm}
HOST_CC=${HOST_CC:-cc}
CFLAGS=${CROSS_CFLAGS:-"-O2 -ffreestanding -nostdlib -fno-pic -mgeneral-regs-only -mstrict-align -fno-stack-protector -Wall -Wextra"}
BOARD=${BOARD:-sweet}
BOARD_CFLAGS=""
case "$BOARD" in
	sweet) ;;
	amber) BOARD_CFLAGS="-DSHIM_BOARD_AMBER=1"; CFLAGS="$CFLAGS $BOARD_CFLAGS" ;;
	*) echo "unknown BOARD=$BOARD (expected sweet or amber)" >&2; exit 2 ;;
esac
mkdir -p out
for f in start.S shim.c console.c mmu.c fdt.c loader.c ufs.c; do
	$CC $CFLAGS -c $f -o out/${f%.*}.o
done
# The image runs wherever ABL puts it with no relocation pass: only the
# header's image_size (start.o, linked at 0) may be an absolute address.
abs=$($READELF -r out/shim.o out/console.o out/mmu.o out/fdt.o out/loader.o out/ufs.o | grep -c ABS64 || true)
[ "$abs" = 0 ] || { echo "error: $abs absolute relocations in C objects" >&2; exit 1; }
$CC $CFLAGS -static -T shim.ld -Wl,--build-id=none -Wl,-N \
	out/start.o out/shim.o out/console.o out/mmu.o out/fdt.o out/loader.o out/ufs.o -o out/shim.elf
$OBJCOPY -O binary out/shim.elf out/Image
# ABL copies the file; pad to image_size so .bss/stacks exist as zeroed bytes.
end_hex=$($NM out/shim.elf | awk '$NF=="_end"{print $1}')
[ -n "$end_hex" ] || { echo "error: could not find _end in shim.elf" >&2; exit 1; }
size=$(python3 -c 'import sys; print(int(sys.argv[1], 16))' "$end_hex")
truncate -s "$size" out/Image
# Ramdisk: an xnu payload (tools/mkpayload.py) if given as $1, else an empty
# newc cpio (ABL dislikes a zero-size ramdisk on some builds) -> diagnostics.
if [ -n "${1:-}" ]; then
	cp "$1" out/ramdisk.bin
else
	(cd out && rm -rf rd && mkdir rd && cd rd && find . | cpio -o -H newc --quiet | gzip -9 > ../ramdisk.bin)
fi
if [ "$BOARD" = amber ]; then
	: "${AMBER_STOCK_BOOT:?set AMBER_STOCK_BOOT to the private read-only Amber boot v0 capture}"
	python3 ../tools/amber-boot.py "$AMBER_STOCK_BOOT" out/Image out/kernel-amber.img
	python3 ../tools/mkbootv0.py "$AMBER_STOCK_BOOT" out/kernel-amber.img \
		out/ramdisk.bin out/shim-boot-amber.img --cmdline "console=null"
else
	mkbootimg --header_version 2 --kernel out/Image --ramdisk out/ramdisk.bin \
		--dtb ../dtb/boot_unpacked/dtb --base 0 --kernel_offset 0x8000 --ramdisk_offset 0x1000000 \
		--tags_offset 0x100 --dtb_offset 0x1f00000 --pagesize 4096 \
		--os_version 17.0.0 --os_patch_level 2035-06 \
		--cmdline "console=null" -o out/shim-boot.img
fi
# Host render of the console layout.
$HOST_CC -O1 -Wall $BOARD_CFLAGS -o out/host_test console.c host_test.c && ./out/host_test
ls -l out/Image out/shim-boot*.img
