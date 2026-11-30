# Amber platform port

Amber-specific work lives here so the working Sweet platform remains intact.

## Current status

- Development branch: `codex/amber-port`.
- Identity is confirmed from live Android properties and the recovery device tree: Yandex YNDX-000SB / Amber, Qualcomm SDM630 (SoC ID 318, revision 1.0), eight Cortex-A53 cores, Android 10.
- The live tree reports two DRAM banks, GICv3, a 19.2 MHz ARM generic timer, and PSCI through SMC. The running storage is MMC/eMMC, despite generic UFS nodes elsewhere in the SoC tree.
- Recovery reports the active slot as `_b`. A private copy of `boot_b` and the live device tree are under the system temp directory, outside this checkout. Neither dump is committed.
- Display is 1080x2160 at 32 bpp, stride 4352, with a Himax HX83112A Truly MIPI DSI panel. Touch is Himax at I2C 0x48 with GPIO 67 interrupt / GPIO 66 reset.
- The scanout physical address and pixel channel order remain unknown. The 0x9d400000 splash reservation is only a candidate location. No custom Amber image has been booted.
- `python3 tools/mkadt.py /private/tmp/amber-profile.adt --amber` creates an opt-in Amber ADT using the measured CPU, DRAM, timer, and GIC values. `BOARD=amber` selects matching compile-time console/MMU/boot-video dimensions in the shim. Both mark 0x9d400000 as the current framebuffer candidate, not a confirmed scanout base.
- `tools/amber-boot.py` extracts the 79 concatenated FDTs after the gzip stream in the captured Android boot-v0 kernel, verifies one tree matches SDM630 msm-id 318 / Amber board-id 8, and appends the list to a shim Image. `tools/mkbootv0.py` wraps that kernel plus a ramdisk using the stock header's load addresses. A synthetic image round-trip through `tools/unpack_bootv2.py` verified header v0 and exact kernel/ramdisk bytes.
- The AArch64 shim now links locally with Homebrew LLD and packages as `shim/out/shim-boot-amber.img` using the captured stock boot-v0 header and matched DTB list. The artifact has no XNU payload and has not been booted. `gh` is installed, but GitHub CLI is not authenticated, so the XNU Actions build is pending `gh auth login`.
- `shim/build.sh` accepts `CROSS_CC`, `CROSS_OBJCOPY`, `CROSS_READELF`, `CROSS_NM`, `CROSS_CFLAGS`, and `HOST_CC`, and no longer relies on GNU awk's `strtonum` when sizing the image.
- After the recovery capture, `adb reboot` returned the handset to Android and ADB confirmed `device`. Android shell cannot read the live FDT or `/proc/iomem`; the owner-private recovery capture supplies those values. No partition was written.
- `tools/mkadt.py --amber` emits XNU's one-cell CPU `reg` ABI with MPIDRs `0–3` and `0x100–0x103`, plus the iPhone X logical canvas over Amber's physical panel. XNU patch `0082` adds an `AMBER` machine-config option, uses ARMv8-A crypto flags, adapts the Sweet CPU topology check, and scales touch coordinates for Amber's 1080x2160 panel. Patch syntax/context was checked against reconstructed source snippets; it has not been built with XNU.
- Amber's XNU profile now omits Sweet's `__ARM_16K_PG__` define, selecting XNU's 4 KB kernel granule while retaining the 16 KB 64-bit user mapping convention. Sweet keeps its existing 16 KB setting. This is based on the Cortex-A53 target and Arm's register definition; the live Amber `ID_AA64MMFR0_EL1` value is still unmeasured, so confirm it with an on-device shim read before relying on the profile.
- Sweet's early XNU framebuffer marker is disabled for AMBER because it hardcodes Sweet's 0x9c000000 framebuffer, 1080x2400 geometry, and 16 KB page-table layout. Amber's 0x9d400000 scanout address is still only a candidate, so do not re-enable early framebuffer writes until that address is confirmed and the 4 KB mapping is adapted.

See [`config/board.yaml`](config/board.yaml) for measured values and explicit unknowns. The exact observations and next implementation step are in the Amber handoff at the top of [`../NOTES.md`](../NOTES.md).

## Porting direction

1. Re-authenticate GitHub CLI with `gh auth login -h github.com`, verify `gh auth status`, then build XNU with `MACHINE_CONFIG=AMBER` through the macOS workflow. Local shim linking and Android boot-v0 packaging now work; the current image has no XNU payload.
2. Verify XNU's phys/virt mapping and allocator behavior against Amber's 0x100000000+0x7e4c0000 upper bank, with the kernel and ramdisk inside it and away from low-bank ramoops.
3. Build a temporary Amber image and test ABL acceptance through `fastboot boot` without writing partitions.
4. Validate the splash-base candidate and pixel channel order on a temporary boot; CPU rendering is the priority and no Adreno driver is needed for the initial interface.
5. Implement the HX83112A touch reset, power, and interrupt sequence through the existing HID integration, then continue through launchd, backboardd, and SpringBoard.

## Related port review

[`lopro104/ios-sunfish`](https://github.com/lopro104/ios-sunfish) is archived and points implementation to HakiOS kernel/device repositories. Its Pixel 4a target uses SM7150, UFS, an OLED panel, and ST FTM5 touch; those drivers do not match Amber. Its ABL → U-Boot → EFI loader → XNU chain remains a fallback if the direct shim cannot work on Amber.

## Discovery and artifact handling

`python3 tools/amber-discover.py` reads selected Android properties, procfs values, and the live DTB from one ADB-visible device. `--capture-active-boot` also attempts a read-only capture of the active A/B boot partition. Output defaults to a mode-0700 folder under system temp; the tree and boot image may contain device-specific data. Keep captures, serials, calibration data, and proprietary Apple firmware out of git. Prefer temporary `fastboot boot` experiments. Do not flash or erase partitions without the explicit approval required by the project instructions.
