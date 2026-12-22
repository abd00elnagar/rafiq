// Rafiq, talking to Gemini Live directly: no PC, no server. Hold the screen (or BOOT) to talk, release to hear.
//   mic -> one WebSocket -> Gemini -> speaker. The sketch in ../rafiq_landscape is the PC-server version.
// Libraries: TFT_eSPI only. Board package: esp32 2.0.17. Protocol code is in live_core.h.
// WARNING: the API key is stored on the chip; anyone holding the robot can read it out.
#include <WiFi.h>
#include <WiFiMulti.h>
#include <WiFiClientSecure.h>
#include <TFT_eSPI.h>
#include <driver/i2s.h>
#include <driver/gpio.h>
#include <algorithm>
#include "live_core.h"
#if __has_include("secrets.h")
#include "secrets.h"                       // optional, not committed: your Wi-Fi and key instead of the lines below
#endif
// Test mode for a simulator without a mic or speaker (build with -DSIM_AUDIO=1): a recorded sentence is sent
// instead of the mic, the reply is only counted, and free memory is printed. See test/make_clip.py.
#ifndef SIM_AUDIO
#define SIM_AUDIO 0
#endif
#if SIM_AUDIO
#include "sim_clip.h"
#endif

// ====== EDIT THESE ======
#ifndef WIFI1_SSID
#define WIFI1_SSID ""  // paste from .env
#endif
#ifndef WIFI1_PASS
#define WIFI1_PASS ""  // paste from .env
#endif
#ifndef WIFI2_SSID
#define WIFI2_SSID ""  // paste from .env
#endif
#ifndef WIFI2_PASS
#define WIFI2_PASS ""  // paste from .env
#endif
#ifndef GEMINI_API_KEY
#define GEMINI_API_KEY ""  // paste from bridge/.env
#endif
#define GEMINI_MODEL "gemini-4-live"
#define SYSTEM_PROMPT "You are Rafiq, a friendly voice assistant. Always speak English. Answer in one or two short sentences."
#define VOLUME     0.6f
// ========================

#define OUT_RATE 24000                     // Gemini sends 24 kHz; the mic records at RATE (16 kHz)
#define HOST "generativelanguage.googleapis.com"
#define PATH "/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"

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
#if SIM_AUDIO
  if (digitalRead(BTN) == LOW) { last = millis(); return true; }   // no touch chip in the simulator
#else
  if (digitalRead(BTN) == LOW || tft.getTouchRawZ() > 350) { last = millis(); return true; }
#endif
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

// ---------- connection to Gemini ----------
void memory(const char *when) {
  Serial.printf("MEM %-22s free %6u  lowest so far %6u  largest block %6u\n", when,
                (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap(), (unsigned)ESP.getMaxAllocHeap());
}
WiFiMulti wifiMulti;
WiFiClientSecure net;
bool ready = false, turnDone = false, reconnectSoon = false;
char resumeHandle[1024] = "";
String heardText, saidText;
size_t audioBytes = 0;
uint32_t releasedAt = 0, retryAt = 0;

void sendFrame(uint8_t opcode, const uint8_t *data, size_t n) {
  static uint8_t frame[4200];
  if (n + 8 > sizeof(frame)) { Serial.println("!!! message too big"); return; }
  uint32_t r = esp_random();
  uint8_t mask[4] = { uint8_t(r), uint8_t(r >> 8), uint8_t(r >> 16), uint8_t(r >> 24) };
  size_t len = wsFrame(frame, opcode, data, n, mask);
  for (size_t sent = 0; sent < len;) {
    size_t w = net.write(frame + sent, len - sent);
    if (!w) { Serial.println("!!! send failed"); net.stop(); ready = false; return; }
    sent += w;
  }
}
void sendText(const char *s) { sendFrame(1, (const uint8_t *)s, strlen(s)); }

struct Robot : LiveSink {
  void audio(const uint8_t *p, size_t n) override {        // play each piece as soon as it arrives
    static int16_t st[1024];
    if (!audioBytes) {
      Serial.printf("reply started %u ms after you let go\n", (unsigned)(millis() - releasedAt));
      setState(SPEAKING, "Speaking...");
    }
    audioBytes += n;
    size_t samples = n / 2;
    long sum = 0;
    for (size_t i = 0; i < samples; i++) {
      int16_t s;
      memcpy(&s, p + 2 * i, 2);
      s = (int16_t)(s * VOLUME);
      st[2 * i] = st[2 * i + 1] = s;
      sum += abs(s);
    }
#if !SIM_AUDIO
    size_t w;
    i2s_write(I2S_NUM_0, st, samples * 4, &w, portMAX_DELAY);
#endif
    level = samples ? min(100L, sum / (long)samples / 60) : 0;
    animate();
  }
  void heard(const char *t) override { heardText += t; }
  void said(const char *t) override { saidText += t; }
  void setupComplete() override { ready = true; }
  void turnComplete() override { turnDone = true; }
  void goAway() override { reconnectSoon = true; }
  void handle(const char *h) override { snprintf(resumeHandle, sizeof(resumeHandle), "%s", h); }
  void ping(const uint8_t *p, size_t n) override { sendFrame(10, p, n); }
  void closed(int code, const char *why) override {
    Serial.printf("connection closed by Google: %d %s\n", code, why);
    if (!ready) resumeHandle[0] = 0;                       // a refused setup: do not retry with a stale handle
    ready = false;
    net.stop();
  }
} robot;
WsReader reader(robot);

void pump() {                                              // handle whatever has arrived
  static uint8_t buf[1024];
  while (net.available() > 0) {
    int n = net.read(buf, sizeof(buf));
    if (n <= 0) break;
    reader.feed(buf, n);
  }
}

bool connectLive() {
  ready = false;
  reconnectSoon = false;
  net.stop();
  reader.reset();
  net.setInsecure();
  net.setTimeout(15);
  net.setHandshakeTimeout(20);
  uint32_t t0 = millis();
  if (!net.connect(HOST, 443)) { Serial.println("!!! cannot reach Google"); return false; }
  uint8_t nonce[16];
  esp_fill_random(nonce, sizeof(nonce));
  char wsKey[32];
  b64Encode(nonce, sizeof(nonce), wsKey);
  net.printf("GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
             "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nx-goog-api-key: %s\r\n\r\n",
             PATH, HOST, wsKey, GEMINI_API_KEY);
  String status = net.readStringUntil('\n');
  if (status.indexOf(" 101") < 0) { Serial.println("!!! refused: " + status); net.stop(); return false; }
  while (net.connected() || net.available()) { String line = net.readStringUntil('\n'); if (line.length() <= 1) break; }
  static char setup[1800];
  liveSetup(setup, sizeof(setup), GEMINI_MODEL, SYSTEM_PROMPT, resumeHandle);
  sendText(setup);
  uint32_t t = millis();
  while (!ready && net.connected() && millis() - t < 10000) { pump(); animate(); delay(5); }
  Serial.printf(ready ? "connected to %s in %u ms\n" : "!!! %s did not accept the setup (%u ms)\n",
                GEMINI_MODEL, (unsigned)(millis() - t0));
  return ready;
}

// ---------- one turn ----------
void converse() {
  if (!ready && !connectLive()) return fail("No connection");
  Serial.println("\n===== NEW TURN =====");
  setState(LISTENING, "Listening...");
  heardText = "";
  saidText = "";
  audioBytes = 0;
  turnDone = false;

  static int16_t chunk[1280 + 256];                        // 80 ms
  static char msg[3600];
  size_t total = 0;
#if SIM_AUDIO
  sendText(LIVE_ACTIVITY_START);
  for (size_t at = 0; at < simSamples && ready; at += 1280) {     // the recorded sentence, at real speed
    size_t n = min((size_t)1280, simSamples - at);
    memcpy(chunk, simClip + at, n * 2);
    liveAudio(msg, (const uint8_t *)chunk, n * 2);
    sendText(msg);
    total += n;
    delay(80);
    pump();
    animate();
  }
#else
  size_t old, have = 0;
  do { i2s_read(I2S_NUM_1, chunk, sizeof(chunk), &old, 0); } while (old);
  sendText(LIVE_ACTIVITY_START);
  while (talking() && ready) {                             // send while you are still speaking
    have += readMic(chunk + have);
    if (have >= 1280) {
      liveAudio(msg, (const uint8_t *)chunk, 2560);
      sendText(msg);
      total += 1280;
      have -= 1280;
      memmove(chunk, chunk + 1280, have * 2);
    }
    pump();
    animate();
  }
  if (have) { liveAudio(msg, (const uint8_t *)chunk, have * 2); sendText(msg); total += have; }
#endif
  sendText(LIVE_ACTIVITY_END);
  releasedAt = millis();
  level = 0;
  Serial.printf("sent %.1f s of speech\n", (float)total / RATE);
  setState(THINKING, "Thinking...");

  size_t lastBytes = 0;
  uint32_t last = millis();
  while (!turnDone && ready && net.connected() && millis() - last < 20000) {
    pump();
    animate();
    if (audioBytes != lastBytes) { lastBytes = audioBytes; last = millis(); }
    delay(2);
  }
#if !SIM_AUDIO
  delay(350);                                              // let the speaker finish
  i2s_zero_dma_buffer(I2S_NUM_0);
#endif
  level = 0;
  Serial.println("YOU (heard): " + heardText);
  Serial.println("BOT: " + saidText);
  Serial.printf("reply audio: %u bytes (%.1f s)\n", (unsigned)audioBytes, audioBytes / 2.0f / OUT_RATE);
  memory("after the turn");
  if (!audioBytes) return fail("No reply");
  setState(IDLE, "Hold to talk");
}

void connectWiFi() {
  setState(THINKING, "WiFi...");
  Serial.println("WiFi: connecting ...");
  while (wifiMulti.run(10000) != WL_CONNECTED) animate();
  Serial.printf("WiFi OK: %s, %d dBm\n", WiFi.SSID().c_str(), WiFi.RSSI());
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== RAFIQ live ===");
  pinMode(BTN, INPUT_PULLUP);
  tft.init();
  tft.setRotation(1);   // landscape; use 3 if the picture is upside down
  tft.fillScreen(TFT_BLACK);
  face.setColorDepth(1);
  face.createSprite(FW, FH);

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setTxPower(WIFI_POWER_19_5dBm);
  if (strlen(WIFI1_SSID)) wifiMulti.addAP(WIFI1_SSID, WIFI1_PASS);
  if (strlen(WIFI2_SSID)) wifiMulti.addAP(WIFI2_SSID, WIFI2_PASS);
  connectWiFi();

#if SIM_AUDIO
  static void *dma = malloc(32 * 1024);                    // stands in for the I2S buffers of the real chip
  Serial.println(dma ? "SIM_AUDIO: no mic or speaker" : "!!! SIM_AUDIO: no memory for the stand-in buffers");
#else
  setupI2S();
  beep();                                                  // generated for 16 kHz, so before the rate change
  delay(300);
  i2s_set_sample_rates(I2S_NUM_0, OUT_RATE);
  setState(LISTENING, "TALK NOW...");                      // the mic scan needs sound
  if (autoMic() < 3) { setState(ERR, "Mic silent"); delay(2500); }
#endif
  memory("before connecting");
  setState(THINKING, "Connecting...");
  connectLive();
  memory("connected");
  setState(IDLE, "Hold to talk");
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) { connectWiFi(); ready = false; setState(IDLE, "Hold to talk"); }
  animate();
#if SIM_AUDIO
  static uint32_t nextTurn = 3000;
  if (millis() > nextTurn) { converse(); nextTurn = millis() + 15000; }
#endif
  if (talking()) {
    converse();
    while (talking()) delay(20);
  } else {
    pump();
    // Google closes a quiet connection after about 2 minutes; reopen now so the next press has no wait
    if ((reconnectSoon || !ready || !net.connected()) && millis() > retryAt) {
      retryAt = millis() + 5000;
      connectLive();
      setState(IDLE, "Hold to talk");
    }
  }
  delay(5);
}
