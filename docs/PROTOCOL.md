# Nakamichi AV1: USB protocol, `.upg` format and firmware notes

Reverse-engineered from the official flasher (`Nakamichi_AVR_upgrade.exe`, VB6 native code,
ToneWinner v1.08.0018) and the V1.52.02.65 MCU image, then checked on a real unit.
Addresses refer to that firmware version.

## Hardware (as identified)

- OEM ToneWinner (AD-7100HD II family, sibling of the Emotiva UMC-200).
- Main MCU: **STM32F103RF**. 16 KiB bootloader below `0x08004000`, application from `0x08004000` to `0x08084CF0`
  (vector table at `0x08004100`, version header at `0x08004000`).
- DSP1: Cirrus Logic HD decoder (Dolby/DTS), image “3.1.3.130320 FlashIMG”.
- DSP2: Cirrus **CS495314** post-processor (crossbar, room EQ, PLIIx, Neo:6, bass manager).
- ADV7623 (HDMI + OSD), CS42518 codec, SST25VF040B/080B SPI flashes.
- USB: a Silicon Labs bridge exposing a **vendor HID** interface: VID `0x10C4`, PID `0x1C02`,
  product “AD9300HD Receiver”, 64-byte input/output reports, no report ID. The flasher also accepts PID `0x1C01`.

## HID transport

Input and output reports carry a byte stream:

```
report (64 bytes, + report-id 0x00 on output):  [nvalid] [0x40 | counter & 0x3F] [nvalid bytes of stream]
```

Output reports go through the control endpoint (SET_REPORT), since the interface has a single IN endpoint.

## Frames

```
FA | (src << 4 | dst) | seq | len | data[len] | sum8(FA .. last data byte) | F5
```

Addresses seen on the internal bus: `1` front panel, `2` main MCU, `3` OSD/video processor, `A` PC (USB).
For example, `0x2A` is MCU → PC (debug text, replies), `0x21` MCU → panel (LEDs), `0x31` → panel display text,
`0x13` panel → MCU (keys / IR codes), `0x23`/`0x32` MCU ↔ OSD.

Debug text frames: `type 0x2A`, `data = 05 38 "mm:ss.mmm message"` (the MCU `printf` at `0x0803E714`).

## Host commands (PC → MCU, `dst = 2`)

| Data | Reply | Notes |
|---|---|---|
| `05 0B` | `05 12 "V1.52.02.65" … "Nakamichi AV1" "Mar 30 2015" "14:41:10"` | Version read (`0x0802A728`). |
| `05 2F 1D v0 m0 v1 m1` | `05 2F FF 34 <[0x20003871]> <[0x200038B4]> <[0x200038B5]>` | Debug flags: `0x200038B4 = old & ~m0 \| v0 & m0`; `0x200038B5 = old & ~m1 \| v1 & m1` (m1 & 0x1F). **RAM only.** |

`0x200038B5` bits:
- bit 1: mirror internal-bus frames to USB (`0x20002FE8 = 38B5 & 2`);
- bit 2 / bit 3: trace every command sent to DSP1 / DSP2 (buffer `0x20005334`, dumped by `0x0802FFF0`).

DSP trace frames: `type 0x2A`, `data[0] = 0x80 | dsp<<6 | (nchunks-1)<<3 | idx`, `data[1..3]` timestamp,
then little-endian 32-bit command words (pairs `address, value`, e.g. `90000000 00000011`).

Other `05 2F xx` sub-commands exist (EEPROM access `09`/`0A`, a DSP relay `1E` that triggers a full DSP
re-initialisation, GPIO/reset lines `25`, …). They are **not** exposed by the tools.

The firmware also contains a text control protocol (`#MENU UP`, `#VOL ?`, `#FL ?`, `#MODE DITECT`, …), most
likely for the RS-232 port. Not tested.

## Firmware update path (for reference)

The application itself handles the update commands (class `0x0C`, sub-commands `01`, `1B`, `1C`, `02` data,
`0A`, `0B` restart), preceded by `05 0B` (version) and `05 26` (model / flash space). The MCU section is
written to internal flash from `0x08004000`. The bootloader is not rewritten by a normal update
(`BootUpdate.BIN` is a separate, dangerous path: never use it).

## `.upg` container

- 0x40-byte plaintext header: `TYUPGRADE Nakamichi AV1`, `v152 20150330 xv0265`.
- Everything after it is XORed with an 8-byte ASCII key built from the firmware date (`20150330`):
  - section table from `0x40`: key `30201503`;
  - each section, from its own start: key `01503302`.
- Section table: 4 entries of 0x80 bytes from file offset `0x4A`. Each entry starts with big-endian
  `(length, length, file_offset)`, then name/date, chip, type/address and version string.

| # | Section | Length | Offset | Chip |
|---|---|---|---|---|
| 0 | OSD (`131106AV1_OSD`) | `0x982EE` | `0x24B` | SST25VF080 |
| 1 | DSP2 (`UMC2_DSP2_2013_04_17`) | `0xFB80` | `0x98539` | SST25VF040 |
| 2 | DSP1 (`DSP1_313`) | `0x72194` | `0xA80B9` | SST25VF040 |
| 3 | MCU (`150330AV1`) | `0x16A52F` | `0x11A24D` | STM32F103RF, load address `0x08004000` |

- The MCU section is Intel HEX text (its first `:` is missing). There is no global checksum: each HEX
  record carries its own. No image checksum was found in the application header.

## The DD+ LFE bug

Function `0x0803841A` builds the Dolby decoder configuration for format `0x0D` (DD+):

```
90000000 = base | (cfg[5] ? 0x11 : 0x01)     ; cfg = speaker config at 0x20005AEA, cfg[5] = subwoofer present
90000002 = 2                                  ; compression mode
90000003 / 90000004 = DRC cut / boost scale   ; 0x7FFFFFFF with MidNight Off (= no compression)
```

Bit `0x10` of `90000000` enables the decoder's LFE output. Patch: `0x080384C4` `01 21` → `11 21`.

DSP traces captured in DD+ with Subwoofer = No show the DSP2 bass manager already routing the LFE to the fronts
(`D700001D` / `D700001F` = `0x7FFFFFFF`). After the patch, `90000000 = 0x11` and the LFE reaches them.
