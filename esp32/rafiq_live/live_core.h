// Gemini Live protocol pieces with no Arduino dependency, so they can also be compiled and tested on a PC
// (see test/test_core.cpp). WebSocket framing, the few messages we send, and a streaming reader for replies:
// reply audio is decoded as it arrives, so a large message never has to fit in the ESP32's RAM.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

// ---------- base64 ----------
inline size_t b64Encode(const uint8_t *in, size_t n, char *out) {   // out needs 4*((n+2)/3)+1
  static const char *T = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  size_t o = 0;
  for (size_t i = 0; i < n; i += 3) {
    uint32_t v = (uint32_t)in[i] << 16 | (i + 1 < n ? (uint32_t)in[i + 1] << 8 : 0) | (i + 2 < n ? in[i + 2] : 0);
    out[o++] = T[v >> 18 & 63];
    out[o++] = T[v >> 12 & 63];
    out[o++] = i + 1 < n ? T[v >> 6 & 63] : '=';
    out[o++] = i + 2 < n ? T[v & 63] : '=';
  }
  out[o] = 0;
  return o;
}
inline int b64Value(char c) {
  if (c >= 'A' && c <= 'Z') return c - 'A';
  if (c >= 'a' && c <= 'z') return c - 'a' + 26;
  if (c >= '0' && c <= '9') return c - '0' + 52;
  if (c == '+') return 62;
  if (c == '/') return 63;
  return -1;
}

// ---------- messages we send ----------
// Push-to-talk: automatic speech detection is off, we say when speech starts and ends, so no silence is sent.
inline int liveSetup(char *out, size_t cap, const char *model, const char *system, const char *handle) {
  return snprintf(out, cap,
      "{\"setup\":{\"model\":\"models/%s\",\"generationConfig\":{\"responseModalities\":[\"AUDIO\"]},"
      "\"systemInstruction\":{\"parts\":[{\"text\":\"%s\"}]},"
      "\"realtimeInputConfig\":{\"automaticActivityDetection\":{\"disabled\":true}},"
      "\"inputAudioTranscription\":{},\"outputAudioTranscription\":{},"
      "\"contextWindowCompression\":{\"slidingWindow\":{}},"
      "\"sessionResumption\":{%s%s%s}}}",
      model, system, handle[0] ? "\"handle\":\"" : "", handle, handle[0] ? "\"" : "");
}
#define LIVE_ACTIVITY_START "{\"realtimeInput\":{\"activityStart\":{}}}"
#define LIVE_ACTIVITY_END   "{\"realtimeInput\":{\"activityEnd\":{}}}"
inline size_t liveAudio(char *out, const uint8_t *pcm, size_t n) {   // out needs about 4n/3 + 90
  size_t o = sprintf(out, "{\"realtimeInput\":{\"audio\":{\"data\":\"");
  o += b64Encode(pcm, n, out + o);
  o += sprintf(out + o, "\",\"mimeType\":\"audio/pcm;rate=16000\"}}}");
  return o;
}

// ---------- WebSocket: client frames are always masked ----------
inline size_t wsFrame(uint8_t *out, uint8_t opcode, const uint8_t *data, size_t n, const uint8_t mask[4]) {
  size_t o = 0;                                   // n must be below 65536
  out[o++] = 0x80 | opcode;
  if (n < 126) out[o++] = 0x80 | n;
  else { out[o++] = 0x80 | 126; out[o++] = n >> 8; out[o++] = n & 255; }
  for (int i = 0; i < 4; i++) out[o++] = mask[i];
  for (size_t i = 0; i < n; i++) out[o++] = data[i] ^ mask[i & 3];
  return o;
}

// ---------- reading replies ----------
struct LiveSink {
  virtual void audio(const uint8_t *pcm, size_t n) = 0;       // 24 kHz, 16-bit mono
  virtual void heard(const char *) {}
  virtual void said(const char *) {}
  virtual void setupComplete() {}
  virtual void turnComplete() {}
  virtual void goAway() {}
  virtual void handle(const char *) {}                        // used to resume the conversation after a reconnect
  virtual void ping(const uint8_t *, size_t) {}
  virtual void closed(int, const char *) {}
};

// Walks the JSON one character at a time and picks out the few values we need.
class LiveParser {
 public:
  explicit LiveParser(LiveSink &s) : sink(s) {}
  void reset() { inStr = esc = afterColon = isAudio = false; uSkip = 0; len = 0; key[0] = scope[0] = 0; nPcm = 0; bits = nBits = 0; }
  void feed(char c) {
    if (inStr) return inString(c);
    if (c == ' ' || c == '\n' || c == '\r' || c == '\t') return;
    if (c == ':') { afterColon = true; return; }
    if (c == '"') { inStr = true; len = 0; isAudio = afterColon && !strcmp(key, "data"); return; }
    if (afterColon) {
      if (c == 't' && !strcmp(key, "turnComplete")) sink.turnComplete();
      if (c == '{' && !strcmp(key, "setupComplete")) sink.setupComplete();
      if (c == '{' && !strcmp(key, "goAway")) sink.goAway();
    }
    afterColon = false;
  }

 private:
  LiveSink &sink;
  bool inStr = false, esc = false, afterColon = false, isAudio = false;
  int uSkip = 0;
  char str[1024];
  size_t len = 0;
  char key[40] = "", scope[24] = "";
  uint8_t pcm[1024];
  size_t nPcm = 0;
  uint32_t bits = 0;
  int nBits = 0;

  void put(char c) {
    if (isAudio) {
      int v = b64Value(c);
      if (v < 0) return;
      bits = bits << 6 | v;
      nBits += 6;
      if (nBits >= 8) {
        nBits -= 8;
        pcm[nPcm++] = bits >> nBits;
        if (nPcm == sizeof(pcm)) { sink.audio(pcm, nPcm); nPcm = 0; }
      }
    } else if (len + 1 < sizeof(str)) str[len++] = c;
  }
  void inString(char c) {
    if (uSkip) { uSkip--; return; }
    if (esc) {
      esc = false;
      if (c == 'u') { uSkip = 4; put('?'); }
      else put(c == 'n' || c == 't' || c == 'r' ? ' ' : c);
      return;
    }
    if (c == '\\') { esc = true; return; }
    if (c != '"') return put(c);
    inStr = false;
    str[len] = 0;
    if (isAudio) {
      if (nPcm) sink.audio(pcm, nPcm);
      nPcm = 0; bits = nBits = 0; isAudio = false;
    } else if (!afterColon) {                     // it was a key
      snprintf(key, sizeof(key), "%s", str);
      if (!strcmp(key, "inputTranscription") || !strcmp(key, "outputTranscription")) snprintf(scope, sizeof(scope), "%s", key);
    } else if (!strcmp(key, "text")) {
      if (!strcmp(scope, "inputTranscription")) sink.heard(str);
      else if (!strcmp(scope, "outputTranscription")) sink.said(str);
    } else if (!strcmp(key, "newHandle")) sink.handle(str);
    afterColon = false;
  }
};

// Takes the bytes of the connection in any sized pieces.
class WsReader {
 public:
  explicit WsReader(LiveSink &s) : sink(s), parser(s) {}
  void reset() { nHead = 0; left = 0; inPayload = false; parser.reset(); }
  void feed(const uint8_t *p, size_t n) {
    while (n) {
      if (!inPayload) {
        head[nHead++] = *p++;
        n--;
        if (nHead < 2) continue;
        int l = head[1] & 127;
        size_t need = l == 126 ? 4 : l == 127 ? 10 : 2;
        if (nHead < need) continue;
        left = l;
        if (need > 2) { left = 0; for (size_t i = 2; i < need; i++) left = left << 8 | head[i]; }
        opcode = head[0] & 15;
        if (opcode == 1 || opcode == 2) parser.reset();          // a new message
        nCtl = 0;
        nHead = 0;
        inPayload = true;
        if (!left) finish();
      } else {
        size_t take = left < n ? (size_t)left : n;
        for (size_t i = 0; i < take; i++) {
          if (opcode < 8) parser.feed((char)p[i]);
          else if (nCtl < sizeof(ctl) - 1) ctl[nCtl++] = p[i];
        }
        p += take; n -= take; left -= take;
        if (!left) finish();
      }
    }
  }

 private:
  LiveSink &sink;
  LiveParser parser;
  uint8_t head[10], ctl[126];
  size_t nHead = 0, nCtl = 0;
  uint64_t left = 0;
  uint8_t opcode = 0;
  bool inPayload = false;
  void finish() {
    inPayload = false;
    if (opcode == 9) sink.ping(ctl, nCtl);
    if (opcode == 8) {
      ctl[nCtl] = 0;
      sink.closed(nCtl >= 2 ? ctl[0] << 8 | ctl[1] : 0, nCtl >= 2 ? (const char *)ctl + 2 : "");
    }
  }
};
