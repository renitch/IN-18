// GPS diagnostics: parses every NMEA sentence, keeps the last raw lines and says in words what is wrong.
// No Arduino calls, so it can also be compiled and tested on a PC.
#pragma once
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define GPS_LOG_LINES 40
#define GPS_LOG_LEN   100
#define GPS_MAX_SATS  32

// Simplified outline of Ukraine with Crimea and the coastal waters {lon, lat}; good to about 20 km at the border.
static const float UA_OUTLINE[][2] = {
  {22.13,48.40},{22.35,48.75},{22.55,49.08},{22.65,49.53},{23.10,49.97},{23.50,50.30},{24.05,50.55},{23.97,50.83},{23.60,51.50},
  {24.40,51.90},{25.20,51.95},{26.40,51.85},{27.25,51.62},{28.30,51.62},{29.30,51.40},{30.00,51.50},{30.52,51.28},{30.60,51.75},
  {30.95,52.08},{31.78,52.12},{32.35,52.33},{33.80,52.37},{34.40,51.75},{34.25,51.26},{35.10,51.22},{35.60,50.38},{36.30,50.30},
  {37.45,50.44},{38.00,49.93},{38.95,49.82},{40.10,49.60},{40.18,49.25},{39.70,48.65},{39.97,48.28},{39.78,47.85},{38.85,47.85},
  {38.30,47.55},{38.22,47.08},{36.65,45.40},{36.55,45.00},{35.40,44.85},{34.10,44.30},{33.30,44.45},{32.40,45.30},{30.25,45.10},
  {29.70,45.18},{28.75,45.20},{28.20,45.45},{28.48,45.52},{28.50,45.72},{28.75,45.95},{28.95,46.05},{28.95,46.48},{29.95,46.38},{29.98,46.82},{29.55,47.30},
  {29.15,47.50},{29.20,47.92},{28.60,48.13},{27.75,48.43},{26.65,48.24},{26.15,47.98},{25.30,47.90},{24.90,47.72},{24.20,47.90},
  {23.20,48.08},{22.90,47.95}};

static bool inUkraine(float lat, float lon) {
  const int n = sizeof UA_OUTLINE / sizeof UA_OUTLINE[0];
  bool in = false;
  for (int i = 0, j = n - 1; i < n; j = i++) {
    const float *a = UA_OUTLINE[i], *b = UA_OUTLINE[j];
    if ((a[1] > lat) != (b[1] > lat) && lon < (b[0] - a[0]) * (lat - a[1]) / (b[1] - a[1]) + a[0]) in = !in;
  }
  return in;
}

#define GPS_STABLE_S 60                                       // fix + position must hold this long before GPS is trusted

enum GpsTrust { GPS_NO_FIX, GPS_NO_POS, GPS_OUTSIDE, GPS_JUMP, GPS_WAIT, GPS_TRUSTED };

struct GpsSat { char sys[3]; uint8_t prn, snr; };             // snr in dB-Hz, 0 = in the almanac, not received

struct GpsDiag {
  uint32_t bytes = 0, good = 0, bad = 0;                      // sentences with a right / wrong checksum
  uint32_t lastByte = 0, lastGood = 0;                        // ms
  char status = 0;                                            // RMC: A = valid, V = warning (no fix)
  char time[7] = "", date[7] = "";                            // RMC hhmmss / ddmmyy, also without a fix
  uint32_t timeAt = 0;                                        // ms when the time field arrived
  int quality = -1, used = 0, fixType = 0;                    // GGA quality, satellites used, GSA 1/2/3 (no/2D/3D)
  float hdop = 0;
  bool hasPos = false;                                        // position of the last RMC sentence with a fix
  float lat = 0, lon = 0;
  GpsTrust trust = GPS_NO_FIX;
  uint32_t stableSince = 0;                                   // ms, start of the current run without a problem
  uint32_t jumpAt = 0;                                        // ms of the last jump of the GPS time, 0 = none
  int64_t lastUtc = 0;
  uint32_t lastUtcMs = 0;
  char text[64] = "";                                         // last TXT message (antenna state on some modules)
  GpsSat sats[GPS_MAX_SATS];
  int nSats = 0;
  char line[GPS_LOG_LINES][GPS_LOG_LEN];                      // ring of raw lines, '!' in front = bad checksum
  uint32_t lineNo = 0;

  static float nmeaDeg(const char *v, const char *hemi) {     // ddmm.mm / dddmm.mm
    double x = atof(v);
    int d = (int)(x / 100);
    float r = d + (x - d * 100) / 60;
    return hemi[0] == 'S' || hemi[0] == 'W' ? -r : r;
  }

  // Called for every RMC sentence. GPS is trusted after GPS_STABLE_S with a fix, a position in Ukraine and a GPS time
  // that runs evenly (checked only against its own earlier values, not against the RTC).
  bool check(int64_t utc, uint32_t ms) {
    GpsTrust bad = GPS_TRUSTED;                               // = no problem found
    if (status != 'A') bad = GPS_NO_FIX;
    else if (!hasPos) bad = GPS_NO_POS;
    else if (!inUkraine(lat, lon)) bad = GPS_OUTSIDE;
    if (status == 'A') {
      if (lastUtc) {
        int64_t err = (utc - lastUtc) - (int64_t)((ms - lastUtcMs + 500) / 1000);
        if (err > 2 || err < -2) jumpAt = ms ? ms : 1;
      }
      lastUtc = utc;
      lastUtcMs = ms;
    }
    if (jumpAt && ms - jumpAt >= GPS_STABLE_S * 1000UL) jumpAt = 0;
    if (bad == GPS_TRUSTED && jumpAt) bad = GPS_JUMP;
    if (bad != GPS_TRUSTED) { trust = bad; stableSince = 0; return false; }
    if (!stableSince) stableSince = ms ? ms : 1;
    trust = ms - stableSince >= GPS_STABLE_S * 1000UL ? GPS_TRUSTED : GPS_WAIT;
    return trust == GPS_TRUSTED;
  }

  static int split(char *s, char **f, int max) {
    int n = 0;
    while (s && n < max) {
      f[n++] = s;
      s = strchr(s, ',');
      if (s) *s++ = 0;
    }
    return n;
  }

  void addLine(const char *s, bool ok) {
    char *d = line[lineNo++ % GPS_LOG_LINES];
    int k = 0;
    if (!ok) d[k++] = '!';
    for (; *s && k < GPS_LOG_LEN - 1; s++) d[k++] = (*s >= 32 && *s < 127) ? *s : '.';
    d[k] = 0;
  }

  void sentence(const char *s, bool ok, uint32_t ms) {
    addLine(s, ok);
    if (!ok) { bad++; return; }
    good++;
    lastGood = ms;
    char b[GPS_LOG_LEN];
    snprintf(b, sizeof b, "%s", s);
    char *star = strchr(b, '*');
    if (star) *star = 0;
    char *f[24];
    int n = split(b, f, 24);
    if (strlen(f[0]) < 6) return;
    const char *type = f[0] + 3;
    if (!strcmp(type, "RMC") && n >= 10) {
      status = f[2][0];
      if (strlen(f[1]) >= 6) { snprintf(time, sizeof time, "%.6s", f[1]); timeAt = ms; } else time[0] = 0;
      hasPos = status == 'A' && f[3][0] && f[4][0] && f[5][0] && f[6][0];
      if (hasPos) { lat = nmeaDeg(f[3], f[4]); lon = nmeaDeg(f[5], f[6]); }
      if (strlen(f[9]) == 6) snprintf(date, sizeof date, "%.6s", f[9]); else date[0] = 0;
    } else if (!strcmp(type, "GGA") && n >= 9) {
      quality = atoi(f[6]);
      used = atoi(f[7]);
      hdop = atof(f[8]);
    } else if (!strcmp(type, "GSA") && n >= 3) {
      fixType = atoi(f[2]);
    } else if (!strcmp(type, "TXT") && n >= 5) {
      snprintf(text, sizeof text, "%.63s", f[4]);
    } else if (!strcmp(type, "GSV") && n >= 4) {
      char sys[3] = {f[0][1], f[0][2], 0};
      if (atoi(f[2]) == 1) {                                  // first message of this system: drop its old list
        int k = 0;
        for (int i = 0; i < nSats; i++) if (strcmp(sats[i].sys, sys)) sats[k++] = sats[i];
        nSats = k;
      }
      for (int i = 4; i + 3 < n && nSats < GPS_MAX_SATS; i += 4) {
        if (!f[i][0]) continue;
        GpsSat &q = sats[nSats++];
        memcpy(q.sys, sys, 3);
        q.prn = atoi(f[i]);
        q.snr = atoi(f[i + 3]);
      }
    }
  }

  int heard() const { int c = 0; for (int i = 0; i < nSats; i++) c += sats[i].snr > 0; return c; }
  int strong() const { int c = 0; for (int i = 0; i < nSats; i++) c += sats[i].snr >= 30; return c; }
  int best() const { int m = 0; for (int i = 0; i < nSats; i++) if (sats[i].snr > m) m = sats[i].snr; return m; }

  bool hasTime() const { return time[0] && date[0]; }

  const char *diagnosis(uint32_t ms) const {
    if (!bytes) return "No data from the module. Check its power, GND and the wire from its TXD to G8.";
    if (ms - lastByte > 5000) return "The module stopped sending. Check its power and the TXD wire.";
    if (!good) return bytes < 300 ? "Receiving the first data..." : "Data arrives but no sentence is valid: wrong baud rate or noise on the TXD line.";
    if (ms - lastGood > 5000) return "Only damaged sentences now: noise or a bad contact on the TXD line.";
    if (status == 'A') switch (trust) {
      case GPS_TRUSTED: return "Trusted: fix, position in Ukraine, stable. GPS sets the clock.";
      case GPS_OUTSIDE: return "Not trusted: the coordinates are outside Ukraine, the signal is probably spoofed. GPS is ignored.";
      case GPS_JUMP: return "Not trusted: the GPS time jumped, the signal is probably spoofed. GPS is ignored.";
      case GPS_NO_POS: return "Not trusted: there is a fix but no coordinates. GPS is ignored.";
      default: return "Checking: fix and position are good, waiting until they are stable for 60 seconds.";
    }
    if (strstr(text, "OPEN")) return "No fix: the module reports that the antenna is not connected.";
    if (strstr(text, "SHORT")) return "No fix: the module reports a short circuit in the antenna.";
    if (!nSats) return "No fix: no satellites in view. Check the antenna and move it to a window or outdoors.";
    if (!heard()) return "No fix: satellites are listed but none is heard. Antenna fault, or no view of the sky.";
    if (best() < 25) return "No fix: the signal is very weak (below 25 dB-Hz). Move the antenna to a window or outdoors, away from the HV module.";
    if (strong() < 4) return "No fix: fewer than 4 satellites are strong enough (30 dB-Hz). The antenna needs a wider view of the sky.";
    return "No fix yet, but the signal is good. A cold start can take up to 15 minutes; leave the antenna still.";
  }
};
