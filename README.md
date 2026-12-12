# Nakamichi AV1: Dolby Digital Plus LFE fix (no subwoofer)

A **one-byte patch** of the Nakamichi AV1 main-MCU firmware (V1.52.02.65). With **Subwoofer = No**,
the **LFE (.1) channel of Dolby Digital Plus** streams (Netflix, Disney+…) is now redirected to the
front speakers, exactly as it already was for DTS.

The repository also contains read-only macOS/Linux tools to talk to the AV1 over USB (version, live debug
log, DSP command traces), plus notes on the protocol.

> **Disclaimer.** Unofficial, provided as is, without any warranty. Flashing firmware always carries a risk,
> especially on a device that is no longer supported. Tested on one AV1 (October 2026). Read everything
> below before flashing.

## The problem

- Setup: no subwoofer (*Speaker config → Subwoofer = No*), fronts **Large**.
- **DTS**: the LFE is redirected to the fronts. OK.
- **DD+** (the front display shows `DOLBY DIGITAL Plus 48K 3/2+LFE`): **the LFE is lost**, with no rumble
  at all. LFE Level, MidNight and Dolby mode settings make no difference.

## Root cause

The main MCU (STM32F103RF) programs the Dolby decoder (DSP1, Cirrus Logic) through a control register
`0x90000000`. **Bit 4 (0x10) enables the decoder's LFE output.** In the DD+ path (format code 0x0D,
function `0x0803841A`), the stock firmware sets that bit **only when a subwoofer is configured**:

```
0x080384BA  ldr   r1, =0x20005AEA     ; speaker configuration
0x080384BC  ldrb  r1, [r1, #5]        ; cfg[5] = subwoofer present?
0x080384BE  cbz   r1, +4
0x080384C0  movs  r1, #0x11           ; yes -> LFE output on
0x080384C2  b     +2
0x080384C4  movs  r1, #1              ; no  -> LFE output off   <== patched
0x080384C6  orrs  r0, r1              ; -> written to 0x90000000
```

So with Subwoofer = No, the Dolby decoder simply discards the LFE. The post-processor (DSP2 bass manager)
is correctly configured to send the LFE to Large fronts in that case, but it receives nothing. The DTS
decoder always outputs its LFE, which is why DTS was fine.

## The patch

**One byte**, in the MCU section only:

| Address | Stock | Patched | Instruction |
|---|---|---|---|
| `0x080384C4` | `01 21` | `11 21` | `movs r1,#1` → `movs r1,#0x11` |

Only the Dolby Digital Plus path is affected. DTS, PCM and everything else are unchanged. The firmware still
reports **V1.52.02.65**. You recognise the patch by its effect: LFE rumble on the fronts in DD+.

## Files

| Path | |
|---|---|
| `firmware/Nakamichi AV1_v1_520265_20150330.upg` | Official firmware V1.52.02.65 (also distributed by Nakamichi as `Nakamichi_Latest_Firmware.zip`). |
| `firmware/Nakamichi AV1_v1_520265_LFEFIX.upg` | Patched firmware. |
| `firmware/SHA256SUMS.txt` | Checksums. |
| `make_lfefix.py` | Rebuilds the patched `.upg` from the official one (Python 3, no dependencies). It refuses any other input and checks the result. |
| `tools/` | USB tools (see below). |
| `docs/PROTOCOL.md` | USB protocol, `.upg` format and the firmware addresses involved. |

```
b133abd27c1e7e1d1992f0bab650ce9c2fe3dbdfccb313177ca44fcad9e9c397  official V1.52.02.65
b82ee64e722795d1ce6b758887ed1897d7454ba2cdac47f49f04ef2fa3de4ce5  LFEFIX
```

To build the patched file yourself from the official one:

```
python3 make_lfefix.py "firmware/Nakamichi AV1_v1_520265_20150330.upg"
```

## Flashing

Use the **official Nakamichi flasher** (`Nakamichi_AVR_upgrade.exe`, Windows, shipped in the same
`Nakamichi_Latest_Firmware.zip`). The AV1 talks to it over **HID**, so no USBXpress driver is needed.
It worked from a Windows 11 virtual machine (VirtualBox on a Mac).

1. Power the computer from the mains and disable sleep.
2. Copy the `.upg` to a **local** disk. Reading it from a network share made a flash fail.
3. In the flasher: *Open file*, then **tick only the `AV1` (STM32) line**. Leave OSD, DSP1 and DSP2 unticked.
   Select **“Re-programming”**, then **Start**.
4. **Never power off the AV1 during the write.**
5. **Afterwards, do *System Setup → Load default*** and reconfigure (fronts Large, **Subwoofer = No**, levels,
   distances, HDMI options, EQ). After flashing, some stored settings were corrupted: distances all at
   0.0 m and a filter dulling the fronts' treble on every input. Load default fixed it.

Virtual-machine notes:
- Use a **USB 3 (xHCI)** controller. USB 1.1 emulation made a flash fail.
- Let a USB filter (10C4:1C02) attach the AV1 when the VM starts. Do not re-attach it by hand while the VM runs.
- The flasher may report **“Fail” at the very end**: the AV1 reboots and the VM does not grab it again.
  If the AV1 then shows its normal display, the write succeeded. `tools/av1cmd.py version` confirms it is alive.

If the AV1 is stuck on **“Upgrade main CPU”** after an interrupted write, **leave it powered**. The bootloader
is not touched. Fix the cause and re-flash the `AV1` section (this recovery was tested).

**Rollback:** same procedure with the official `.upg`, then Load default.

**Do not** flash the Tonewinner AD-7100HD II firmware on an AV1: different MCU (STM32F103RE), `_CN` build.

**Tried and rejected:** also zeroing the Dolby DRC scale factors (`0x90000003/04`). `0` means **maximum**
compression (crushed dialogue), and `0x7FFFFFFF` means none. With MidNight Off, the stock firmware already
sends `0x7FFFFFFF`, so there is nothing to fix there.

## USB tools (macOS / Linux)

Python 3 + [hidapi](https://pypi.org/project/hidapi/) (`pip install -r requirements.txt`). The AV1 enumerates as
a vendor HID device `10C4:1C02` (“AD9300HD Receiver”, ToneWinner). No driver is needed on macOS.

| Tool | What it does | Writes to the AV1? |
|---|---|---|
| `tools/av1log.py` | Records the AV1's live debug log (timestamped `.log` + raw `.raw.hex` in `./logs`). `--replay` decodes a capture offline. | **No**, input reports only. |
| `tools/av1cmd.py` | A short whitelist of commands, **dry-run by default** (prints the frame). `--send` asks you to type the command name. | Only the commands below. |
| `tools/dsptrace.py` | Decodes DSP1/DSP2 command traces from a `.raw.hex` capture. | No. |
| `tools/dspdiff.py` | Diffs the DSP commands between two line ranges of a decoded trace. | No. |

`av1cmd.py` commands:

| Command | Effect |
|---|---|
| `version` | Reads the firmware version (the same frame the official flasher sends first). |
| `flags-read` | Reads the debug flags without changing them. |
| `debug-on` / `debug-off` | Sets/clears a **RAM** flag that mirrors internal-bus traffic (front panel, OSD) to USB. |
| `dsptrace-on` / `dsptrace-off` | Sets/clears **RAM** flags that make the MCU copy every DSP1/DSP2 command to USB. |

The flags live in RAM only and **are cleared when the AV1 is powered off** (verified). There is deliberately
no raw-send mode, and nothing that touches flash, EEPROM, reset or the bootloader.

Typical session (DSP trace of a format change):

```
cd tools
python3 av1cmd.py dsptrace-on --send      # type "dsptrace-on" to confirm
python3 av1log.py -t ddplus -q            # in another terminal; switch input on the AV1 to force a reconfiguration
python3 dsptrace.py logs/av1-ddplus-*.raw.hex
python3 av1cmd.py dsptrace-off --send
```

## How it was found (summary)

- The official Windows flasher (VB6 native code) and the MCU firmware were reverse-engineered to get the
  USB framing. Details are in `docs/PROTOCOL.md`.
- The AV1 streams its debug `printf` over USB, and RAM-only debug flags make the MCU mirror every command it
  sends to the DSPs.
- Comparing traces in DD+, Subwoofer = Yes vs No differs on the decoder side only by `0x90000000 = 0x11` vs
  `0x01`. With Subwoofer = Yes, the LFE does come out of the sub output in DD+.
- After flashing the patch, the trace shows `0x90000000 = 0x11` with Subwoofer = No, and the LFE is audible on
  the fronts.

## License

Scripts and documentation: MIT (see `LICENSE`). The firmware files in `firmware/` are Nakamichi's
property and are **not** covered by that license. They are included only so the patch can be checked
and reproduced. See `firmware/NOTICE.md`.
