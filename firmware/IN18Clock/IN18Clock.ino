// IN-18 nixie clock, ESP32-C3 SuperMini - firmware for the KiCadPro10 board (pins come from display_map.h).
//
// Hardware (see display_map.h, generated from the PCB by tools/clock_outputs.py):
//   3x 74HCT595 (SRCLK and RCLK tied: shift 24 bits, then ONE extra clock) -> 6x K155ID1 -> IN-18
//   KiCadPro10 pins: SER G0, CLK G1 (595s), SDA G4 / SCL G3 (DS3231 module),
//   GN-701 GPS NMEA on G8 (RX only; G8 is also the on-board LED, so it flickers with GPS data),
//   6x WS2812-type 5 mm LEDs on G6, data INVERTED by Q3 (2N7000): the ESP pin idles HIGH
//   HV comes from the MAX1771 module (set with its trimmer; not controlled by the firmware)
//
// Time: system clock in UTC. Sources: GPS (RMC) > NTP (if Wi-Fi is set) > DS3231. The RTC keeps UTC and is
// written whenever GPS or NTP gives a good time. Display: local time from the POSIX TZ string.
//
// Build: Arduino IDE or arduino-cli, board "ESP32C3 Dev Module", USB CDC On Boot: Enabled (see build.sh).

#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include "esp_cpu.h"
#include "driver/gpio.h"
#include "soc/gpio_reg.h"
#include <esp_sntp.h>
#include <esp_timer.h>
#include <sys/time.h>
#include <time.h>
#include "config.h"
#include "display_map.h"
#include "web_ui.h"
#include "gps_log.h"

// ============================================================================ settings (NVS)
struct Settings {
  String ssid, pass, tz, apPass;
  bool h24, showDate, nightOn, careOn;
  uint8_t careFrom, careMin;
  uint8_t bright, nightFrom, nightTo, nightBright;
  uint8_t ledMode, ledBright, ledTiming, ledGrb;
  uint32_t ledRgb, breathRgb;
} S;
Preferences prefs;

static bool apPassOk(const String &p) {                       // WPA2: 8..63 printable ASCII characters
  if (p.length() < 8 || p.length() > 63) return false;
  for (char c : p) if (c < 32 || c > 126) return false;
  return true;
}

void loadSettings() {
  prefs.begin("in18", true);
  S.ssid = prefs.getString("ssid", "");
  S.pass = prefs.getString("pass", "");
  S.apPass = prefs.getString("appw", AP_PASS);
  if (!apPassOk(S.apPass)) S.apPass = AP_PASS;
  S.tz = prefs.getString("tz", DEFAULT_TZ);
  S.h24 = prefs.getBool("h24", DEFAULT_24H);
  S.showDate = prefs.getBool("date", DEFAULT_SHOW_DATE);
  S.nightOn = prefs.getBool("night", DEFAULT_NIGHT_ON);
  S.bright = prefs.getUChar("bright", DEFAULT_TUBE_BRIGHT);
  S.nightFrom = prefs.getUChar("nfrom", DEFAULT_NIGHT_FROM);
  S.nightTo = prefs.getUChar("nto", DEFAULT_NIGHT_TO);
  S.nightBright = prefs.getUChar("nbright", DEFAULT_NIGHT_BRIGHT);
  S.ledMode = prefs.getUChar("lmode", DEFAULT_LED_MODE);
  S.ledBright = prefs.getUChar("lbright", DEFAULT_LED_BRIGHT);
  S.ledRgb = prefs.getUInt("lrgb", DEFAULT_LED_RGB);
  S.breathRgb = prefs.getUInt("brgb", DEFAULT_BREATH_RGB);
  S.ledTiming = prefs.getUChar("ltim", DEFAULT_LED_TIMING);
  S.ledGrb = prefs.getUChar("lgrb", LED_ORDER_GRB);
  S.careOn = prefs.getBool("care", DEFAULT_CARE_ON);
  S.careFrom = prefs.getUChar("cfrom", DEFAULT_CARE_FROM) % 24;
  S.careMin = constrain(prefs.getUChar("cmin", DEFAULT_CARE_MIN), 5, 120);
  prefs.end();
  S.bright = constrain(S.bright, 1, 10);
  S.nightBright = constrain(S.nightBright, 0, 10);
  S.ledBright = min<uint8_t>(S.ledBright, LED_BRIGHT_MAX);
  if (S.ledTiming > 3) S.ledTiming = DEFAULT_LED_TIMING;
  S.ledGrb = S.ledGrb ? 1 : 0;
}

void saveSettings() {
  prefs.begin("in18", false);
  prefs.putString("ssid", S.ssid);
  prefs.putString("pass", S.pass);
  if (S.apPass != AP_PASS) prefs.putString("appw", S.apPass);
  else if (prefs.isKey("appw")) prefs.remove("appw");
  prefs.putString("tz", S.tz);
  prefs.putBool("h24", S.h24);
  prefs.putBool("date", S.showDate);
  prefs.putBool("night", S.nightOn);
  prefs.putUChar("bright", S.bright);
  prefs.putUChar("nfrom", S.nightFrom);
  prefs.putUChar("nto", S.nightTo);
  prefs.putUChar("nbright", S.nightBright);
  prefs.putUChar("lmode", S.ledMode);
  prefs.putUChar("lbright", S.ledBright);
  prefs.putUInt("lrgb", S.ledRgb);
  prefs.putUInt("brgb", S.breathRgb);
  prefs.putUChar("ltim", S.ledTiming);
  prefs.putUChar("lgrb", S.ledGrb);
  prefs.putBool("care", S.careOn);
  prefs.putUChar("cfrom", S.careFrom);
  prefs.putUChar("cmin", S.careMin);
  prefs.end();
}

// ============================================================================ tubes: 74HCT595 chain
// The frame is written from a 1 ms esp_timer: brightness b (1..10) = digits shown b ms out of every 10 ms.
static volatile uint32_t gFrame = 0x00FFFFFF;   // all codes 15 = blank
static volatile uint8_t gBright = 10;           // 0 = blank
static uint32_t lastOut = 0xFFFFFFFF;
static volatile bool gHold = false;             // true = one blank frame, then silence (firmware update)

static inline void hcClockPulse() {
  digitalWrite(PIN_CLK, HIGH);
  delayMicroseconds(HC_PULSE_US);
  digitalWrite(PIN_CLK, LOW);
  delayMicroseconds(HC_PULSE_US);
}

static void hcWrite(uint32_t f) {
  // shift bit 23 first; RCLK = SRCLK, so the outputs show the shift register one clock late -> one extra clock
  for (int i = 23; i >= 0; i--) {
    digitalWrite(PIN_SER, (f >> i) & 1);
    delayMicroseconds(HC_PULSE_US);
    hcClockPulse();
  }
  digitalWrite(PIN_SER, LOW);
  delayMicroseconds(HC_PULSE_US);
  hcClockPulse();
}

static const uint32_t BLANK_FRAME = 0x00FFFFFF;   // every K155ID1 input = 15 -> no cathode lit

static void pwmTick(void *) {
  static uint8_t phase = 0;
  static uint16_t sinceWrite = 0;                  // ms since the last write
  if (gHold) {
    if (lastOut != BLANK_FRAME) hcWrite(BLANK_FRAME);
    lastOut = BLANK_FRAME;
    return;
  }
  phase = (phase + 1) % 10;
  uint32_t want = (phase < gBright) ? gFrame : BLANK_FRAME;
  sinceWrite++;
  // also re-send an unchanged frame: a false clock edge would otherwise leave wrong digits until the next change
  if (want != lastOut || (HC_REFRESH_MS > 0 && sinceWrite >= HC_REFRESH_MS)) {
    hcWrite(want);
    lastOut = want;
    sinceWrite = 0;
  }
}

// digits: 0..9, >9 = blank. tube 0 = left
void showDigits(const uint8_t d[6]) {
  gFrame = frame_for(d);
}

// ============================================================================ LEDs (inverted data line)
// LED_DRIVER 1 (default): bit-banged with interrupts off. The C3 RMT has no DMA: a 6-LED frame (144 symbols) does not
// fit its memory and is refilled from an interrupt, which Wi-Fi can delay -> gaps inside the frame -> the LEDs latch
// shifted bits (dark / wrong colours). One frame takes 0.18 ms (WS2811 slow: 0.36 ms) with interrupts off.
// LED_DRIVER 0: RMT as before.
static const uint8_t LED_TIM[4][4] = {{4, 9, 8, 5}, {3, 10, 7, 6}, {6, 19, 13, 12}, {3, 14, 13, 4}};   // {T0H,T0L,T1H,T1L} 0.1 us

#if LED_DRIVER == 0
static rmt_data_t ledBits[LED_COUNT * 24];
#endif
static uint8_t ledBytes[LED_COUNT * 3];

void ledsInit() {
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, HIGH);                     // ESP high = Q3 on = LED data line low (idle / reset)
#if LED_DRIVER == 0
  if (!rmtInit(PIN_LED, RMT_TX_MODE, RMT_MEM_NUM_BLOCKS_2, 10000000) &&
      !rmtInit(PIN_LED, RMT_TX_MODE, RMT_MEM_NUM_BLOCKS_1, 10000000))
    Serial.println("RMT init failed");
  rmtSetEOT(PIN_LED, HIGH);                        // line stays low between frames
#endif
}

#if LED_DRIVER == 1
static portMUX_TYPE ledMux = portMUX_INITIALIZER_UNLOCKED;

static void IRAM_ATTR ledsBitbang(const uint8_t *buf, int n, uint32_t c0h, uint32_t c0, uint32_t c1h, uint32_t c1) {
  const uint32_t mask = 1UL << PIN_LED;
  portENTER_CRITICAL(&ledMux);
  uint32_t t = esp_cpu_get_cycle_count();
  for (int i = 0; i < n; i++) {
    uint8_t v = buf[i];
    for (int bit = 7; bit >= 0; bit--) {
      bool one = (v >> bit) & 1;
      uint32_t hi = one ? c1h : c0h, per = one ? c1 : c0;
      REG_WRITE(GPIO_OUT_W1TC_REG, mask);          // ESP low = Q3 off = LED data HIGH
      while (esp_cpu_get_cycle_count() - t < hi) {}
      REG_WRITE(GPIO_OUT_W1TS_REG, mask);          // ESP high = LED data LOW
      while (esp_cpu_get_cycle_count() - t < per) {}
      t += per;
    }
  }
  REG_WRITE(GPIO_OUT_W1TS_REG, mask);              // idle: LED data low
  portEXIT_CRITICAL(&ledMux);
}
#endif

static void ledsSend(const uint8_t *t) {
#if LED_DRIVER == 1
  const uint32_t f = getCpuFrequencyMhz();         // cycles per us; times are 0.1 us ticks
  ledsBitbang(ledBytes, sizeof ledBytes, t[0] * f / 10, (t[0] + t[1]) * f / 10, t[2] * f / 10, (t[2] + t[3]) * f / 10);
#else
  int k = 0;
  for (size_t i = 0; i < sizeof ledBytes; i++)
    for (int bit = 7; bit >= 0; bit--) {
      bool one = (ledBytes[i] >> bit) & 1;         // inverted by Q3: the LED sees HIGH while the ESP pin is LOW
      ledBits[k].level0 = 0;
      ledBits[k].duration0 = one ? t[2] : t[0];
      ledBits[k].level1 = 1;
      ledBits[k].duration1 = one ? t[3] : t[1];
      k++;
    }
  rmtWrite(PIN_LED, ledBits, k, 100);              // blocks until sent
#endif
}

void ledsShow(const uint32_t *rgb) {               // rgb[i] = 0xRRGGBB, already scaled
  const uint8_t *t = LED_TIM[S.ledTiming > 3 ? DEFAULT_LED_TIMING : S.ledTiming];
  for (int i = 0; i < LED_COUNT; i++) {
    uint8_t r = rgb[i] >> 16, g = rgb[i] >> 8, b = rgb[i];
    ledBytes[3 * i] = S.ledGrb ? g : r;
    ledBytes[3 * i + 1] = S.ledGrb ? r : g;
    ledBytes[3 * i + 2] = b;
  }
  ledsSend(t);
  if (LED_SEND_TWICE) {
    delayMicroseconds(400);                        // reset / latch gap (> 280 us)
    ledsSend(t);
  }
}

static uint32_t scale(uint32_t c, uint8_t b) {
  uint32_t r = ((c >> 16) & 255) * b / 255, g = ((c >> 8) & 255) * b / 255, bl = (c & 255) * b / 255;
  return r << 16 | g << 8 | bl;
}

static uint32_t wheel(uint8_t p) {
  if (p < 85) return (uint32_t)(255 - p * 3) << 16 | (uint32_t)(p * 3) << 8;
  if (p < 170) { p -= 85; return (uint32_t)(255 - p * 3) << 8 | (p * 3); }
  p -= 170;
  return (uint32_t)(p * 3) << 16 | (255 - p * 3);
}

// breath: smooth fade in/out; (1-cos)/2 squared looks even to the eye, never fully dark
static uint8_t breathLevel(uint8_t b) {
  float k = 0.5f - 0.5f * cosf(2.0f * PI * (float)(millis() % BREATH_PERIOD_MS) / BREATH_PERIOD_MS);
  k = 0.04f + 0.96f * k * k;
  return (uint8_t)(b * k + 0.5f);
}

void ledsUpdate(bool night) {
  static uint32_t last[LED_COUNT] = {1};
  static uint32_t t0 = 0, tSent = 0;
  if (millis() - t0 < 40) return;
  t0 = millis();
  uint32_t c[LED_COUNT];
  uint8_t b = night ? 0 : min<uint8_t>(S.ledBright, LED_BRIGHT_MAX);
  for (int i = 0; i < LED_COUNT; i++) {
    if (S.ledMode == 0 || b == 0) c[i] = 0;
    else if (S.ledMode == 1) c[i] = scale(S.ledRgb, b);
    else if (S.ledMode == 3) c[i] = scale(S.breathRgb, breathLevel(b));
    else c[i] = scale(wheel((uint8_t)(millis() / 60 + i * 20)), b);
  }
  if (memcmp(c, last, sizeof c) != 0 || millis() - tSent >= LED_REFRESH_MS) {
    ledsShow(c);
    memcpy(last, c, sizeof c);
    tSent = millis();
  }
}

// ============================================================================ time helpers
static int64_t daysFromCivil(int y, unsigned m, unsigned d) {   // H. Hinnant
  y -= m <= 2;
  const int era = (y >= 0 ? y : y - 399) / 400;
  const unsigned yoe = (unsigned)(y - era * 400);
  const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
  const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  return era * 146097LL + (int64_t)doe - 719468;
}

static time_t utcEpoch(int y, int mo, int d, int h, int mi, int s) {
  return (time_t)(daysFromCivil(y, mo, d) * 86400LL + h * 3600 + mi * 60 + s);
}

enum Source { SRC_NONE, SRC_RTC, SRC_NTP, SRC_GPS, SRC_PHONE };
const char *srcName[] = {"none", "RTC", "NTP", "GPS", "phone"};
Source timeSrc = SRC_NONE;
uint32_t lastGpsSync = 0, lastNtpSync = 0, lastRtcRead = 0;
bool timeValid = false;

void setSystemUtc(time_t t, int ms = 0) {
  struct timeval tv = {t, ms * 1000};
  settimeofday(&tv, nullptr);
  timeValid = true;
}

// ============================================================================ DS3231
static const uint8_t RTC_ADDR = 0x68;
bool rtcPresent = false;

static uint8_t bcd2bin(uint8_t v) { return (v & 15) + (v >> 4) * 10; }
static uint8_t bin2bcd(uint8_t v) { return (v / 10) << 4 | (v % 10); }

bool rtcRead(time_t &t) {
  Wire.beginTransmission(RTC_ADDR);
  Wire.write(0x00);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(RTC_ADDR, (uint8_t)7) != 7) return false;
  uint8_t r[7];
  for (int i = 0; i < 7; i++) r[i] = Wire.read();
  int s = bcd2bin(r[0] & 0x7F), mi = bcd2bin(r[1] & 0x7F), h = bcd2bin(r[2] & 0x3F);
  int d = bcd2bin(r[4] & 0x3F), mo = bcd2bin(r[5] & 0x1F), y = 2000 + bcd2bin(r[6]) + ((r[5] & 0x80) ? 100 : 0);
  // oscillator-stop flag: the time is not valid after a power loss without a battery
  Wire.beginTransmission(RTC_ADDR);
  Wire.write(0x0F);
  Wire.endTransmission(false);
  Wire.requestFrom(RTC_ADDR, (uint8_t)1);
  uint8_t st = Wire.available() ? Wire.read() : 0x80;
  if ((st & 0x80) || y < 2024 || mo < 1 || mo > 12 || d < 1 || d > 31) return false;
  t = utcEpoch(y, mo, d, h, mi, s);
  return true;
}

void rtcWrite(time_t t) {
  struct tm u;
  gmtime_r(&t, &u);
  Wire.beginTransmission(RTC_ADDR);
  Wire.write(0x00);
  Wire.write(bin2bcd(u.tm_sec));
  Wire.write(bin2bcd(u.tm_min));
  Wire.write(bin2bcd(u.tm_hour));                  // 24 h mode
  Wire.write(bin2bcd(u.tm_wday + 1));
  Wire.write(bin2bcd(u.tm_mday));
  Wire.write(bin2bcd(u.tm_mon + 1));
  Wire.write(bin2bcd(u.tm_year % 100));
  Wire.endTransmission();
  Wire.beginTransmission(RTC_ADDR);                // clear the oscillator-stop flag
  Wire.write(0x0F);
  Wire.write(0x00);
  Wire.endTransmission();
}

// ============================================================================ GPS (NMEA RMC)
static char nmea[100];
static uint8_t nlen = 0;
bool gpsSeen = false, gpsFix = false;
static GpsDiag gps;                                // diagnostics for the web page (GPS tab) and the serial log

static bool nmeaChecksumOk(const char *s) {
  const char *star = strchr(s, '*');
  if (!star || s[0] != '$') return false;
  uint8_t c = 0;
  for (const char *p = s + 1; p < star; p++) c ^= (uint8_t)*p;
  return c == (uint8_t)strtol(star + 1, nullptr, 16);
}

static void handleRmc(char *s) {
  // $GxRMC,hhmmss.ss,A,lat,N,lon,E,spd,crs,ddmmyy,...
  char *f[13] = {0};
  int n = 0;
  for (char *p = s; p && n < 13; n++) {
    f[n] = p;
    p = strchr(p, ',');
    if (p) *p++ = 0;
  }
  if (n < 10 || strlen(f[1]) < 6 || strlen(f[9]) != 6) return;
  gpsFix = f[2][0] == 'A';
  if (!gpsFix) { gps.check(0, millis()); return; }
  int h = (f[1][0] - '0') * 10 + f[1][1] - '0', mi = (f[1][2] - '0') * 10 + f[1][3] - '0';
  int sec = (f[1][4] - '0') * 10 + f[1][5] - '0';
  int d = (f[9][0] - '0') * 10 + f[9][1] - '0', mo = (f[9][2] - '0') * 10 + f[9][3] - '0';
  int y = 2000 + (f[9][4] - '0') * 10 + f[9][5] - '0';
  time_t t = utcEpoch(y, mo, d, h, mi, sec);
  static GpsTrust lastTrust = GPS_NO_FIX;
  bool trusted = gps.check(t, millis());
  if (gps.trust != lastTrust) {
    lastTrust = gps.trust;
    Serial.printf("GPS: %s\n", gps.diagnosis(millis()));
  }
  if (!trusted) {
    if (timeSrc == SRC_GPS && gps.trust != GPS_WAIT) {        // was trusted before: let NTP / the RTC take over
      timeSrc = SRC_RTC;
      if (WiFi.status() == WL_CONNECTED) sntp_restart();
    }
    return;
  }
  int ms = GPS_OFFSET_MS;
  t += ms / 1000;
  ms %= 1000;
  // set when not synced recently or when the clock is off by more than 1 s
  time_t now = time(nullptr);
  if (timeSrc != SRC_GPS || millis() - lastGpsSync > 600000UL || labs((long)(now - t)) > 1) {
    setSystemUtc(t, ms);
    if (rtcPresent) rtcWrite(t);
    timeSrc = SRC_GPS;
    lastGpsSync = millis();
  }
}

void gpsPoll() {
  while (Serial1.available()) {
    char c = Serial1.read();
    gpsSeen = true;
    gps.bytes++;
    gps.lastByte = millis();
    if (c == '$') nlen = 0;
    if (c == '\r' || c == '\n') {
      if (nlen > 6) {
        nmea[nlen] = 0;
        bool ok = nmeaChecksumOk(nmea);
        gps.sentence(nmea, ok, millis());
        if (ok && strncmp(nmea + 3, "RMC", 3) == 0) {
          *strchr(nmea, '*') = 0;
          handleRmc(nmea);
        }
      }
      nlen = 0;
    } else if (nlen < sizeof(nmea) - 1) {
      nmea[nlen++] = c;
    }
  }
}

// time in the GPS data, even without a fix (UTC, 0 = none)
static time_t gpsRawUtc() {
  if (!gps.hasTime()) return 0;
  auto two = [](const char *p) { return (p[0] - '0') * 10 + p[1] - '0'; };
  return utcEpoch(2000 + two(gps.date + 4), two(gps.date + 2), two(gps.date), two(gps.time), two(gps.time + 2), two(gps.time + 4)) +
         (millis() - gps.timeAt) / 1000;
}

static String gpsTimeStr() {
  time_t t = gpsRawUtc();
  char b[32];
  if (!t) {                                        // some modules give the time before they know the date
    if (!gps.time[0]) return "";
    snprintf(b, sizeof b, "%.2s:%.2s:%.2s (no date)", gps.time, gps.time + 2, gps.time + 4);
    return b;
  }
  struct tm u;
  gmtime_r(&t, &u);
  strftime(b, sizeof b, "%Y-%m-%d %H:%M:%S", &u);
  return b;
}

void gpsSerialLog() {
  static uint32_t t0 = 0;
  if (millis() - t0 < GPS_SERIAL_LOG_S * 1000UL) return;
  t0 = millis();
  Serial.printf("GPS: %u bytes, %u ok, %u bad, status %c, UTC in data %s, satellites %d listed / %d heard / %d used, best %d dB-Hz, position %.3f %.3f. %s\n",
                (unsigned)gps.bytes, (unsigned)gps.good, (unsigned)gps.bad, gps.status ? gps.status : '-',
                gps.time[0] ? gpsTimeStr().c_str() : "none", gps.nSats, gps.heard(), gps.used, gps.best(),
                gps.hasPos ? gps.lat : 0.0f, gps.hasPos ? gps.lon : 0.0f, gps.diagnosis(millis()));
}

// ============================================================================ NTP
void onNtp(struct timeval *tv) {
  if (timeSrc == SRC_GPS && millis() - lastGpsSync < 3600000UL) return;   // GPS is better; keep it
  timeSrc = SRC_NTP;
  lastNtpSync = millis();
  timeValid = true;
  if (rtcPresent) rtcWrite(tv->tv_sec);
}

// ============================================================================ Wi-Fi + web page
WebServer web(80);
bool staUp = false;

static String jstr(const String &s) {                       // JSON string literal
  String o = "\"";
  for (char c : s) {
    if (c == '"' || c == '\\') { o += '\\'; o += c; }
    else if ((uint8_t)c < 0x20) { char u[8]; snprintf(u, sizeof u, "\\u%04x", c); o += u; }
    else o += c;
  }
  return o + "\"";
}

// ============================================================================ tube recovery
// Burns one chosen digit per tube without a break to clean a poisoned cathode; other tubes keep showing the time.
// The remaining time is saved every REC_SAVE_MIN minutes, so a power cut does not cancel the run.
static int8_t recDigit[6] = {-1, -1, -1, -1, -1, -1};         // -1 = this tube shows the time
static bool recOn = false;
static uint32_t recEnd = 0, recSaved = 0;

static uint32_t recLeftMin() {
  int32_t left = (int32_t)(recEnd - millis());
  return recOn && left > 0 ? (left + 59999) / 60000 : 0;
}

static String recString() {
  String o;
  for (int i = 0; i < 6; i++) o += recOn && recDigit[i] >= 0 ? (char)('0' + recDigit[i]) : '-';
  return o;
}

static void recSave() {
  recSaved = millis();
  prefs.begin("in18", false);
  prefs.putString("rdig", recString());
  prefs.putUInt("rleft", recLeftMin());
  prefs.end();
}

static void recStart(const String &d, uint32_t minutes, bool save) {
  recOn = false;
  for (int i = 0; i < 6; i++) {
    recDigit[i] = i < (int)d.length() && d[i] >= '0' && d[i] <= '9' ? d[i] - '0' : -1;
    if (recDigit[i] >= 0) recOn = true;
  }
  minutes = min<uint32_t>(minutes, REC_MAX_HOURS * 60UL);
  if (!minutes) recOn = false;
  recEnd = millis() + minutes * 60000UL;
  recSaved = millis();
  if (save) recSave();
}

static void recLoad() {
  prefs.begin("in18", true);
  String d = prefs.getString("rdig", "");
  uint32_t left = prefs.getUInt("rleft", 0);
  prefs.end();
  recStart(d, left, false);
  if (recOn) Serial.printf("Tube recovery continues: %s, %u min left\n", recString().c_str(), (unsigned)left);
}

static void recPoll() {
  if (!recOn) return;
  if ((int32_t)(recEnd - millis()) <= 0) {
    recOn = false;
    recSave();
    Serial.println("Tube recovery finished");
  } else if (millis() - recSaved >= REC_SAVE_MIN * 60000UL) recSave();
}

#include "ota.h"

void handleRoot() { web.send(200, "text/html", WEB_PAGE); }

void handleState() {
  char tbuf[16], dbuf[48], col[8], bcol[8];
  time_t now = time(nullptr);
  struct tm lt;
  localtime_r(&now, &lt);
  strftime(tbuf, sizeof tbuf, S.h24 ? "%H:%M:%S" : "%I:%M:%S %p", &lt);
  strftime(dbuf, sizeof dbuf, "%A, %d %B %Y", &lt);
  snprintf(col, sizeof col, "#%06x", (unsigned)S.ledRgb);
  snprintf(bcol, sizeof bcol, "#%06x", (unsigned)S.breathRgb);
  String j = "{\"valid\":" + String(timeValid ? "true" : "false") + ",\"time\":" + jstr(tbuf) + ",\"date\":" + jstr(dbuf) +
             ",\"src\":" + jstr(srcName[timeSrc]) + ",\"gps\":" + jstr(gpsSeen ? (!gpsFix ? "no fix" : gps.trust == GPS_TRUSTED ? "trusted" : gps.trust == GPS_WAIT ? "checking" : "not trusted") : "no data") +
             ",\"rtc\":" + (rtcPresent ? "true" : "false") + ",\"host\":" + jstr(HOSTNAME) + ",\"ap\":" + jstr(AP_SSID) + ",\"apDef\":" + (S.apPass == AP_PASS ? "true" : "false") +
             ",\"ledMax\":" + String(LED_BRIGHT_MAX) +
             ",\"wifi\":{\"up\":" + (staUp ? "true" : "false") + ",\"ssid\":" + jstr(WiFi.SSID()) +
             ",\"ip\":" + jstr(WiFi.localIP().toString()) + ",\"rssi\":" + String(WiFi.RSSI()) + "}" +
             ",\"s\":{\"ssid\":" + jstr(S.ssid) + ",\"tz\":" + jstr(S.tz) + ",\"h24\":" + (S.h24 ? "true" : "false") +
             ",\"date\":" + (S.showDate ? "true" : "false") + ",\"night\":" + (S.nightOn ? "true" : "false") +
             ",\"bright\":" + String(S.bright) + ",\"nfrom\":" + String(S.nightFrom) + ",\"nto\":" + String(S.nightTo) +
             ",\"nbright\":" + String(S.nightBright) + ",\"lmode\":" + String(S.ledMode) + ",\"lbright\":" + String(S.ledBright) +
             ",\"care\":" + (S.careOn ? "true" : "false") + ",\"cfrom\":" + String(S.careFrom) + ",\"cmin\":" + String(S.careMin) +
             ",\"ltim\":" + String(S.ledTiming) + ",\"lgrb\":" + String(S.ledGrb) +
             ",\"lrgb\":\"" + col + "\",\"brgb\":\"" + bcol + "\"}" +
             ",\"rec\":{\"left\":" + String(recLeftMin()) + ",\"d\":" + jstr(recString()) + "},\"fw\":" + otaState() + "}";
  web.sendHeader("Cache-Control", "no-store");
  web.send(200, "application/json", j);
}

// Wi-Fi scan for the network list: the first call starts an async scan, later calls return the result
void handleScan() {
  int n = WiFi.scanComplete();
  if (n == WIFI_SCAN_RUNNING) { web.send(200, "application/json", "{\"scanning\":true}"); return; }
  if (n < 0) {                                                   // not started yet, or failed: (re)start
    WiFi.scanNetworks(true);
    web.send(200, "application/json", "{\"scanning\":true}");
    return;
  }
  String j = "{\"nets\":[";
  int out = 0;
  for (int i = 0; i < n; i++) {
    String id = WiFi.SSID(i);
    if (!id.length()) continue;
    bool dup = false;                                            // one entry per name (strongest first)
    for (int k = 0; k < i; k++) if (WiFi.SSID(k) == id && WiFi.RSSI(k) >= WiFi.RSSI(i)) { dup = true; break; }
    if (dup) continue;
    if (out++) j += ",";
    j += "{\"ssid\":" + jstr(id) + ",\"rssi\":" + String(WiFi.RSSI(i)) +
         ",\"lock\":" + (WiFi.encryptionType(i) == WIFI_AUTH_OPEN ? "false" : "true") + "}";
  }
  j += "]}";
  WiFi.scanDelete();
  web.send(200, "application/json", j);
}

volatile uint32_t testUntil = 0;
uint32_t testStart = 0, testDigitMs = TEST_DIGIT_MS;

// tube test: all tubes show 0..9 together, digitMs each, always starting at 0
void startTest(int runs, uint32_t digitMs) {
  if (runs <= 0) return;
  testDigitMs = digitMs;
  testStart = millis();
  testUntil = testStart + runs * 10UL * digitMs;
}

void handleSave() {
  bool wifiChanged = false;
  String ap = web.arg("appass");                              // empty = keep the saved one
  if (ap.length() && !apPassOk(ap)) {
    web.send(400, "application/json", "{\"ok\":false,\"error\":\"Access point password: 8 to 63 Latin letters, digits or signs\"}");
    return;
  }
  if (ap.length() && ap != S.apPass) { S.apPass = ap; wifiChanged = true; }
  if (web.hasArg("ssid") && web.arg("ssid") != S.ssid) { S.ssid = web.arg("ssid"); wifiChanged = true; }
  if (web.hasArg("pass") && web.arg("pass").length()) { S.pass = web.arg("pass"); wifiChanged = true; }
  if (web.hasArg("tz") && web.arg("tz").length()) S.tz = web.arg("tz");
  S.h24 = web.hasArg("h24");
  if (web.hasArg("cfrom")) {                                  // absent = page of an older firmware: keep the settings
    S.careOn = web.hasArg("care");
    S.careFrom = constrain(web.arg("cfrom").toInt(), 0, 23);
    S.careMin = constrain(web.arg("cmin").toInt(), 5, 120);
  }
  S.showDate = web.hasArg("date");
  S.nightOn = web.hasArg("night");
  S.bright = constrain(web.arg("bright").toInt(), 1, 10);
  S.nightFrom = constrain(web.arg("nfrom").toInt(), 0, 23);
  S.nightTo = constrain(web.arg("nto").toInt(), 0, 23);
  S.nightBright = constrain(web.arg("nbright").toInt(), 0, 10);
  S.ledMode = constrain(web.arg("lmode").toInt(), 0, 3);
  S.ledBright = constrain(web.arg("lbright").toInt(), 0, LED_BRIGHT_MAX);
  if (web.hasArg("ltim")) S.ledTiming = constrain(web.arg("ltim").toInt(), 0, 3);
  if (web.hasArg("lgrb")) S.ledGrb = web.arg("lgrb").toInt() ? 1 : 0;
  String c = web.arg("lrgb");
  if (c.length() == 7 && c[0] == '#') S.ledRgb = strtoul(c.c_str() + 1, nullptr, 16);
  c = web.arg("brgb");
  if (c.length() == 7 && c[0] == '#') S.breathRgb = strtoul(c.c_str() + 1, nullptr, 16);
  saveSettings();
  setenv("TZ", S.tz.c_str(), 1);
  tzset();
  web.send(200, "application/json", wifiChanged ? "{\"ok\":true,\"restart\":true}" : "{\"ok\":true}");
  if (wifiChanged) {
    if (recOn) recSave();                                     // keep the recovery time that is left
    delay(300);
    ESP.restart();
  }
}

void handleTest() {
  startTest(2, TEST_DIGIT_MS);
  web.send(200, "application/json", "{\"ok\":true}");
}

// POST /recover d=<6 characters: digit or '-'> h=<hours>; h=0 stops
void handleRecover() {
  recStart(web.arg("d"), constrain(web.arg("h").toInt(), 0, REC_MAX_HOURS) * 60UL, true);
  web.send(200, "application/json", String("{\"ok\":true,\"on\":") + (recOn ? "true" : "false") + "}");
}

// POST /settime ms=<UTC milliseconds since 1970>: time of the phone / computer that shows the web page
void handleSetTime() {
  int64_t v = strtoll(web.arg("ms").c_str(), nullptr, 10);
  if (v < 1735689600000LL || v > 4102444800000LL) {           // 2025 .. 2100
    web.send(400, "application/json", "{\"ok\":false}");
    return;
  }
  setSystemUtc(v / 1000, v % 1000);
  if (rtcPresent) rtcWrite(v / 1000);
  timeSrc = SRC_PHONE;
  lastRtcRead = millis();
  Serial.println("Time set from the web page");
  web.send(200, "application/json", String("{\"ok\":true,\"rtc\":") + (rtcPresent ? "true" : "false") + "}");
}

void handleGps() {
  uint32_t ms = millis();
  time_t raw = gpsRawUtc();
  String j;
  j.reserve(6000);
  j = "{\"diag\":" + jstr(gps.diagnosis(ms)) + ",\"bytes\":" + String(gps.bytes) + ",\"good\":" + String(gps.good) +
      ",\"bad\":" + String(gps.bad) + ",\"age\":" + String(gps.bytes ? (int)((ms - gps.lastByte) / 1000) : -1) +
      ",\"status\":" + jstr(gps.status ? String(gps.status) : String("")) + ",\"utc\":" + jstr(gpsTimeStr());
  if (raw) {
    char b[32];
    struct tm lt;
    localtime_r(&raw, &lt);
    strftime(b, sizeof b, "%Y-%m-%d %H:%M:%S", &lt);
    j += ",\"local\":" + jstr(b);
    if (timeValid) j += ",\"diff\":" + String((long)(raw - time(nullptr)));
  }
  if (gps.hasPos) j += ",\"lat\":" + String(gps.lat, 5) + ",\"lon\":" + String(gps.lon, 5) + ",\"ua\":" + (inUkraine(gps.lat, gps.lon) ? "true" : "false");
  j += ",\"trusted\":" + String(gpsFix && gps.trust == GPS_TRUSTED ? "true" : "false");
  j += ",\"quality\":" + String(gps.quality) + ",\"used\":" + String(gps.used) + ",\"fix\":" + String(gps.fixType) +
       ",\"hdop\":" + String(gps.hdop, 1) + ",\"text\":" + jstr(gps.text) + ",\"sats\":[";
  for (int i = 0; i < gps.nSats; i++)
    j += String(i ? "," : "") + "[" + jstr(gps.sats[i].sys) + "," + String(gps.sats[i].prn) + "," + String(gps.sats[i].snr) + "]";
  j += "],\"log\":[";
  uint32_t first = gps.lineNo > GPS_LOG_LINES ? gps.lineNo - GPS_LOG_LINES : 0;
  for (uint32_t i = first; i < gps.lineNo; i++) j += String(i > first ? "," : "") + jstr(gps.line[i % GPS_LOG_LINES]);
  j += "]}";
  web.sendHeader("Cache-Control", "no-store");
  web.send(200, "application/json", j);
}

void wifiStart() {
  WiFi.persistent(false);
  // log why the station link drops / fails (reason codes: 2 auth expire, 15 4-way handshake = wrong password,
  // 201 no AP found = wrong name or 5 GHz only, 202 auth fail)
  WiFi.onEvent([](WiFiEvent_t, WiFiEventInfo_t info) {
    Serial.printf("Wi-Fi \"%s\": disconnected, reason %d\n", S.ssid.c_str(), info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.setHostname(HOSTNAME);
  WiFi.mode(WIFI_AP_STA);
  WiFi.softAP(AP_SSID, S.apPass.c_str());
  Serial.printf("Access point \"%s\", password: %s\n", AP_SSID, S.apPass.c_str());
  WiFi.setTxPower(WIFI_TX_POWER);
  // no automatic reconnect: the core retries at once after every failure (dozens of tries per second with a wrong
  // password); wifiPoll() retries every WIFI_RETRY_MS instead
  WiFi.setAutoReconnect(false);
  if (S.ssid.length()) WiFi.begin(S.ssid.c_str(), S.pass.c_str());
  web.on("/", handleRoot);
  web.on("/save", HTTP_POST, handleSave);
  web.on("/test", handleTest);
  web.on("/recover", HTTP_POST, handleRecover);
  web.on("/api/state", handleState);
  web.on("/api/gps", handleGps);
  web.on("/settime", HTTP_POST, handleSetTime);
  web.on("/api/scan", handleScan);
  otaRoutes();
  web.begin();
  MDNS.begin(HOSTNAME);
  sntp_set_time_sync_notification_cb(onNtp);
}

void wifiPoll() {
  static uint32_t upSince = 0, lastTry = 0, tries = 0;
  bool up = WiFi.status() == WL_CONNECTED;
  if (up) tries = 0;
  else if (S.ssid.length() && WiFi.scanComplete() != WIFI_SCAN_RUNNING) {
    // first retries after WIFI_RETRY_MS, after 5 failed tries only every WIFI_RETRY_SLOW_MS
    uint32_t wait = tries < 5 ? WIFI_RETRY_MS : WIFI_RETRY_SLOW_MS;
    if (millis() - lastTry >= wait) {
      lastTry = millis();
      tries++;
      Serial.printf("Wi-Fi \"%s\": connect try %u\n", S.ssid.c_str(), (unsigned)tries);
      WiFi.disconnect(false, false);
      WiFi.begin(S.ssid.c_str(), S.pass.c_str());
    }
  }
  if (up && !staUp) {
    configTzTime(S.tz.c_str(), NTP_SERVER);
    upSince = millis();
    Serial.printf("Wi-Fi up: %s (http://%s.local)\n", WiFi.localIP().toString().c_str(), HOSTNAME);
  }
  staUp = up;
  // keep the access point for 5 minutes after the station link is up, then switch it off
  if (staUp && upSince && millis() - upSince > 300000UL && (WiFi.getMode() & WIFI_AP)) {
    WiFi.softAPdisconnect(true);
    WiFi.mode(WIFI_STA);
  }
  web.handleClient();
}

// ============================================================================ clock logic
bool isNight(int hour) {
  if (!S.nightOn || S.nightFrom == S.nightTo) return false;
  return S.nightFrom < S.nightTo ? (hour >= S.nightFrom && hour < S.nightTo) : (hour >= S.nightFrom || hour < S.nightTo);
}

// nightly care: digits the clock shows rarely or never at each position, one after the other
static const char *const CARE_DIGITS[6] = {"3456789", "0123456789", "6789", "0123456789", "6789", "0123456789"};

static bool careNow(const struct tm &lt) {
  if (!S.careOn) return false;
  int m = (lt.tm_hour * 60 + lt.tm_min - S.careFrom * 60 + 1440) % 1440;
  return m < S.careMin;
}

// puts the recovery digits over d[]; the tubes run at full brightness, so at night the others are blanked
static void recApply(uint8_t d[6], bool night) {
  if (!recOn) return;
  for (int i = 0; i < 6; i++) {
    if (recDigit[i] >= 0) d[i] = recDigit[i];
    else if (night) d[i] = 10;
  }
  gBright = 10;
}

void displayTask() {
  static int lastMin = -1, lastHour = -1;
  static uint32_t slotUntil = 0, cleanUntil = 0;
  uint8_t d[6];
  time_t now = time(nullptr);
  struct tm lt;
  localtime_r(&now, &lt);
  bool night = timeValid && isNight(lt.tm_hour);
  uint32_t ms = millis();

  if (testUntil && (int32_t)(testUntil - ms) > 0) {           // tube test: all tubes 0..9
    uint8_t v = ((ms - testStart) / testDigitMs) % 10;
    for (int i = 0; i < 6; i++) d[i] = v;
    gBright = 10;
    showDigits(d);
    ledsUpdate(false);
    return;
  }
  testUntil = 0;

  if (!timeValid) {                                           // no time yet: dashes are impossible - blink 0s
    for (int i = 0; i < 6; i++) d[i] = ((ms / 500) & 1) ? 0 : 10;
    gBright = S.bright;
    recApply(d, false);
    showDigits(d);
    ledsUpdate(false);
    return;
  }

  if (lt.tm_min != lastMin) {
    if (lastMin >= 0 && SLOT_ON_MINUTE) slotUntil = ms + 600;
    lastMin = lt.tm_min;
  }
  if (lt.tm_hour != lastHour) {
    if (lastHour >= 0 && CLEAN_EVERY_HOUR_S > 0) cleanUntil = ms + CLEAN_EVERY_HOUR_S * 1000UL;
    lastHour = lt.tm_hour;
  }

  int hh = lt.tm_hour;
  if (!S.h24) hh = hh % 12 == 0 ? 12 : hh % 12;
  if (S.showDate && lt.tm_sec >= 30 && lt.tm_sec < 33) {
    int yy = (lt.tm_year + 1900) % 100;
    uint8_t t[6] = {(uint8_t)(lt.tm_mday / 10), (uint8_t)(lt.tm_mday % 10), (uint8_t)((lt.tm_mon + 1) / 10),
                    (uint8_t)((lt.tm_mon + 1) % 10), (uint8_t)(yy / 10), (uint8_t)(yy % 10)};
    memcpy(d, t, 6);
  } else {
    uint8_t t[6] = {(uint8_t)(hh / 10), (uint8_t)(hh % 10), (uint8_t)(lt.tm_min / 10), (uint8_t)(lt.tm_min % 10),
                    (uint8_t)(lt.tm_sec / 10), (uint8_t)(lt.tm_sec % 10)};
    memcpy(d, t, 6);
    if (!S.h24 && d[0] == 0) d[0] = 10;                       // 12 h: no leading zero
  }
  if ((int32_t)(cleanUntil - ms) > 0) {                       // cathode cleaning: every cathode, fast
    for (int i = 0; i < 6; i++) d[i] = (ms / 100 + i) % 10;
  } else if ((int32_t)(slotUntil - ms) > 0) {                 // minute change: short run over all digits
    for (int i = 0; i < 6; i++) d[i] = (ms / 50 + i * 3) % 10;
  }
  gBright = night ? S.nightBright : S.bright;
  bool care = careNow(lt);
  if (care) {
    for (int i = 0; i < 6; i++) d[i] = CARE_DIGITS[i][(ms / (CARE_DIGIT_S * 1000UL)) % strlen(CARE_DIGITS[i])] - '0';
    gBright = 10;
  }
  recApply(d, night && !care);
  showDigits(d);
  ledsUpdate(night);
}

void timeTask() {
  // without GPS and NTP, follow the DS3231 (better than the ESP clock)
  bool gpsFresh = timeSrc == SRC_GPS && millis() - lastGpsSync < 3600000UL;
  bool ntpFresh = timeSrc == SRC_NTP && millis() - lastNtpSync < 6UL * 3600000UL;
  if (rtcPresent && !gpsFresh && !ntpFresh && millis() - lastRtcRead > RTC_RESYNC_MIN * 60000UL) {
    lastRtcRead = millis();
    time_t t;
    if (rtcRead(t)) {
      setSystemUtc(t);
      timeSrc = SRC_RTC;
    }
  }
}

// ============================================================================ setup / loop
void setup() {
  otaBoot();
  pinMode(PIN_CLK, OUTPUT);
  pinMode(PIN_SER, OUTPUT);
  gpio_set_drive_capability((gpio_num_t)PIN_CLK, HC_DRIVE);   // softer edges: less ringing on the long CLK line
  gpio_set_drive_capability((gpio_num_t)PIN_SER, HC_DRIVE);
  digitalWrite(PIN_CLK, LOW);
  hcWrite(BLANK_FRAME);                                       // tubes dark until the first frame
  ledsInit();
  uint32_t off[LED_COUNT] = {0};
  ledsShow(off);

  Serial.begin(115200);
  loadSettings();
  recLoad();
  setenv("TZ", S.tz.c_str(), 1);
  tzset();

  Wire.begin(PIN_SDA, PIN_SCL, 100000);
  Wire.beginTransmission(RTC_ADDR);
  rtcPresent = Wire.endTransmission() == 0;
  time_t t;
  if (rtcPresent && rtcRead(t)) {
    setSystemUtc(t);
    timeSrc = SRC_RTC;
    lastRtcRead = millis();
  }
  Serial.printf("IN-18 clock: RTC %s, time %s\n", rtcPresent ? "found" : "NOT found", timeValid ? "set" : "not set");

  Serial1.begin(GPS_BAUD, SERIAL_8N1, PIN_GPS_RX, -1);

  const esp_timer_create_args_t a = {.callback = pwmTick, .arg = nullptr, .dispatch_method = ESP_TIMER_TASK,
                                     .name = "tubes", .skip_unhandled_events = true};
  esp_timer_handle_t h;
  esp_timer_create(&a, &h);
  esp_timer_start_periodic(h, 1000);

  wifiStart();
  otaSetup();
  startTest(STARTUP_TEST_RUNS, STARTUP_TEST_DIGIT_MS);        // power-up: digits 0..9 on all tubes
}

void loop() {
  gpsPoll();
  gpsSerialLog();
  recPoll();
  otaPoll();
  timeTask();
  displayTask();
  wifiPoll();
  delay(2);
}
