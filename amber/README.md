# Amber platform port

Amber-specific work lives here so the existing Sweet platform remains unchanged.

## Current status

- The development branch is `codex/amber-port`.
- The attached USB target is in fastboot mode. `fastboot devices` sees one target; macOS reports only a generic Android USB interface. Its model has not been verified from the device.
- Public Yandex/LineageOS sources identify the Yandex Phone as model `YNDX-000SB`, device `Amber`, on the Snapdragon 630 family. See [`config/board.yaml`](config/board.yaml) for sourced facts and unresolved live measurements.
- No Amber DTB/DTBO, Android boot image, memory map, or panel/touch probe has been captured in this checkout.
- The standard `fastboot reboot` request returned `remote: unknown command`; the handset remains in fastboot. Do not infer its identity from the generic USB descriptor.

## Porting direction

1. Capture the target's boot image and live device tree read-only, and record their hashes and source. Do not use the Sweet DT as an Amber substitute.
2. Keep the existing `fastboot boot` shim path as the first boot-chain candidate. It is already proven in this repository on Sweet; Amber ABL acceptance and handoff details still need a temporary boot test.
3. Reuse generic XNU and iOS compatibility changes from Sweet. Keep CPU topology, interrupt/timer wiring, memory carve-outs, display, touch, and storage behind Amber-specific platform configuration and drivers.
4. Reuse the framebuffer left by ABL for the first display milestone. Do not start with an Adreno 508 driver.
5. Treat OpenDuet as an alternate boot architecture. It supplies an ABL-launched UEFI layer and is useful as a reference for relocatable boot code, FDT parsing, memory maps, and GOP; its current payload contract is for HakiOS and is not a drop-in XNU `boot_args` producer.
6. Treat UniXNU as an architecture reference for a UEFI plus driver-package model. It introduces a different platform and driver-loading stack; first establish whether the smaller Sweet shim can hand off correctly before adopting that extra layer.

## Related port review

[`lopro104/ios-sunfish`](https://github.com/lopro104/ios-sunfish) is now archived and its README points implementation to `hakios_kernel_google_sunfish` and `hakios_device_google_sunfish`. It records a working iOS 16.5 Pixel 4a port, but its board is SM7150: its ST FTM5 touch controller, OLED panel path, UFS, and Qualcomm details are not Amber drivers. The reusable lesson is architectural: ABL → U-Boot → HakiOS EFI loader → XNU, with RAM-only test boots and a separate persistent install image. That chain is more elaborate than Sweet's direct shim, so it is a fallback if Amber's ABL handoff prevents the direct path.

The archived Sunfish tree is primarily port notes and tools; the device-specific kernel/loader implementation moved to the two HakiOS repositories. The repository also documents that its display renders at iPhone X dimensions and scales to the Pixel panel, while touch is ST FTM5 over QUP SE7. Neither is a hardware match for Amber's public Himax candidates and 1080x2160 panel.

## Safety and artifact handling

Initial work is read-only. `python3 tools/amber-discover.py` collects selected Android properties and readable memory/CPU/DTB data from exactly one authorized ADB device. It never writes to the phone and saves owner-only files under the system temp directory by default; the raw device tree can contain unique identifiers. Keep device serials, calibration data, dumps, and proprietary Apple files out of git. Prefer temporary `fastboot boot` experiments. Do not flash or erase partitions without the explicit approval required by the project instructions.
