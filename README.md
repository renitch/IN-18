# IN-18 nixie clock (ESP32-C3)

A six-tube IN-18 clock on one single-sided, through-hole board: schematic, PCB, firmware and a 3D-printable top plate.

![Top plate with six collars](case/preview-assembled.png)

> **High voltage.** The tube supply is 150 to 220 V DC (190 V on the built clock) and stays on whenever the clock has power. Unplug it and let the capacitors discharge before touching the board.

## What it does

- Time from GPS, NTP over Wi-Fi, or a DS3231 RTC, in that order. GPS is used only with a fix inside Ukraine and 60 s of stable data, because spoofed signals are common there (see `gps_log.h`; change the outline for another country).
- Web page for all settings, with a GPS log, tube recovery, nightly cathode care and firmware updates from GitHub or a file.
- One addressable LED under each tube.

## Files

| Path | Content |
|---|---|
| `firmware/IN18Clock/` | Firmware. [README](firmware/IN18Clock/README.md): build, first start, web page, updates |
| `firmware/release/` | Ready firmware (`IN18Clock.bin`), its signed version file for updates from the clock's web page, and the script that makes them |
| `hardware/IN18_ESP32_Schematic.pdf` | Schematic, one A2 sheet with every wire drawn |
| `hardware/IN18_ESP32_Assembly.pdf` | Assembly instructions: placement, values, pinouts, jumpers, cables, order of work |
| `hardware/IN18_ESP32_PCB.pdf` | Board drawings: 1:1 copper (print at 100 %), placement, drilling, jumpers |
| `hardware/IN18_ESP32_BOM.csv` | Parts list. Prices and stock are from December 2026 |
| `hardware/KiCadPro10.kicad_pcb` | The board (265 x 76 mm) for KiCad 9 or newer |
| `hardware/IN18_PCB24.zip` | Gerber and drill files, ready to order (PCB24 file names) |
| `hardware/schematic_source/` | Python source of the schematic PDF |
| `case/` | 3D-printable top plate: three STL parts and the OpenSCAD source. [README](case/README.md) |

## Main parts

ESP32-C3 SuperMini, 3x 74HCT595, 6x K155ID1, MAX1771 high-voltage module, 5 V switching regulator, DS3231 module, GN-701 GPS module, 6x 5 mm addressable LED, 12 V input.

## Notes for building

- Fit **74HCT595**, not 74HC595. The ESP32 gives 3.3 V, and an HC input at 5 V needs about 3.5 V.
- Compare your SuperMini with the pinout in the assembly PDF before plugging it in.
- Set the high voltage before inserting the tubes.
- The factory access-point password (`AP_PASS` in `config.h`) is public. Set your own on the Wi-Fi tab after the first start. The firmware update password is random for each clock.

## Rebuilding

```sh
sh firmware/IN18Clock/build.sh COM5       # firmware: compile and flash (arduino-cli, esp32 core 3.x)

pip install reportlab pillow              # schematic PDF
CLOCK_SET=pro10 python hardware/schematic_source/clock_schematic_wired.py --outdir .
```

## Licence

Copyright (c) 2026 renitch

- **Code** (`firmware/`): [MIT](LICENSE).
- **Hardware** (`hardware/` with the schematic source, and `case/`): [CERN-OHL-P-2.0](hardware/LICENSE), CERN Open Hardware Licence Version 2 - Permissive.
