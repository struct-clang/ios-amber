#!/usr/bin/env python3
"""Read Amber candidate hardware data from one ADB-visible Android device.

All output defaults to a mode-0700 directory under the system temp directory,
outside the repository. The tool never writes to the phone.
"""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[1]
PROPERTIES = (
    "ro.product.model",
    "ro.product.device",
    "ro.product.name",
    "ro.product.manufacturer",
    "ro.board.platform",
    "ro.hardware",
    "ro.soc.model",
    "ro.soc.manufacturer",
    "ro.boot.hardware",
    "ro.boot.slot_suffix",
    "ro.bootloader",
    "ro.build.type",
    "ro.build.version.release",
    "ro.build.version.sdk",
    "ro.build.version.incremental",
    "ro.build.version.security_patch",
)


def run(args, *, check=False):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=check)


def adb_bytes(*args):
    result = run(["adb", "-d", *args])
    if result.returncode != 0:
        return b""
    data = result.stdout
    if any(marker in data.lower() for marker in
           (b"permission denied", b"no such file or directory", b"operation not permitted")):
        return b""
    return data


def secure_tree(root):
    for current, dirs, files in os.walk(root):
        os.chmod(current, 0o700)
        for name in files:
            os.chmod(Path(current) / name, 0o600)
        for name in dirs:
            os.chmod(Path(current) / name, 0o700)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        help="private output directory (must be outside this repository)")
    parser.add_argument("--capture-active-boot", action="store_true",
                        help="read the active boot slot image into the private output directory")
    opts = parser.parse_args()

    if shutil.which("adb") is None:
        parser.error("adb is not installed")

    devices = run(["adb", "devices", "-l"])
    online = [line for line in devices.stdout.decode("utf-8", "replace").splitlines()[1:]
              if line.split() and line.split()[1] in ("device", "recovery")]
    if len(online) != 1:
        print("Expected exactly one authorized ADB device; found %d. "
              "No device data was collected." % len(online), file=sys.stderr)
        return 2

    state = run(["adb", "-d", "get-state"])
    if state.returncode != 0 or state.stdout.strip() not in (b"device", b"recovery"):
        print("ADB device is not ready; no device data was collected.", file=sys.stderr)
        return 2

    if opts.output_dir:
        out = opts.output_dir.expanduser().resolve()
        if out == REPO_ROOT or REPO_ROOT in out.parents:
            parser.error("output directory must be outside the repository")
        out.mkdir(mode=0o700, parents=True, exist_ok=False)
        os.chmod(out, 0o700)
    else:
        out = Path(tempfile.mkdtemp(prefix="amber-discovery-"))
        os.chmod(out, 0o700)

    lines = ["Amber hardware discovery (read-only)", ""]
    for prop in PROPERTIES:
        result = run(["adb", "-d", "shell", "getprop", prop])
        value = result.stdout.decode("utf-8", "replace").strip()
        lines.append("%s=%s" % (prop, value if result.returncode == 0 else "<unavailable>"))

    for name, remote in (("meminfo.txt", "/proc/meminfo"),
                         ("cpuinfo.txt", "/proc/cpuinfo"),
                         ("iomem.txt", "/proc/iomem")):
        data = adb_bytes("exec-out", "cat", remote)
        if data:
            (out / name).write_bytes(data)
            os.chmod(out / name, 0o600)
            lines.append("%s=%s captured (%d bytes)" % (remote, name, len(data)))
        else:
            lines.append("%s=<unavailable>" % remote)

    # Device-tree data can include hardware addresses and unique IDs. It
    # remains local with owner-only permissions and is never printed.
    dtb = adb_bytes("exec-out", "cat", "/sys/firmware/fdt")
    if dtb.startswith(b"\xd0\x0d\xfe\xed"):
        dtb_path = out / "device.dtb"
        dtb_path.write_bytes(dtb)
        os.chmod(dtb_path, 0o600)
        digest = hashlib.sha256(dtb).hexdigest()
        lines.append("/sys/firmware/fdt=device.dtb (%d bytes, sha256 %s)" % (len(dtb), digest))
        dtc = shutil.which("dtc")
        if dtc:
            dts_path = out / "device.dts"
            fd = os.open(dts_path, os.O_CREAT | os.O_WRONLY, 0o600)
            os.close(fd)
            decoded = run([dtc, "-I", "dtb", "-O", "dts", "-o", str(dts_path), str(dtb_path)])
            os.chmod(dts_path, 0o600)
            if decoded.returncode == 0:
                lines.append("decompiled=device.dts")
            else:
                lines.append("decompiled=<dtc failed>")
    else:
        captured = False
        for remote in ("/sys/firmware/devicetree/base", "/proc/device-tree"):
            tree = out / "device-tree"
            pulled = run(["adb", "-d", "pull", remote, str(tree)])
            if pulled.returncode != 0 or not tree.is_dir():
                shutil.rmtree(tree, ignore_errors=True)
                continue
            secure_tree(tree)
            files = sum(len(names) for _, _, names in os.walk(tree))
            if files == 0:
                shutil.rmtree(tree, ignore_errors=True)
                continue
            lines.append("%s captured as device-tree (%d property files)" % (remote, files))
            dtc = shutil.which("dtc")
            if dtc:
                dts_path = out / "device.dts"
                fd = os.open(dts_path, os.O_CREAT | os.O_WRONLY, 0o600)
                os.close(fd)
                decoded = run([dtc, "-I", "fs", "-O", "dts", "-o", str(dts_path), str(tree)])
                os.chmod(dts_path, 0o600)
                lines.append("decompiled=%s" % ("device.dts" if decoded.returncode == 0 else "<dtc failed>"))
            captured = True
            break
        if not captured:
            lines.append("live device tree=<unavailable>")

    if opts.capture_active_boot:
        slot_result = run(["adb", "-d", "shell", "getprop", "ro.boot.slot_suffix"])
        slot = slot_result.stdout.decode("ascii", "ignore").strip()
        if slot not in ("_a", "_b"):
            lines.append("active boot image=<slot unavailable; not captured>")
        else:
            image = out / ("boot%s.img" % slot)
            captured_boot = run(["adb", "-d", "exec-out", "cat",
                                 "/dev/block/bootdevice/by-name/boot%s" % slot])
            if (captured_boot.returncode == 0 and captured_boot.stdout and
                    not any(marker in captured_boot.stdout.lower() for marker in
                            (b"permission denied", b"no such file", b"operation not permitted"))):
                image.write_bytes(captured_boot.stdout)
                os.chmod(image, 0o600)
                digest = hashlib.sha256(captured_boot.stdout).hexdigest()
                lines.append("active boot image=%s (%d bytes, sha256 %s)" %
                             (image.name, len(captured_boot.stdout), digest))
            else:
                lines.append("active boot image=<unavailable; read denied>")

    report = out / "hardware.txt"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(report, 0o600)
    print("Read-only inventory saved to %s" % out)
    print("Review hardware.txt; the directory may contain unique device data and must stay out of git.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
