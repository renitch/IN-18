// Firmware update over Wi-Fi (web page, tab Update). Included by IN18Clock.ino after the web server and recovery code.
//   POST /update   raw .bin as the body, password in the header X-Pass (a custom header also stops other web sites)
//                  releases from GitHub also carry X-Ver, X-Sha and X-Sig: then the signature is checked first and the
//                  received bytes must match the signed SHA-256
//   POST /fw/auth  pass=            check the password before a long upload
//   POST /fw/pass  pass=, new=      change the update password
//   POST /fw/back  pass=            start the previous firmware again
// Safety: the image goes to the unused app slot; it must be an ESP32-C3 image of this clock (FW_MARK) with a valid
// SHA-256 (checked by the ESP-IDF before the slot is activated). After the restart the new firmware is on probation:
// it is confirmed after OTA_CONFIRM_S of normal running; a crash, hang or power cut before that brings the old one back.
#pragma once
#include <Update.h>
#include <esp_ota_ops.h>
#include <mbedtls/base64.h>
#include <mbedtls/pk.h>
#include <mbedtls/sha256.h>

static const char FW_MARK[] = "IN18CLOCK-FW:" FW_VERSION "|";   // searched in uploaded files, also by the web page
static const char FW_BUILD[] = __DATE__ " " __TIME__;
static const int FW_MARK_PREFIX = 13;                            // length of "IN18CLOCK-FW:"
static const uint16_t FW_CHIP_ID = 5;                            // ESP32-C3 in the image header

static String otaPass, otaError;
static bool otaOk = false, otaWriting = false, otaCanBack = false, otaPending = false;
static int otaMarkPos = 0;
static String otaSha;                                            // signed SHA-256 (hex) of a GitHub release, "" = own file
static mbedtls_sha256_context otaHash;
static uint8_t otaFails = 0;
static uint32_t otaLockAt = 0;
static esp_timer_handle_t otaGuard = nullptr;

extern "C" bool verifyRollbackLater() { return true; }          // the core must not confirm a new image at once: otaPoll() does

// first call in setup(): a new image that does not get confirmed in time is restarted, and the bootloader then goes back
static void otaBoot() {
  esp_ota_img_states_t st;
  otaPending = esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) == ESP_OK && st == ESP_OTA_IMG_PENDING_VERIFY;
  if (!otaPending) return;
  const esp_timer_create_args_t a = {.callback = [](void *) { esp_restart(); }, .arg = nullptr,
                                     .dispatch_method = ESP_TIMER_TASK, .name = "otaguard", .skip_unhandled_events = true};
  if (esp_timer_create(&a, &otaGuard) == ESP_OK) esp_timer_start_once(otaGuard, (OTA_CONFIRM_S + 30) * 1000000ULL);
}

static void otaSetup() {                                        // after wifiStart(): the radio feeds the random generator
  prefs.begin("in18", false);
  otaPass = prefs.getString("otap", "");
  if (otaPass.length() < 8) {
    static const char abc[] = "abcdefghjkmnpqrstuvwxyz23456789";
    otaPass = "";
    for (int i = 0; i < 10; i++) otaPass += abc[esp_random() % (sizeof abc - 1)];
    prefs.putString("otap", otaPass);
  }
  prefs.end();
  otaCanBack = Update.canRollBack();
  Serial.printf("Firmware %s (%s), slot %s%s. %s Update password: %s\n", FW_VERSION, FW_BUILD,
                esp_ota_get_running_partition()->label, otaPending ? ", NEW: on probation" : "", FW_MARK, otaPass.c_str());
}

static void otaPoll() {
  if (!otaPending || millis() < OTA_CONFIRM_S * 1000UL || WiFi.getMode() == WIFI_OFF) return;
  otaPending = false;
  esp_ota_mark_app_valid_cancel_rollback();
  if (otaGuard) esp_timer_stop(otaGuard);
  Serial.println("New firmware confirmed");
}

static String otaState() {
  return String("{\"v\":\"") + FW_VERSION + "\",\"b\":\"" + FW_BUILD + "\",\"url\":\"" + FW_URL + "\",\"back\":" + (otaCanBack ? "true" : "false") +
         ",\"wait\":" + String(otaPending ? max<int>(1, OTA_CONFIRM_S - (int)(millis() / 1000)) : 0) + "}";
}

// 0 = right, 403 = wrong, 429 = locked for a minute after 5 wrong passwords
static int otaAuth(const String &p) {
  if (otaFails >= 5) {
    if (millis() - otaLockAt < 60000UL) return 429;
    otaFails = 0;
  }
  if (p == otaPass) { otaFails = 0; return 0; }
  otaFails++;
  otaLockAt = millis();
  return 403;
}

static void otaReply(int code, const String &err) {
  web.sendHeader("Connection", "close");
  web.send(code, "application/json", err.length() ? "{\"ok\":false,\"error\":" + jstr(err) + "}" : String("{\"ok\":true}"));
}

static bool otaAllowed() {
  int c = otaAuth(web.arg("pass"));
  if (c) otaReply(c, c == 429 ? "Too many wrong passwords, wait a minute" : "Wrong password");
  return !c;
}

static void otaRestart() {
  if (recOn) recSave();                                         // keep the recovery time that is left
  gHold = true;
  delay(500);
  ESP.restart();
}

static void otaFail(const String &why) {
  if (otaWriting) Update.abort();
  otaWriting = false;
  gHold = false;
  otaError = why;
  Serial.printf("Update refused: %s\n", why.c_str());
}

// signature (base64, ECDSA P-256) over "IN18CLOCK-FW:<version>|<size>|<sha256 hex>"
static bool otaSigOk(const String &ver, int size, const String &sha, const String &sig) {
  uint8_t key[128], der[80], h[32];
  size_t kn = 0, dn = 0;
  if (sha.length() != 64 || mbedtls_base64_decode(key, sizeof key, &kn, (const uint8_t *)OTA_PUBKEY, strlen(OTA_PUBKEY)) ||
      mbedtls_base64_decode(der, sizeof der, &dn, (const uint8_t *)sig.c_str(), sig.length())) return false;
  String m = String("IN18CLOCK-FW:") + ver + "|" + size + "|" + sha;
  mbedtls_sha256((const uint8_t *)m.c_str(), m.length(), h, 0);
  mbedtls_pk_context pk;
  mbedtls_pk_init(&pk);
  bool ok = !mbedtls_pk_parse_public_key(&pk, key, kn) && !mbedtls_pk_verify(&pk, MBEDTLS_MD_SHA256, h, sizeof h, der, dn);
  mbedtls_pk_free(&pk);
  return ok;
}

static bool otaHashOk() {                                       // the received bytes are the signed ones
  if (!otaSha.length()) return true;
  uint8_t h[32];
  char hex[65];
  mbedtls_sha256_finish(&otaHash, h);
  for (int i = 0; i < 32; i++) snprintf(hex + 2 * i, 3, "%02x", h[i]);
  return otaSha == hex;
}

static void otaUpload() {                                       // body parts of POST /update
  HTTPRaw &r = web.raw();
  if (r.status == RAW_START) {
    otaOk = false;
    otaWriting = false;
    otaError = "";
    otaMarkPos = 0;
    int c = otaAuth(WebServer::urlDecode(web.header("X-Pass")));
    int size = web.clientContentLength();
    otaSha = web.header("X-Sha");
    mbedtls_sha256_init(&otaHash);
    mbedtls_sha256_starts(&otaHash, 0);
    if (c) otaFail(c == 429 ? "Too many wrong passwords, wait a minute" : "Wrong password");
    else if (size < 100000) otaFail("The file is too small");
    else if ((otaSha.length() || web.header("X-Sig").length()) && !otaSigOk(web.header("X-Ver"), size, otaSha, web.header("X-Sig")))
      otaFail("The signature is wrong");
    else {
      gHold = true;                                             // tubes dark: flash writes would break the frames
      delay(5);
      if (Update.begin(size)) otaWriting = true;
      else otaFail(String("Cannot start: ") + Update.errorString());
    }
    if (otaWriting) Serial.printf("Update: receiving %d bytes\n", size);
  } else if (r.status == RAW_WRITE && otaWriting) {
    if (r.totalSize == r.currentSize && (r.currentSize < 14 || r.buf[0] != 0xE9 || (r.buf[12] | r.buf[13] << 8) != FW_CHIP_ID)) {
      otaFail("This is not an ESP32-C3 firmware file");
      return;
    }
    for (size_t i = 0; i < r.currentSize && otaMarkPos < FW_MARK_PREFIX; i++)
      otaMarkPos = r.buf[i] == FW_MARK[otaMarkPos] ? otaMarkPos + 1 : r.buf[i] == FW_MARK[0];
    if (otaSha.length()) mbedtls_sha256_update(&otaHash, r.buf, r.currentSize);
    if (Update.write(r.buf, r.currentSize) != r.currentSize) otaFail(String("Write failed: ") + Update.errorString());
  } else if (r.status == RAW_END && otaWriting) {
    if (otaMarkPos < FW_MARK_PREFIX) otaFail("This is not the IN-18 clock firmware");
    else if (!otaHashOk()) otaFail("The file does not match its signature");
    else if (!Update.end()) otaFail(String("The file is damaged: ") + Update.errorString());
    else { otaWriting = false; otaOk = true; }
  } else if (r.status == RAW_ABORTED) {
    otaFail("The connection broke");
  }
}

static void otaDone() {                                         // answer after the whole body
  if (!otaOk) { otaReply(400, otaError.length() ? otaError : String("No file received")); return; }
  otaOk = false;
  otaReply(200, "");
  Serial.println("Update written, restarting");
  otaRestart();
}

static void otaRoutes() {
  static const char *h[] = {"X-Pass", "X-Ver", "X-Sha", "X-Sig"};
  web.collectHeaders(h, 4);
  web.on("/update", HTTP_POST, otaDone, otaUpload);
  web.on("/fw/auth", HTTP_POST, []() { if (otaAllowed()) otaReply(200, ""); });
  web.on("/fw/pass", HTTP_POST, []() {
    if (!otaAllowed()) return;
    String n = web.arg("new");
    if (n.length() < 8 || n.length() > 40) { otaReply(400, "The new password needs 8 to 40 characters"); return; }
    otaPass = n;
    prefs.begin("in18", false);
    prefs.putString("otap", n);
    prefs.end();
    otaReply(200, "");
  });
  web.on("/fw/back", HTTP_POST, []() {
    if (!otaAllowed()) return;
    if (!Update.rollBack()) { otaReply(400, "There is no working previous firmware"); return; }
    otaReply(200, "");
    Serial.println("Going back to the previous firmware");
    otaRestart();
  });
}
