# Amber platform port

Amber-specific work lives here so the existing Sweet platform remains unchanged.

## Current status

- The development branch is `codex/amber-port`.
- The attached USB target is in fastboot mode. `fastboot devices` sees one target; macOS reports only a generic Android USB interface. Its model has not been verified from the device.
- Public Yandex/LineageOS sources identify the Yandex Phone as model `YNDX-000SB`, device `Amber`, on the Snapdragon 630 family. See [`config/board.yaml`](config/board.yaml) for sourced facts and unresolved live measurements.
- No Amber DTB/DTBO, Android boot image, memory map, or panel/touch probe has been captured in this checkout.

## Porting direction

1. Capture the target's boot image and live device tree read-only, and record their hashes and source. Do not use the Sweet DT as an Amber substitute.
2. Keep the existing `fastboot boot` shim path as the first boot-chain candidate. It is already proven in this repository on Sweet; Amber ABL acceptance and handoff details still need a temporary boot test.
3. Reuse generic XNU and iOS compatibility changes from Sweet. Keep CPU topology, interrupt/timer wiring, memory carve-outs, display, touch, and storage behind Amber-specific platform configuration and drivers.
4. Reuse the framebuffer left by ABL for the first display milestone. Do not start with an Adreno 508 driver.
5. Treat OpenDuet as an alternate boot architecture. It supplies an ABL-launched UEFI layer and is useful as a reference for relocatable boot code, FDT parsing, memory maps, and GOP; its current payload contract is for HakiOS and is not a drop-in XNU `boot_args` producer.
6. Treat UniXNU as an architecture reference for a UEFI plus driver-package model. It introduces a different platform and driver-loading stack; first establish whether the smaller Sweet shim can hand off correctly before adopting that extra layer.

## Safety and artifact handling

Initial work is read-only. Keep device serials, calibration data, dumps, and proprietary Apple files out of git. Prefer temporary `fastboot boot` experiments. Do not flash or erase partitions without the explicit approval required by the project instructions.
