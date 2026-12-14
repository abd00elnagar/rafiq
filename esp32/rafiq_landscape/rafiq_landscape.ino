// ESP32 voice assistant (Rafiq). Hold the screen (or BOOT) to talk, release to hear the answer.
//   mic -> /transcribe (STT) -> /chat (LLM) -> /tts -> speaker. Serial (115200) prints everything sent and received.
// Serial commands: "host" shows the server address, "host xyz.trycloudflare.com" sets it, "beep" test tone,
//                  "wifi" shows signal strength, "mic" re-runs the microphone scan (talk while it runs),
//                  or type a sentence to skip STT.
// Libraries: TFT_eSPI, ArduinoJson 7. Board package: esp32 2.0.17
#include <WiFi.h>
#include <WiFiMulti.h>
#include <WiFiClientSecure.h>
#include <Preferences.h>
#include <ArduinoJson.h>
#include <TFT_eSPI.h>
#include <driver/i2s.h>
#include <driver/gpio.h>
#include <algorithm>
#include "mbedtls/md.h"

// ====== EDIT THESE ======
#define WIFI2_SSID ""  // paste from .env
#define WIFI2_PASS ""  // paste from .env
#define WIFI1_SSID ""  // paste from .env
#define WIFI1_PASS ""  // paste from .env
#define WIFI3_SSID ""  // paste from .env
#define WIFI3_PASS ""  // paste from .env
#define BRIDGE_KEY ""  // paste from .env
#define DISCOVERY_TOPIC ""  // paste from .env
#define BRIDGE_HOST_DEFAULT ""  // paste from .env (used until discovery finds a newer one)
#define BRIDGE_LANG "en"                 // "ar" or "en": STT language, replies and TTS voice
#define VOLUME     0.6f
// ========================

#define AMP_BCLK 26
#define AMP_LRC  25
#define AMP_DIN  27
#define MIC_SCK  32
#define MIC_WS   33
#define MIC_SD   14
#define BTN       0
#define RATE  16000
#define MIC_CHANNEL I2S_CHANNEL_FMT_ONLY_RIGHT   // autoMic() picks the real one at boot
#define CYAN  0x06FF

TFT_eSPI tft;
enum State { IDLE, LISTENING, THINKING, SPEAKING, ERR };
State state = IDLE;
int level = 0;

// ---------- animated face ----------
#define FW 240
#define FH 200
#define FX 40   // landscape 320x240: face centred, status text below it
#define FY 0
TFT_eSprite face(&tft);
float eyeH = 8, eyeW = 46, eyeDX = 0, eyeDY = 0, mouth = 0;

void ease(float &v, float target, float k = 0.4f) { v += (target - v) * k; }

void curve(int cx, int cy, int half, int depth) {
  for (int x = -half; x <= half; x += 2) {
    float t = (float)x / half;
    face.fillCircle(cx + x, cy + (int)(depth * (1 - t * t)), 4, 1);
  }
}
void crossEye(int cx, int cy) {
  for (int o = -4; o <= 4; o++) {
    face.drawLine(cx - 20 + o, cy - 22, cx + 20 + o, cy + 22, 1);
    face.drawLine(cx + 20 + o, cy - 22, cx - 20 + o, cy + 22, 1);
  }
}

void drawFace(int step) {
  float h = 62, w = 46, dx = 0, dy = 0;
  if (state == IDLE) {
    h = 62 + 3 * sin(step * 0.12f);
    int p = step % 160;
    if (p > 70 && p < 95) dx = -14;
    if (p > 100 && p < 125) dx = 14;
  } else if (state == LISTENING) {
    h = 74; w = 50;
  } else if (state == THINKING) {
    h = 42; dy = -14; dx = 16 * sin(step * 0.12f);
  } else if (state == SPEAKING) {
    h = 54 - level * 0.12f;
  }
  if (state != ERR && step % 70 < 3) h = 6;
  ease(eyeH, h, 0.6f); ease(eyeW, w); ease(eyeDX, dx, 0.25f); ease(eyeDY, dy, 0.25f);

  face.fillSprite(0);
  for (int cx : {68, 172}) {
    if (state == ERR) { crossEye(cx, 62); continue; }
    int ew = eyeW, eh = max(6, (int)eyeH);
    face.fillRoundRect(cx - ew / 2 + (int)eyeDX, 62 + (int)eyeDY - eh / 2, ew, eh, min(eh / 2, 16), 1);
  }

  if (state == IDLE) {
    curve(120, 140, 36, 18);
  } else if (state == ERR) {
    curve(120, 165, 36, -18);
  } else if (state == LISTENING) {
    ease(mouth, level, 0.5f);
    for (int i = 0; i < 11; i++) {
      float shape = 1.0f - abs(i - 5) * 0.14f;
      int bh = 8 + (int)((mouth * 0.7f + 8) * shape * (0.6f + 0.4f * sin(step * 0.8f + i * 1.7f)));
      bh = constrain(bh, 8, 76);
      face.fillRoundRect(39 + i * 15, 150 - bh / 2, 10, bh, 4, 1);
    }
  } else if (state == THINKING) {
    for (int i = 0; i < 8; i++) {
      float a = (step - i * 1.1f) * 0.45f;
      face.fillCircle(120 + (int)(32 * cos(a)), 155 + (int)(32 * sin(a)), max(1, 8 - i), 1);
    }
  } else {
    ease(mouth, level, 0.6f);
    int rx = 34 - (int)(mouth * 0.08f), ry = 5 + (int)(mouth * 0.36f);
    face.fillEllipse(120, 150, rx, ry, 1);
    if (ry > 14) face.fillEllipse(120, 150, rx - 9, ry - 9, 0);
  }
  face.pushSprite(FX, FY);
}

void setState(State s, const char *label) {
  state = s;
  uint16_t c = s == ERR ? TFT_RED : s == LISTENING ? TFT_GREEN : s == THINKING ? TFT_YELLOW : CYAN;
  face.setBitmapColor(c, TFT_BLACK);
  tft.fillRect(0, 200, 320, 40, TFT_BLACK);
  tft.setTextDatum(MC_DATUM);
  tft.setTextColor(c, TFT_BLACK);
  tft.drawString(label, 160, 220, 4);
  drawFace(10);
}
void animate() {
  static uint32_t last = 0;
  static int step = 0;
  if (millis() - last < 50) return;
  last = millis();
  drawFace(++step);
}

// ---------- microphone ----------
int micSckPin = MIC_SCK, micWsPin = MIC_WS;
void installMic(i2s_channel_fmt_t ch, i2s_comm_format_t fmt = I2S_COMM_FORMAT_STAND_I2S) {
  i2s_config_t mic = {};
  mic.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
  mic.sample_rate = RATE;
  mic.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
  mic.channel_format = ch;
  mic.communication_format = fmt;
  mic.dma_buf_count = 8;
  mic.dma_buf_len = 512;
  mic.tx_desc_auto_clear = false;
  i2s_pin_config_t mp = {};
  mp.mck_io_num = I2S_PIN_NO_CHANGE;
  mp.bck_io_num = micSckPin; mp.ws_io_num = micWsPin;
  mp.data_out_num = I2S_PIN_NO_CHANGE; mp.data_in_num = MIC_SD;
  i2s_driver_install(I2S_NUM_1, &mic, 0, NULL);
  i2s_set_pin(I2S_NUM_1, &mp);
  gpio_pullup_dis((gpio_num_t)MIC_SD);
  gpio_pulldown_en((gpio_num_t)MIC_SD);        // an undriven SD line reads 0 instead of noise
}

// ~0.15 s of audio -> median absolute deviation. Stuck line = 0, random bits = -2, no data = -1.
int micActivity(uint32_t *sampleOut) {
  static int32_t raw[256];
  static int32_t v[1024];
  size_t n = 0;
  for (int i = 0; i < 24; i++) i2s_read(I2S_NUM_1, raw, sizeof(raw), &n, 200 / portTICK_PERIOD_MS);   // INMP441 needs ~250 ms of clock first
  int cnt = 0;
  for (int b = 0; b < 6; b++) {
    i2s_read(I2S_NUM_1, raw, sizeof(raw), &n, 200 / portTICK_PERIOD_MS);
    for (size_t i = 0; i < n / 4 && cnt < 1024; i++) v[cnt++] = raw[i] >> 8;
  }
  *sampleOut = cnt > 100 ? (uint32_t)(v[100] << 8) : 0;
  if (cnt < 64) return -1;
  std::sort(v, v + cnt);
  int32_t med = v[cnt / 2];
  for (int i = 0; i < cnt; i++) v[i] = abs(v[i] - med);
  std::sort(v, v + cnt);
  int mad = v[cnt / 2];
  if (mad > (1 << 20)) return -2;               // random bits (floating line), not a microphone
  return mad;
}

int autoMic() {
  struct Cfg { i2s_channel_fmt_t ch; i2s_comm_format_t fmt; bool swap; const char *name; };
  const Cfg cfg[8] = {
    { I2S_CHANNEL_FMT_ONLY_LEFT,  I2S_COMM_FORMAT_STAND_I2S, false, "LEFT/I2S" },
    { I2S_CHANNEL_FMT_ONLY_RIGHT, I2S_COMM_FORMAT_STAND_I2S, false, "RIGHT/I2S" },
    { I2S_CHANNEL_FMT_ONLY_LEFT,  I2S_COMM_FORMAT_STAND_MSB, false, "LEFT/MSB" },
    { I2S_CHANNEL_FMT_ONLY_RIGHT, I2S_COMM_FORMAT_STAND_MSB, false, "RIGHT/MSB" },
    { I2S_CHANNEL_FMT_ONLY_LEFT,  I2S_COMM_FORMAT_STAND_I2S, true,  "LEFT/I2S swapped" },
    { I2S_CHANNEL_FMT_ONLY_RIGHT, I2S_COMM_FORMAT_STAND_I2S, true,  "RIGHT/I2S swapped" },
    { I2S_CHANNEL_FMT_ONLY_LEFT,  I2S_COMM_FORMAT_STAND_MSB, true,  "LEFT/MSB swapped" },
    { I2S_CHANNEL_FMT_ONLY_RIGHT, I2S_COMM_FORMAT_STAND_MSB, true,  "RIGHT/MSB swapped" },
  };
  int best = 0, bestAct = -1;
  Serial.printf("--- mic scan (SCK=%d WS=%d SD=%d). TALK or CLAP continuously until it finishes ---\n", MIC_SCK, MIC_WS, MIC_SD);
  for (int k = 0; k < 8; k++) {
    i2s_driver_uninstall(I2S_NUM_1);
    micSckPin = cfg[k].swap ? MIC_WS : MIC_SCK;
    micWsPin  = cfg[k].swap ? MIC_SCK : MIC_WS;
    installMic(cfg[k].ch, cfg[k].fmt);
    uint32_t smp = 0;
    int act = micActivity(&smp);
    Serial.printf("  %-18s SCK=%d WS=%d  activity %7d%s   sample 0x%08X\n", cfg[k].name, micSckPin, micWsPin, act,
                  act == -2 ? " (random noise)" : act == 0 ? " (stuck)" : "", (unsigned)smp);
    if (act > bestAct) { bestAct = act; best = k; }
  }
  Serial.printf("mic scan result: using %s (activity %d)\n", cfg[best].name, bestAct);
  if (bestAct < 3) Serial.println("MIC WARNING: no real signal in any mode. Check: VDD=3.3V, GND, L/R fixed on 3V3 or GND, SD wire to GPIO14, solder joints.");
  i2s_driver_uninstall(I2S_NUM_1);
  micSckPin = cfg[best].swap ? MIC_WS : MIC_SCK;
  micWsPin  = cfg[best].swap ? MIC_SCK : MIC_WS;
  installMic(cfg[best].ch, cfg[best].fmt);
  return bestAct;
}

void setupI2S() {
  i2s_config_t spk = {};
  spk.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_TX);
  spk.sample_rate = RATE;
  spk.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
  spk.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
  spk.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  spk.dma_buf_count = 8;
  spk.dma_buf_len = 512;
  spk.tx_desc_auto_clear = true;
  i2s_pin_config_t sp = {};
  sp.mck_io_num = I2S_PIN_NO_CHANGE;
  sp.bck_io_num = AMP_BCLK; sp.ws_io_num = AMP_LRC;
  sp.data_out_num = AMP_DIN; sp.data_in_num = I2S_PIN_NO_CHANGE;
  i2s_driver_install(I2S_NUM_0, &spk, 0, NULL);
  i2s_set_pin(I2S_NUM_0, &sp);
  installMic(MIC_CHANNEL);
}

void beep() {
  static int16_t st[512];
  float ph = 0;
  for (int c = 0; c < 19; c++) {
    for (int i = 0; i < 256; i++) { int16_t v = (int16_t)(sinf(ph) * 9000 * VOLUME); ph += 2 * PI * 800 / RATE; st[2 * i] = st[2 * i + 1] = v; }
    size_t w;
    i2s_write(I2S_NUM_0, st, sizeof(st), &w, portMAX_DELAY);
  }
  i2s_zero_dma_buffer(I2S_NUM_0);
}
bool talking() {
  static uint32_t last = 0;
  if (digitalRead(BTN) == LOW || tft.getTouchRawZ() > 350) { last = millis(); return true; }
  return last && millis() - last < 200;
}
void fail(const char *msg) {
  Serial.printf("!!! FAILED: %s\n", msg);
  setState(ERR, msg); delay(2000); setState(IDLE, "Hold to talk");
}

size_t readMic(int16_t *out) {
  static int32_t raw[256];
  size_t n = 0;
  i2s_read(I2S_NUM_1, raw, sizeof(raw), &n, 200 / portTICK_PERIOD_MS);
  n /= 4;
  long sum = 0;
  for (size_t i = 0; i < n; i++) {
    int32_t v = constrain(raw[i] >> 15, -32768, 32767);
    out[i] = v;
    sum += abs(v);
  }
  level = n ? min(100L, sum / (long)n / 10) : 0;
  return n;
}

// ---------- finding the server ----------
WiFiMulti wifiMulti;
Preferences prefs;
String bridgeHost;
bool bridgeDirty = false;
uint32_t lastDiscover = 0;

String hmacHex(const String &key, const String &msg) {
  uint8_t out[32];
  mbedtls_md_context_t ctx;
  mbedtls_md_init(&ctx);
  mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), 1);
  mbedtls_md_hmac_starts(&ctx, (const unsigned char *)key.c_str(), key.length());
  mbedtls_md_hmac_update(&ctx, (const unsigned char *)msg.c_str(), msg.length());
  mbedtls_md_hmac_finish(&ctx, out);
  mbedtls_md_free(&ctx);
  String hex;
  for (int i = 0; i < 32; i++) { char b[3]; snprintf(b, sizeof(b), "%02x", out[i]); hex += b; }
  return hex;
}

String httpsGet(const char *host, const String &path, size_t maxBytes = 6000) {
  WiFiClientSecure net;
  net.setInsecure();
  net.setTimeout(8);
  if (!net.connect(host, 443)) return "";
  net.printf("GET %s HTTP/1.0%sHost: %s%sConnection: close%s%s", path.c_str(), "\r\n", host, "\r\n", "\r\n", "\r\n");
  uint32_t t = millis();
  while (!net.available()) { if (!net.connected() || millis() - t > 8000) return ""; delay(5); }
  String status = net.readStringUntil('\n');
  if (status.indexOf(" 200") < 0) return "";
  while (net.connected() || net.available()) { String line = net.readStringUntil('\n'); if (line.length() <= 1) break; }
  String body;
  t = millis();
  while ((net.connected() || net.available()) && body.length() < maxBytes && millis() - t < 5000) {
    int n = net.available();
    if (n > 0) { char b[128]; n = net.read((uint8_t *)b, n > 128 ? 128 : n); if (n > 0) { body.concat(b, n); t = millis(); } }
    else delay(5);
  }
  return body;
}

bool discoverBridge() {
  Serial.println("discovery: asking ntfy.sh for the server address ...");
  String body = httpsGet("ntfy.sh", String("/") + DISCOVERY_TOPIC + "/raw?poll=1&since=1h");
  if (!body.length()) { Serial.println("discovery: no answer from ntfy.sh"); return false; }
  String found;
  int pos = 0;
  while (pos < (int)body.length()) {
    int nl = body.indexOf('\n', pos);
    if (nl < 0) nl = body.length();
    String line = body.substring(pos, nl);
    pos = nl + 1;
    line.trim();
    if (!line.startsWith("rafiq1 ")) continue;
    String rest = line.substring(7);
    int sp = rest.indexOf(' ');
    if (sp < 1) continue;
    String host = rest.substring(0, sp);
    String sig = rest.substring(sp + 1);
    sig.trim();
    if (host.length() < 8 || host.length() > 80 || host.indexOf('/') >= 0) continue;
    if (!hmacHex(String(BRIDGE_KEY), "rafiq1 " + host).equalsIgnoreCase(sig)) continue;
    found = host;
  }
  if (!found.length()) { Serial.println("discovery: no valid signed address yet (is the PC bridge running?)"); return false; }
  if (found != bridgeHost) {
    Serial.println("discovery: NEW server address: " + found);
    bridgeHost = found;
    prefs.putString("host", found);
  } else Serial.println("discovery: address unchanged: " + found);
  return true;
}

// ---------- HTTPS helpers ----------
#define BLK 8192
#define MAX_BLK 20
uint8_t *blk[MAX_BLK];
String histUser[3], histBot[3];
int bodyLen = -1;

void freeBlocks() { for (auto &b : blk) { free(b); b = nullptr; } }

String readBody(WiFiClientSecure &net);
bool openPost(WiFiClientSecure &net, const char *path, const String &type, size_t len) {
  net.setInsecure();
  net.setTimeout(30);
  net.setHandshakeTimeout(30);
  Serial.printf("-> POST https://%s%s  (%u bytes body)  free RAM %u  WiFi %d dBm\n", bridgeHost.c_str(), path, (unsigned)len, (unsigned)ESP.getFreeHeap(), WiFi.RSSI());
  bool ok = false;
  for (int attempt = 1; attempt <= 4 && !ok; attempt++) {   // a flaky connection drops handshakes: retry
    if (net.connect(bridgeHost.c_str(), 443)) { ok = true; break; }
    char err[100] = "";
    net.lastError(err, sizeof(err));
    Serial.printf("!!! connect attempt %d/4 failed: %s (WiFi %d dBm)\n", attempt, err, WiFi.RSSI());
    net.stop();
    for (int i = 0; i < 10; i++) { animate(); delay(100); }
  }
  if (!ok) {
    Serial.println("!!! cannot connect to " + bridgeHost + " (check the PC bridge is running and the WiFi signal)");
    bridgeDirty = true;
    return false;
  }
  net.printf("POST %s HTTP/1.0\r\nHost: %s\r\nX-API-Key: %s\r\n", path, bridgeHost.c_str(), BRIDGE_KEY);
  net.printf("Content-Type: %s\r\nContent-Length: %u\r\n\r\n", type.c_str(), (unsigned)len);
  return true;
}
bool sendAll(WiFiClientSecure &net, const uint8_t *p, size_t n) {
  while (n) {
    size_t w = net.write(p, n > 1024 ? 1024 : n);
    if (!w) { Serial.println("!!! send failed"); return false; }
    p += w; n -= w;
    animate();
  }
  return true;
}
String readBody(WiFiClientSecure &net) {
  String s;
  uint32_t last = millis();
  while ((net.connected() || net.available()) && millis() - last < (s.length() ? 2500 : 30000)) {
    int n = net.available();
    if (n > 0) {
      char b[128];
      n = net.read((uint8_t *)b, n > 128 ? 128 : n);
      if (n > 0) { s.concat(b, n); last = millis(); }
      if (bodyLen >= 0 && (int)s.length() >= bodyLen) break;
    } else delay(2);
    animate();
  }
  return s;
}

bool readHeaders(WiFiClientSecure &net) {
  uint32_t t = millis();
  while (!net.available()) {
    animate();
    if (!net.connected() || millis() - t > 60000) { Serial.println("!!! no reply from server"); return false; }
    delay(5);
  }
  String status = net.readStringUntil('\n');
  String st = status; st.trim();
  Serial.println("<- " + st);
  bodyLen = -1;
  while (net.connected() || net.available()) {
    String line = net.readStringUntil('\n');
    if (line.length() <= 1) break;
    line.toLowerCase();
    if (line.startsWith("content-length:")) bodyLen = line.substring(15).toInt();
  }
  if (status.indexOf(" 200") < 0) {
    if (status.indexOf(" 5") == 8) bridgeDirty = true;
    Serial.println("!!! server refused: 401 = wrong key, 429 = blocked/rate limit, 5xx = server or tunnel down");
    Serial.println(readBody(net));
    return false;
  }
  return true;
}

size_t record() {
  static int16_t pcm[256];
  size_t total = 0;
  int count = 0;
  while (count < MAX_BLK && ESP.getFreeHeap() > 70000 + BLK) {
    if (!(blk[count] = (uint8_t *)malloc(BLK))) break;
    count++;
  }
  size_t old;
  do { i2s_read(I2S_NUM_1, pcm, sizeof(pcm), &old, 0); } while (old);
  size_t cap = (size_t)count * BLK;
  Serial.printf("recording... buffer %.1f s\n", (float)cap / 2 / RATE);
  while (talking() && total < cap) {
    size_t bytes = readMic(pcm) * 2;
    for (size_t i = 0; i < bytes && total < cap; i++, total++)
      blk[total / BLK][total % BLK] = ((uint8_t *)pcm)[i];
    animate();
  }
  { int peak = 0;
    for (size_t i = 0; i + 1 < total; i += 2) { int v = abs(*(int16_t *)&blk[i / BLK][i % BLK]); if (v > peak) peak = v; }
    Serial.printf("mic peak %d of 32767%s\n", peak, peak < 300 ? "  <-- very quiet: mic probably silent, send 'mic' in Serial to rescan" : ""); }
  { static int16_t sm[512]; int c = 0;
    for (size_t i = 0; i + 1 < total && c < 512; i += (total / 512 + 1) & ~1) sm[c++] = *(int16_t *)&blk[i / BLK][i % BLK];
    if (c > 8) { std::sort(sm, sm + c); int md = sm[c / 2]; for (int i = 0; i < c; i++) sm[i] = abs(sm[i] - md); std::sort(sm, sm + c);
      Serial.printf("mic activity %d (about 0-1 = no sound reaches the mic)\n", sm[c / 2]); } }
  for (int i = (total + BLK - 1) / BLK; i < count; i++) { free(blk[i]); blk[i] = nullptr; }
  return total;
}

// ---------- STT ----------
bool sttNetErr = false;
String transcribe(size_t pcmLen) {
  const String B = "----rafiq7MA4YWxk";
  auto field = [&](const char *n, const char *v) {
    return "--" + B + "\r\nContent-Disposition: form-data; name=\"" + n + "\"\r\n\r\n" + v + "\r\n";
  };
  String head = field("model", "whisper") + field("language", BRIDGE_LANG) +
      "--" + B + "\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"a.wav\"\r\n"
      "Content-Type: audio/wav\r\n\r\n";
  String tail = "\r\n--" + B + "--\r\n";

  uint8_t h[44] = {'R','I','F','F',0,0,0,0,'W','A','V','E','f','m','t',' ',16,0,0,0,1,0,1,0,
                   0,0,0,0,0,0,0,0,2,0,16,0,'d','a','t','a',0,0,0,0};
  auto put32 = [&](int pos, uint32_t v) { memcpy(h + pos, &v, 4); };
  put32(4, 36 + pcmLen); put32(24, RATE); put32(28, RATE * 2); put32(40, pcmLen);

  Serial.printf("STT: sending %u bytes of audio (%.1f s), language=%s\n", (unsigned)pcmLen, (float)pcmLen / 2 / RATE, BRIDGE_LANG);
  WiFiClientSecure net;
  size_t total = head.length() + 44 + pcmLen + tail.length();
  sttNetErr = true;
  if (!openPost(net, "/transcribe", "multipart/form-data; boundary=" + B, total)) return "";
  if (!sendAll(net, (const uint8_t *)head.c_str(), head.length()) || !sendAll(net, h, 44)) return "";
  for (size_t sent = 0, i = 0; sent < pcmLen; i++) {
    size_t n = min((size_t)BLK, pcmLen - sent);
    sent += n;
    if (!sendAll(net, blk[i], n)) return "";
    free(blk[i]); blk[i] = nullptr;
  }
  if (!sendAll(net, (const uint8_t *)tail.c_str(), tail.length())) return "";
  Serial.println("STT: upload finished, waiting for the server ...");
  if (!readHeaders(net)) return "";
  sttNetErr = false;

  JsonDocument doc;
  String res = readBody(net);
  Serial.println("STT raw reply: " + res.substring(0, 300));
  deserializeJson(doc, res.substring(max(0, res.indexOf('{'))));
  String text = doc["text"] | "";
  text.trim();
  return text;
}

// ---------- LLM ----------
String chat(const String &heard) {
  JsonDocument req;
  req["lang"] = BRIDGE_LANG;
  JsonArray m = req["messages"].to<JsonArray>();
  auto add = [&](const char *role, const String &c) {
    JsonObject o = m.add<JsonObject>(); o["role"] = role; o["content"] = c;
  };
  for (int i = 0; i < 3; i++)
    if (histUser[i].length()) { add("user", histUser[i]); add("assistant", histBot[i]); }
  add("user", heard);
  String body;
  serializeJson(req, body);
  Serial.println("LLM: sending: " + body.substring(0, 300));

  WiFiClientSecure net;
  if (!openPost(net, "/chat", "application/json", body.length())) return "";
  if (!sendAll(net, (const uint8_t *)body.c_str(), body.length()) || !readHeaders(net)) return "";
  JsonDocument doc;
  String res = readBody(net);
  Serial.println("LLM raw reply: " + res.substring(0, 300));
  deserializeJson(doc, res.substring(max(0, res.indexOf('{'))));
  String answer = doc["text"] | "";
  answer.trim();
  if (!answer.length()) return "";
  for (int i = 0; i < 2; i++) { histUser[i] = histUser[i + 1]; histBot[i] = histBot[i + 1]; }
  histUser[2] = heard; histBot[2] = answer;
  return answer;
}

int failedStep = 0;   // 1 = STT failed, 2 = LLM failed, 3 = nothing heard
String ask(size_t pcmLen) {
  uint32_t t0 = millis();
  String heard = transcribe(pcmLen);
  Serial.printf("STT took %u ms\n", (unsigned)(millis() - t0));
  if (!heard.length()) { Serial.println("YOU (heard): <nothing recognised>"); failedStep = sttNetErr ? 1 : 3; return ""; }
  Serial.println("YOU (heard): " + heard);
  t0 = millis();
  String answer = chat(heard);
  Serial.printf("LLM took %u ms\n", (unsigned)(millis() - t0));
  if (!answer.length()) failedStep = 2;
  return answer;
}

String clip(const String &s, int maxChars) {
  int chars = 0;
  for (unsigned i = 0; i < s.length(); i++)
    if (((uint8_t)s[i] & 0xC0) != 0x80 && ++chars > maxChars) return s.substring(0, i);
  return s;
}

// ---------- TTS: raw 16-bit mono 16 kHz PCM ----------
bool tts(const String &text) {
  JsonDocument req;
  req["text"] = clip(text, 300);
  req["lang"] = BRIDGE_LANG;
  req["format"] = "pcm";
  String body;
  serializeJson(req, body);
  Serial.println("TTS: sending: " + body.substring(0, 300));

  WiFiClientSecure net;
  if (!openPost(net, "/tts", "application/json", body.length())) return false;
  if (!sendAll(net, (const uint8_t *)body.c_str(), body.length()) || !readHeaders(net)) return false;
  if (bodyLen < 2) { Serial.println("!!! TTS: empty reply"); return false; }
  const size_t TBLK = 4096;
  static int16_t *seg[48];
  bool ps = psramFound();
  int segs = 0;
  while (segs < 48) {
    if (!ps && (ESP.getFreeHeap() < 30000 + 2 * TBLK || ESP.getMaxAllocHeap() < 2 * TBLK)) break;
    seg[segs] = (int16_t *)(ps ? ps_malloc(2 * TBLK) : malloc(2 * TBLK));
    if (!seg[segs]) break;
    segs++;
  }
  size_t cap = (size_t)segs * TBLK;
  Serial.printf("TTS reply %d bytes, buffer %.1f s (%d blocks)\n", bodyLen, (float)cap / RATE, segs);
  if (!segs) { Serial.println("!!! no RAM for audio buffer"); return false; }

  setState(SPEAKING, "Speaking...");
  i2s_set_sample_rates(I2S_NUM_0, RATE);

  static uint8_t buf[1024];
  static int16_t st[1024];
  size_t have = 0, n = 0, played = 0, bytesIn = 0;
  int peak = 0;
  uint32_t lastData = millis();
  bool more = true;
  while (more) {
    while (n < cap) {
      if (bytesIn >= (size_t)bodyLen && have < 2) { more = false; break; }
      if (millis() - lastData > 10000) { Serial.println("!!! TTS: download stalled"); more = false; break; }
      int got = 0;
      int avail = net.available();
      if (avail > 0 && have < sizeof(buf) && bytesIn < (size_t)bodyLen)
        got = net.read(buf + have, min((size_t)avail, min(sizeof(buf) - have, (size_t)bodyLen - bytesIn)));
      if (got > 0) { have += got; bytesIn += got; lastData = millis(); }
      size_t groups = min(have / 2, cap - n);
      for (size_t g = 0; g < groups; g++) {
        int16_t sm; memcpy(&sm, buf + g * 2, 2);
        int16_t v = (int16_t)(sm * VOLUME);
        if (abs(v) > peak) peak = abs(v);
        seg[n / TBLK][n % TBLK] = v;
        n++;
      }
      size_t used = groups * 2;
      memmove(buf, buf + used, have - used);
      have -= used;
      if (got <= 0 && groups == 0) {
        if (avail <= 0 && !net.connected() && millis() - lastData > 1500) { more = false; break; }
        delay(2);
      }
    }
    for (size_t i = 0; i < n;) {
      size_t chunk = min((size_t)512, n - i);
      const int16_t *src = seg[i / TBLK] + (i % TBLK);
      long sum = 0;
      for (size_t j = 0; j < chunk; j++) { st[2 * j] = st[2 * j + 1] = src[j]; sum += abs(src[j]); }
      size_t w;
      i2s_write(I2S_NUM_0, st, chunk * 4, &w, portMAX_DELAY);
      level = min(100L, sum / (long)chunk / 60);
      i += chunk;
      animate();
    }
    played += n;
    n = 0;
  }
  for (int i = 0; i < segs; i++) { free(seg[i]); seg[i] = nullptr; }
  Serial.printf("TTS received %u of %d bytes, played %u samples (%.1f s), peak %d\n",
                (unsigned)bytesIn, bodyLen, (unsigned)played, (float)played / RATE, peak);
  delay(250);
  i2s_zero_dma_buffer(I2S_NUM_0);
  return played > 0;
}

void converse() {
  Serial.println("\n===== NEW TURN =====");
  setState(LISTENING, "Listening...");
  size_t len = record();
  if (len < RATE / 2) { freeBlocks(); return fail("Too short"); }
  setState(THINKING, "Thinking...");
  Serial.printf("recorded %u bytes\n", (unsigned)len);
  String answer = ask(len);
  freeBlocks();
  if (!answer.length()) return fail(failedStep == 1 ? "STT failed" : failedStep == 3 ? "No speech heard" : "LLM failed");
  Serial.println("BOT: " + answer);
  if (!tts(answer)) return fail("TTS failed");
  setState(IDLE, "Hold to talk");
  Serial.println("===== TURN DONE =====");
}

void typed(String text) {
  text.trim();
  if (!text.length()) return;
  if (text == "beep") { beep(); Serial.println("beep played"); return; }
  if (text == "mic") { autoMic(); return; }
  if (text == "wifi") { Serial.printf("WiFi %s, %d dBm (better than -70 is good, -90 is unusable)\n", WiFi.SSID().c_str(), WiFi.RSSI()); return; }
  if (text == "host") { Serial.println("server: " + bridgeHost); return; }
  if (text.startsWith("host ")) { bridgeHost = text.substring(5); bridgeHost.trim(); prefs.putString("host", bridgeHost); Serial.println("server set to " + bridgeHost); return; }
  Serial.println("YOU (typed): " + text);
  setState(THINKING, "Thinking...");
  String answer = chat(text);
  if (!answer.length()) { failedStep = 2; return fail("LLM failed"); }
  Serial.println("BOT: " + answer);
  if (!tts(answer)) return fail("TTS failed");
  setState(IDLE, "Hold to talk");
}

void connectWiFi() {
  setState(THINKING, "WiFi...");
  Serial.println("WiFi: connecting ...");
  while (wifiMulti.run(10000) != WL_CONNECTED) animate();
  Serial.printf("WiFi OK: %s, IP %s, %d dBm%s\n", WiFi.SSID().c_str(), WiFi.localIP().toString().c_str(), WiFi.RSSI(),
                WiFi.RSSI() < -80 ? "   <-- WEAK SIGNAL: move closer to the router or use a phone hotspot" : "");
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== RAFIQ voice assistant ===");
  Serial.printf("pins: mic SCK=%d WS=%d SD=%d | amp BCLK=%d LRC=%d DIN=%d | lang=%s\n",
                MIC_SCK, MIC_WS, MIC_SD, AMP_BCLK, AMP_LRC, AMP_DIN, BRIDGE_LANG);
  pinMode(BTN, INPUT_PULLUP);
  prefs.begin("rafiq", false);
  bridgeHost = prefs.getString("host", BRIDGE_HOST_DEFAULT);
  Serial.println("saved server: " + bridgeHost);
  tft.init();
  tft.setRotation(1);   // landscape; use 3 if the picture is upside down
  tft.fillScreen(TFT_BLACK);
  face.setColorDepth(1);
  face.createSprite(FW, FH);

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setTxPower(WIFI_POWER_19_5dBm);          // strongest WiFi transmit power
  if (strlen(WIFI1_SSID)) wifiMulti.addAP(WIFI1_SSID, WIFI1_PASS);
  if (strlen(WIFI2_SSID)) wifiMulti.addAP(WIFI2_SSID, WIFI2_PASS);
  if (strlen(WIFI3_SSID)) wifiMulti.addAP(WIFI3_SSID, WIFI3_PASS);
  connectWiFi();

  setState(THINKING, "Finding server");
  if (!discoverBridge()) Serial.println("using saved server address: " + bridgeHost);
  lastDiscover = millis();

  setupI2S();
  beep();
  Serial.println("You should have heard a beep (speaker OK).");
  setState(LISTENING, "TALK NOW...");           // the mic scan needs sound: talk or clap for ~6 s
  if (autoMic() < 3) { setState(ERR, "Mic silent"); delay(2500); }
  setState(IDLE, "Hold to talk");
  Serial.println("Ready. Hold the screen (or BOOT) to talk, or type a message here and press Enter.");
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    bridgeDirty = true;
    setState(IDLE, "Hold to talk");
  }
  animate();
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    typed(line);
    while (Serial.available()) Serial.read();
  }
  if (talking()) {
    converse();
    while (talking()) delay(20);
  } else if (bridgeDirty || millis() - lastDiscover > 120000) {
    lastDiscover = millis();
    if (discoverBridge()) bridgeDirty = false;
  }
  delay(5);
}
