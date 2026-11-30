#!/usr/bin/env python3
"""Append Amber's stock raw DTB list to the shim Image for Android boot v0.

The Amber stock v0 image stores a gzip-compressed Linux Image followed by
back-to-back FDT blobs in the kernel field. This extracts only that FDT tail;
it never copies the stock kernel or ramdisk into the output.
"""
import argparse
import os
from pathlib import Path
import struct
import zlib


ANDROID_MAGIC = b'ANDROID!'
FDT_MAGIC = b'\xd0\x0d\xfe\xed'
ARM64_IMAGE_MAGIC = b'ARM\x64'


def stock_dtb_tail(path):
    image = Path(path).read_bytes()
    if image[:8] != ANDROID_MAGIC:
        raise ValueError('stock input is not an Android boot image')

    kernel_size, _, _, _, _, _, _, page_size, version = struct.unpack_from('<9I', image, 8)
    if version != 0:
        raise ValueError('Amber stock image must use boot header version 0')
    if page_size != 4096:
        raise ValueError('unexpected Amber boot page size: %d' % page_size)

    kernel_start = page_size
    kernel_end = kernel_start + kernel_size
    if kernel_end > len(image):
        raise ValueError('stock kernel extends beyond boot image')
    kernel = image[kernel_start:kernel_end]
    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
    inflater.decompress(kernel)
    if not inflater.eof:
        raise ValueError('stock kernel gzip stream is incomplete')
    tail = inflater.unused_data
    if not tail:
        raise ValueError('stock kernel has no appended FDT list')

    # The Qualcomm image contains raw FDTs back-to-back with no table header
    # and no per-entry alignment. Reject malformed/trailing bytes.
    offset = 0
    count = 0
    while offset + 8 <= len(tail) and tail[offset:offset + 4] == FDT_MAGIC:
        total_size = struct.unpack_from('>I', tail, offset + 4)[0]
        if total_size < 40 or offset + total_size > len(tail):
            raise ValueError('invalid FDT size in stock appended list')
        count += 1
        offset += total_size
    if count == 0 or offset != len(tail):
        raise ValueError('appended FDT list is malformed (%d of %d bytes parsed)' %
                         (offset, len(tail)))
    return tail, count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock_boot', help='private read-only Amber boot v0 capture')
    parser.add_argument('shim_image', help='unwrapped ARM64 shim Image')
    parser.add_argument('output', help='output kernel Image with stock FDT list appended')
    args = parser.parse_args()

    shim = Path(args.shim_image).read_bytes()
    if len(shim) < 64 or shim[56:60] != ARM64_IMAGE_MAGIC:
        parser.error('shim input is not an ARM64 Image')
    declared_size = struct.unpack_from('<Q', shim, 16)[0]
    if declared_size != len(shim):
        parser.error('shim image_size field (%d) does not match file size (%d)' %
                     (declared_size, len(shim)))

    try:
        tail, count = stock_dtb_tail(args.stock_boot)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        parser.error(str(exc))

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('wb') as stream:
        stream.write(shim)
        stream.write(tail)
    os.chmod(output, 0o600)
    print('Wrote %s (%d-byte shim + %d-byte private DTB list, %d trees)' %
          (output, len(shim), len(tail), count))


if __name__ == '__main__':
    main()
