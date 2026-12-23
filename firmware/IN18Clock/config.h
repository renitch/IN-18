// IN-18 ESP32-C3 clock - compile-time defaults. Most of them can be changed later on the web page
// (http://in18.local or http://192.168.4.1 when the clock runs its own access point).
#pragma once

// ---- firmware
#define FW_VERSION        "1.3.0"    // shown on the web page (Update); raise it for every release
#define OTA_CONFIRM_S     60         // a new firmware must run this long, otherwise the clock goes back to the old one

// GitHub releases: the web page downloads latest.json and IN18Clock.bin from here; the clock accepts them only if they
// are signed with the private key that belongs to OTA_PUBKEY (firmware/release/release.py). For your own fork change both.
#define FW_URL            "https://raw.githubusercontent.com/renitch/IN-18/main/firmware/release/"
#define OTA_PUBKEY        "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEXw37qDSwgKd9bFvWOs8JHue9xU1MunXbYYccKImNPRGueuvA4fHNSAUv669mk4tTksZvLKCFV/ip1tR2QYOzYA=="

// ---- time
#define DEFAULT_TZ        "EET-2EEST,M3.5.0/3,M10.5.0/4"   // POSIX TZ string: Kyiv (EET/EEST)
#define DEFAULT_24H       true
#define NTP_SERVER        "pool.ntp.org"
#define GPS_BAUD          9600       // GN-701 default
#define GPS_OFFSET_MS     0          // NMEA sentence arrives after the second it reports; add ms here if the clock is late
#define GPS_SERIAL_LOG_S  30         // GPS summary on the serial port every N seconds
#define RTC_RESYNC_MIN    10         // without GPS/NTP: re-read the DS3231 every N minutes (ESP clock drifts more)

// ---- display
#define DEFAULT_TUBE_BRIGHT   10     // 1..10 (software PWM by blanking the K155ID1, 100 Hz)
#define DEFAULT_SHOW_DATE     true   // DD.MM.YY for 3 s at second 30 of every minute
#define DEFAULT_NIGHT_ON      false
#define DEFAULT_NIGHT_FROM    23     // hour (local)
#define DEFAULT_NIGHT_TO      7
#define DEFAULT_NIGHT_BRIGHT  0      // 0 = tubes blank at night, 1..10 = dimmed
#define CLEAN_EVERY_HOUR_S    10     // cathode cleaning: all digits for N s at every full hour (0 = off)
#define STARTUP_TEST_RUNS     1      // power-up tube test: runs over 0..9 on all tubes (0 = off)
#define STARTUP_TEST_DIGIT_MS 500    // power-up tube test: time per digit
#define TEST_DIGIT_MS         1000   // web page tube test: time per digit
#define DEFAULT_CARE_ON       true   // nightly care: burn the rarely used digits (web page: Care)
#define DEFAULT_CARE_FROM     3      // hour (local)
#define DEFAULT_CARE_MIN      30     // minutes, 5..120
#define CARE_DIGIT_S          20     // nightly care: seconds per digit
#define REC_MAX_HOURS         72     // tube recovery: longest run
#define REC_SAVE_MIN          10     // tube recovery: save the remaining time this often (survives a power cut)
#define SLOT_ON_MINUTE        true   // quick "slot machine" run over all digits when the minute changes

// ---- 74HCT595 chain (tube data)
#define HC_PULSE_US       3          // setup / high / low time of each clock pulse, us (one frame = ~0.23 ms)
#define HC_DRIVE          GPIO_DRIVE_CAP_0   // weakest pin drive = softest edges (CAP_0..CAP_3; ESP default is CAP_2)
#define HC_REFRESH_MS     50         // re-send an unchanged frame this often, so a corrupted one is replaced (0 = off)

// ---- backlight LEDs (one 5 mm addressable LED under each tube, data line inverted by Q3)
// Kosmodrom delivers WS2811D-F5 instead of WS2812D-F5: check the colour order and, if colours are wrong, change it here.
#define LED_COUNT         6
#define LED_ORDER_GRB     1          // default colour order: 1 = GRB (WS2812D-F5), 0 = RGB (many WS2811 5 mm LEDs); web page: Lights
// bit timing, 0.1 us ticks (RMT at 10 MHz), as sent at the ESP pin. The LED sees each HIGH ~0.1 us shorter because
// R7 (2k2) pulls the line up slowly after Q3 turns off. Selectable on the web page (Lights -> LED type):
//   0 = WS2812 800 kHz   T0H 0.4  T0L 0.9  T1H 0.8  T1L 0.5   (firmware up to 2026-12-21)
//   1 = WS2811 800 kHz   T0H 0.3  T0L 1.0  T1H 0.7  T1L 0.6   (WS2811 high speed: 0.25 / 0.6 us +-0.15)
//   2 = WS2811 400 kHz   T0H 0.6  T0L 1.9  T1H 1.3  T1L 1.2   (WS2811 low speed: 0.5 / 1.2 us)
//   3 = WS2811D-F5 5 mm  T0H 0.3  T0L 1.4  T1H 1.3  T1L 0.4   (short 0, long 1: the Kosmodrom WS2811D-F5 read 1s as 0s
//       with a 0.7-0.8 us HIGH and 0s as 1s with 0.6 us, so its threshold is ~0.65 us; APA106 / PD9823-like timing)
#define DEFAULT_LED_TIMING 3
#define LED_DRIVER        1          // 1 = bit-bang with interrupts off (Wi-Fi-proof), 0 = RMT (ISR refill, Wi-Fi can break frames)
#define LED_SEND_TWICE    1          // send every frame twice (reset gap between): a single bad frame is overwritten
#define LED_REFRESH_MS    500        // re-send the current colours at least this often, even if unchanged
#define DEFAULT_LED_MODE  1          // 0 off, 1 fixed colour, 2 slow rainbow, 3 breath
#define DEFAULT_LED_RGB   0xFF5000   // warm orange
#define DEFAULT_BREATH_RGB 0x0040FF  // breath mode colour: blue
#define BREATH_PERIOD_MS  4000       // one full breath (in + out)
#define DEFAULT_LED_BRIGHT 60        // 0..255
#define LED_BRIGHT_MAX    120        // hard cap: U7 (K7805MT-500R4) gives only 0.5 A for everything

// ---- Wi-Fi
#define AP_SSID           "IN18-Clock"
#define AP_PASS           "nixie1818"  // factory password, >= 8 characters; change it on the web page (Wi-Fi tab)
#define HOSTNAME          "in18"
#define WIFI_TX_POWER     WIFI_POWER_8_5dBm   // ESP32-C3 SuperMini boards connect badly at full power
#define WIFI_RETRY_MS     15000      // station link down: try to (re)connect every 15 s ...
#define WIFI_RETRY_SLOW_MS 60000     // ... and after 5 failed tries only once a minute
