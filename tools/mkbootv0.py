#!/usr/bin/env python3
"""Build an Android boot-image-v0 wrapper using Amber's stock header values.

Usage: mkbootv0.py STOCK_BOOT KERNEL RAMDISK OUT [--cmdline TEXT]
The stock image must remain a private, read-only capture. Its kernel and
ramdisk are not copied into the output.
"""
import argparse
import hashlib
import os
from pathlib import Path
import struct


MAGIC = b'ANDROID!'
HEADER = struct.Struct('<8s10I16s512s8I1024s')


def align(value, boundary):
    return (value + boundary - 1) & ~(boundary - 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock_boot', help='private read-only Android v0 capture')
    parser.add_argument('kernel', help='shim Image with the selected FDT list appended')
    parser.add_argument('ramdisk', help='XNU payload ramdisk')
    parser.add_argument('output', help='output boot image')
    parser.add_argument('--cmdline', default='console=null')
    args = parser.parse_args()

    stock = Path(args.stock_boot).read_bytes()
    if len(stock) < 4096 or stock[:8] != MAGIC:
        parser.error('stock input is not a valid Android boot image')
    fields = struct.unpack_from('<10I', stock, 8)
    _, kernel_addr, _, ramdisk_addr, _, second_addr, tags_addr, page_size, version, os_version = fields
    if version != 0 or page_size < HEADER.size or page_size & (page_size - 1):
        parser.error('stock input must be Android boot header v0 with a power-of-two page size')

    kernel = Path(args.kernel).read_bytes()
    ramdisk = Path(args.ramdisk).read_bytes()
    if len(args.cmdline.encode()) >= 512:
        parser.error('command line exceeds the boot header v0 field')

    digest = hashlib.sha1()
    for part in (kernel, ramdisk, b''):
        digest.update(part)
        digest.update(struct.pack('<I', len(part)))
    sha_words = struct.unpack('<5I', digest.digest()) + (0, 0, 0)
    header = HEADER.pack(
        MAGIC, len(kernel), kernel_addr, len(ramdisk), ramdisk_addr,
        0, second_addr, tags_addr, page_size, 0, os_version,
        b'Amber'.ljust(16, b'\0'), args.cmdline.encode().ljust(512, b'\0'),
        *sha_words, b'\0' * 1024)
    if len(header) > page_size:
        parser.error('boot header does not fit the stock page size')

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + '.tmp')
    with tmp.open('wb') as stream:
        stream.write(header)
        stream.write(b'\0' * (page_size - len(header)))
        stream.write(kernel)
        stream.write(b'\0' * (align(len(kernel), page_size) - len(kernel)))
        stream.write(ramdisk)
        stream.write(b'\0' * (align(len(ramdisk), page_size) - len(ramdisk)))
    os.chmod(tmp, 0o600)
    tmp.replace(output)
    print('Wrote %s (Android boot v0, kernel %d bytes, ramdisk %d bytes)' %
          (output, len(kernel), len(ramdisk)))


if __name__ == '__main__':
    main()
