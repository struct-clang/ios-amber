# Amber platform port

Amber-specific work lives here so the working Sweet platform remains intact.

## Current status

- Development branch: `codex/amber-port`.
- Identity is confirmed from live Android properties and the recovery device tree: Yandex YNDX-000SB / Amber, Qualcomm SDM630 (SoC ID 318, revision 1.0), eight Cortex-A53 cores, Android 10.
- The live tree reports two DRAM banks, GICv3, a 19.2 MHz ARM generic timer, and PSCI through SMC. The running storage is MMC/eMMC, despite generic UFS nodes elsewhere in the SoC tree.
- Recovery reports the active slot as `_b`. A private copy of `boot_b` and the live device tree are under the system temp directory, outside this checkout. Neither dump is committed.
- Display is 1080x2160 at 32 bpp, stride 4352, with a Himax HX83112A Truly MIPI DSI panel. Touch is Himax at I2C 0x48 with GPIO 67 interrupt / GPIO 66 reset.
- The scanout physical address and pixel channel order remain unknown. The 0x9d400000 splash reservation is only a candidate location. No custom Amber image has been booted.
- `python3 tools/mkadt.py /private/tmp/amber-profile.adt --amber` now creates an opt-in Amber ADT using the measured CPU, DRAM, timer, and GIC values. It labels the splash address as a candidate. The existing shim still supplies Sweet framebuffer arguments, so this generated ADT must not be paired with a boot image yet.
- Latest ADB probe found the handset in recovery. An `adb reboot` was issued to return it to Android; the immediate ADB listing showed no device while it restarted. No partition was written.

See [`config/board.yaml`](config/board.yaml) for measured values and explicit unknowns. The exact observations and next implementation step are in the Amber handoff at the top of [`../NOTES.md`](../NOTES.md).

## Porting direction

1. Make the shim consume board-specific framebuffer settings from the selected ADT/payload. The Sweet build still assumes a 2400-pixel display and puts the kernel at 0xb0000000, where Amber reserves ramoops.
2. Select Amber's upper DRAM bank for the initial kernel placement, subject to checking XNU's phys/virt mapping and memory allocator limits. This avoids the observed low-bank carve-outs; keep the bank's measured 0x7e4c0000 size.
3. Keep the direct shim-to-XNU handoff as the first boot-chain candidate. OpenDuet's ABL-launched UEFI and UniXNU are useful references, but neither is a drop-in XNU `boot_args` producer for this tree.
4. Keep hardware-specific CPU topology, interrupt/timer wiring, memory reservations, display, touch, and storage in Amber code/configuration. Reuse generic XNU and iOS compatibility work from Sweet.
5. Resolve the framebuffer base and channel order before enabling the display path. Reuse the ABL scanout once mapped correctly; CPU rendering is the priority and no Adreno driver is needed for the initial interface.
6. Identify which of the two possible HX83112A panel variants is active from the live tree and implement its touch reset, power and interrupt sequence through the existing HID integration.

## Related port review

[`lopro104/ios-sunfish`](https://github.com/lopro104/ios-sunfish) is archived and points implementation to HakiOS kernel/device repositories. Its Pixel 4a target uses SM7150, UFS, an OLED panel, and ST FTM5 touch; those drivers do not match Amber. Its ABL → U-Boot → EFI loader → XNU chain remains a fallback if the direct shim cannot work on Amber.

## Discovery and artifact handling

`python3 tools/amber-discover.py` reads selected Android properties, procfs values, and the live DTB from one ADB-visible device. `--capture-active-boot` also attempts a read-only capture of the active A/B boot partition. Output defaults to a mode-0700 folder under system temp; the tree and boot image may contain device-specific data. Keep captures, serials, calibration data, and proprietary Apple firmware out of git. Prefer temporary `fastboot boot` experiments. Do not flash or erase partitions without the explicit approval required by the project instructions.
