# IN-18 clock firmware (ESP32-C3 SuperMini, KiCadPro10 board)

## Build and flash

```sh
sh firmware/IN18Clock/build.sh         # compile
sh firmware/IN18Clock/build.sh COM5    # compile + upload
```

- Needs arduino-cli with the esp32 core 3.x. Board: ESP32C3 Dev Module with USB CDC On Boot enabled.
- `display_map.h` is generated from the PCB (cathode wiring and 595 bit order), so always use the one of the board you built.

## Update over Wi-Fi

Open the **Update** tab, enter the update password and choose the source:

- **From GitHub:** press *Check*, then *Install*. The phone or computer that shows the page downloads the release from `firmware/release/` and passes it to the clock, so the clock itself needs no internet.
  - No internet while connected to the clock's access point? Leave the page open, switch to a network with internet, press *Check*, connect to the clock again and press *Install*.
- **From a file:** choose `IN18Clock.bin` (or your own `build/IN18Clock.ino.bin`, not the merged one) and press *Install*.

The tubes are dark meanwhile. After the restart the new firmware is on probation for 60 s (`OTA_CONFIRM_S`). If it crashes, hangs or loses power before that, the clock starts the old one again.

- **Password:** made at random on the first start, kept in the clock's settings (not in the `.bin`) and printed in the serial log at every start. It can be changed on the Update tab. Five wrong tries lock it for a minute.
- **Checks:** ESP32-C3 image, IN-18 clock marker, complete and undamaged (SHA-256). GitHub releases must also carry the right signature (ECDSA P-256, `OTA_PUBKEY` in `config.h`). Your own files are not signed: whoever has the password can install any file with the marker.
- *Go back* on the same tab starts the firmware in the other slot.
- The partition scheme is `min_spiffs` (two 1.9 MB app slots). Use the same one in the Arduino IDE. A USB upload always works and starts from the first slot.
- If a new firmware runs but its web page does not work, only USB helps.

### Publishing a release

Raise `FW_VERSION` in `config.h`, build, then run `python firmware/release/release.py --key <private key>.pem --notes "what is new"` and push. GitHub can serve the old files for about 5 minutes. For your own fork, create a key and change `FW_URL` and `OTA_PUBKEY` in `config.h`.

## First start

1. Without a Wi-Fi setting the clock opens the access point **IN18-Clock** (factory password `nixie1818`).
2. Open http://192.168.4.1. On the **Wi-Fi** tab press *Search*, pick your network, enter the password and press *Save*. The clock restarts and joins it (this can take up to a minute).
3. After it joins your Wi-Fi it is at http://in18.local, or at the IP address shown on the Wi-Fi tab and in the serial log. The device you open it from must be on the same network. The access point switches off 5 minutes later.

## Web page

The page shows the live time and the state of GPS, RTC and Wi-Fi at the top. The settings are on tabs:

- **Display:** tube brightness, 12/24 h, date on/off, tube test.
- **Night:** on/off, start and end hour, tube brightness at night.
- **Lights:** off / colour / rainbow / breathing, colour picker with presets, brightness.
- **Time:** *Set time* takes the time of the phone that shows the page (also corrects the RTC). Time zone from a list of cities with UTC offsets. Summer time is automatic. A POSIX TZ string that is not in the list still works and is shown as *Custom*.
- **Care:** tube recovery (one weak digit per tube, 1 to 48 h, starts at once) and nightly care (start hour, duration).
- **GPS:** what the module receives now: diagnosis, time in the data (also without a fix), satellites and signal, raw lines.
- **Update:** firmware version, update over Wi-Fi, return to the previous firmware, update password.
- **Wi-Fi:** network search, password (empty = keep the saved one), password of the clock's own access point. The factory one is public: set your own. If you forget it, it is printed in the serial log (115200) at every start.

Changes are applied when you press *Save*. The page is in `web_ui.h`. The firmware reads its data from `/api/state`, saves through `/save` and scans networks through `/api/scan`.

## What it does

- **Time:** GPS (GN-701, NMEA RMC) is used first, if it is trusted (fix, coordinates in Ukraine, 60 s stable; see `gps_log.h`), then NTP (if Wi-Fi is set), then the DS3231.
  - The DS3231 keeps UTC and is written on every GPS/NTP sync. Without GPS or NTP the clock re-reads it every 10 minutes.
  - The display shows local time from the POSIX time zone (default Kyiv, with summer time).
- **Tubes:** HH:MM:SS. The date (DD.MM.YY) shows for 3 s at second 30 (switchable). 12/24 h.
  - Brightness 1..10: software PWM by blanking the K155ID1 (code 15), 100 Hz.
- **Cathode care:** a short run over all digits at every minute change, and 10 s of all digits at every full hour.
- **Tube recovery:** the chosen digits burn at full brightness, also at night; tubes set to *time* show the time (dark in night mode). It survives a power cut.
- **Nightly care:** at 03:00 for 30 min by default: 3-9 on V1, 6-9 on V3/V5, all digits on V2/V4/V6. It also runs in night mode.
- **GPS time without a fix** is only shown, never used to set the clock.
- **Night mode:** hours from/to, tubes dimmed or off, LEDs off. The HV module stays on: the board has no HV control.
- **LEDs:** off / fixed colour / rainbow / breath (slow fade in and out, 4 s, own colour, default blue). Brightness is capped at 120/255, because U7 (K7805MT-500R4) gives only 0.5 A.
- **Tube test:** the *Run test* button on the Display tab shows every digit on every tube. It also runs once at power-up: 0 to 9 on all tubes, 0.5 s per digit (`STARTUP_TEST_RUNS`, `STARTUP_TEST_DIGIT_MS` in `config.h`).
- **Tube data:** SER/CLK use soft edges and 3 us pulses, and the frame is re-sent every 50 ms, so a corrupted one does not stay on the tubes (`HC_DRIVE`, `HC_PULSE_US`, `HC_REFRESH_MS` in `config.h`).
- **No time yet:** the zeros blink until a time source answers.

## Check on the real board

- **LEDs:** the data line is inverted by Q3, so the ESP pin idles HIGH; this is handled in the firmware.
  - For WS2811D-F5 LEDs (the kosmodrom replacement): if the colours are swapped, set `LED_ORDER_GRB 0` in `config.h`.
  - If they flicker, adjust the `LED_T*` timing in `config.h`.
- **GPS late:** NMEA arrives after the second it reports. If the clock is behind a reference, set `GPS_OFFSET_MS`.
- **Pins (KiCadPro10):** SER G0, CLK G1, SCL G3, SDA G4, GPS RX G8, LED data G6. G8 is also the on-board LED, so it flickers with GPS data. Boards before KiCadPro10 had a mirrored SuperMini footprint and other pins: do not use this build on them.
