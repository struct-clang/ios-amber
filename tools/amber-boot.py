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
AMBER_MSM_ID = 318
AMBER_BOARD_ID = 8


def fdt_root_properties(blob):
    if len(blob) < 40 or blob[:4] != FDT_MAGIC:
        raise ValueError('invalid FDT header')
    total, struct_off, strings_off = struct.unpack_from('>3I', blob, 4)
    strings_size, struct_size = struct.unpack_from('>2I', blob, 32)
    if total > len(blob) or struct_off + struct_size > total or strings_off + strings_size > total:
        raise ValueError('FDT blocks exceed declared total size')
    strings = blob[strings_off:strings_off + strings_size]
    pos, limit, depth = struct_off, struct_off + struct_size, 0
    props = {}
    while pos + 4 <= limit:
        token, = struct.unpack_from('>I', blob, pos)
        pos += 4
        if token == 1:  # FDT_BEGIN_NODE
            end = blob.find(b'\0', pos, limit)
            if end < 0:
                raise ValueError('unterminated FDT node name')
            pos = (end + 4) & ~3
            depth += 1
        elif token == 2:  # FDT_END_NODE
            depth -= 1
        elif token == 3:  # FDT_PROP
            if pos + 8 > limit:
                raise ValueError('truncated FDT property')
            length, nameoff = struct.unpack_from('>2I', blob, pos)
            pos += 8
            end = pos + length
            if end > limit or nameoff >= len(strings):
                raise ValueError('FDT property exceeds its block')
            name_end = strings.find(b'\0', nameoff)
            if name_end < 0:
                raise ValueError('unterminated FDT property name')
            if depth == 1:
                props[strings[nameoff:name_end].decode('ascii')] = blob[pos:end]
            pos = (end + 3) & ~3
        elif token == 4:  # FDT_NOP
            continue
        elif token == 9:  # FDT_END
            return props
        else:
            raise ValueError('unknown FDT structure token %#x' % token)
    raise ValueError('FDT structure has no end token')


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
    amber_matches = 0
    while offset + 8 <= len(tail) and tail[offset:offset + 4] == FDT_MAGIC:
        total_size = struct.unpack_from('>I', tail, offset + 4)[0]
        if total_size < 40 or offset + total_size > len(tail):
            raise ValueError('invalid FDT size in stock appended list')
        root = fdt_root_properties(tail[offset:offset + total_size])
        msm_id = root.get('qcom,msm-id', b'')
        board_id = root.get('qcom,board-id', b'')
        if len(msm_id) >= 4 and len(board_id) >= 4:
            if struct.unpack_from('>I', msm_id)[0] == AMBER_MSM_ID and \
                    struct.unpack_from('>I', board_id)[0] == AMBER_BOARD_ID:
                amber_matches += 1
        count += 1
        offset += total_size
    if count == 0 or offset != len(tail):
        raise ValueError('appended FDT list is malformed (%d of %d bytes parsed)' %
                         (offset, len(tail)))
    if amber_matches == 0:
        raise ValueError('stock FDT list has no SDM630 msm-id 318 / Amber board-id 8 entry')
    return tail, count, amber_matches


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
        tail, count, amber_matches = stock_dtb_tail(args.stock_boot)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        parser.error(str(exc))

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('wb') as stream:
        stream.write(shim)
        stream.write(tail)
    os.chmod(output, 0o600)
    print('Wrote %s (%d-byte shim + %d-byte private DTB list, %d trees; %d Amber candidates)' %
          (output, len(shim), len(tail), count, amber_matches))


if __name__ == '__main__':
    main()
