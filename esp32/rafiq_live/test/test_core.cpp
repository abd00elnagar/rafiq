// Compile and run the sketch's protocol code on a PC.
//   g++ -std=c++11 -O2 -o test_core test_core.cpp
//   test_core replies.bin reply.pcm      (replies.bin comes from: python bridge/rafiq_sim.py --file x --dump replies.bin)
#include <assert.h>
#include <stdlib.h>
#include <string>
#include <vector>
#include "../live_core.h"

struct Collect : LiveSink {
  std::vector<uint8_t> pcm;
  std::string in, out, resume;
  int setups = 0, turns = 0, pings = 0, code = 0;
  void audio(const uint8_t *p, size_t n) override { pcm.insert(pcm.end(), p, p + n); }
  void heard(const char *t) override { in += t; }
  void said(const char *t) override { out += t; }
  void setupComplete() override { setups++; }
  void turnComplete() override { turns++; }
  void handle(const char *h) override { resume = h; }
  void ping(const uint8_t *, size_t) override { pings++; }
  void closed(int c, const char *) override { code = c; }
};

static void frame(std::vector<uint8_t> &s, uint8_t op, const std::string &d, bool fin = true) {   // server frames: unmasked
  s.push_back((fin ? 0x80 : 0) | op);
  if (d.size() < 126) s.push_back(d.size());
  else if (d.size() < 65536) { s.push_back(126); s.push_back(d.size() >> 8); s.push_back(d.size() & 255); }
  else { s.push_back(127); for (int i = 7; i >= 0; i--) s.push_back((uint64_t)d.size() >> (8 * i) & 255); }
  s.insert(s.end(), d.begin(), d.end());
}

static void feedInPieces(WsReader &r, const std::vector<uint8_t> &s) {
  for (size_t i = 0; i < s.size();) {
    size_t n = 1 + rand() % 700;
    if (n > s.size() - i) n = s.size() - i;
    r.feed(s.data() + i, n);
    i += n;
  }
}

int main(int argc, char **argv) {
  // 1. built-in cases
  {
    std::vector<uint8_t> raw(100000);
    for (size_t i = 0; i < raw.size(); i++) raw[i] = rand();
    std::vector<char> b64(raw.size() * 2);
    b64Encode(raw.data(), raw.size(), b64.data());
    Collect c;
    WsReader r(c);
    std::vector<uint8_t> s;
    frame(s, 2, "{\n  \"setupComplete\": {}\n}");
    frame(s, 9, "hi");
    std::string audio = std::string("{\"serverContent\":{\"modelTurn\":{\"parts\":[{\"inlineData\":{\"mimeType\":\"audio/pcm\",\"data\":\"")
                        + b64.data() + "\"}}]}}}";
    frame(s, 1, audio.substr(0, 70000), false);                    // one message in two frames, over 64 KB
    frame(s, 0, audio.substr(70000));
    frame(s, 1, "{\"serverContent\":{\"inputTranscription\":{\"text\":\"say \\\"hi\\\"\"},\"outputTranscription\":{\"text\":\"hi\"}}}");
    frame(s, 1, "{\"sessionResumptionUpdate\":{\"newHandle\":\"abc123\",\"resumable\":true}}");
    frame(s, 1, "{\"serverContent\":{\"turnComplete\":true}}");
    frame(s, 8, std::string("\x03\xe8") + "bye");
    feedInPieces(r, s);
    assert(c.setups == 1 && c.turns == 1 && c.pings == 1 && c.code == 1000);
    assert(c.pcm == raw && c.in == "say \"hi\"" && c.out == "hi" && c.resume == "abc123");

    uint8_t mask[4] = {1, 2, 3, 4}, f[600], data[300] = {9, 8, 7};
    size_t n = wsFrame(f, 1, data, sizeof(data), mask);
    assert(n == 308 && f[0] == 0x81 && f[1] == 0xFE && f[2] == 1 && f[3] == 44 && (f[8] ^ 1) == 9 && (f[10] ^ 3) == 7);
    char msg[200];
    liveAudio(msg, (const uint8_t *)"abcd", 4);
    assert(!strcmp(msg, "{\"realtimeInput\":{\"audio\":{\"data\":\"YWJjZA==\",\"mimeType\":\"audio/pcm;rate=16000\"}}}"));
    char setup[900];
    assert(liveSetup(setup, sizeof(setup), "m", "s", "h1") < (int)sizeof(setup) && strstr(setup, "{\"handle\":\"h1\"}}}"));
    puts("built-in cases: PASS");
  }
  // 2. messages recorded from Google
  if (argc > 2) {
    FILE *in = fopen(argv[1], "rb");
    assert(in);
    std::vector<uint8_t> s;
    uint32_t len;
    int messages = 0;
    while (fread(&len, 4, 1, in) == 1) {
      std::string m(len, 0);
      assert(fread(&m[0], 1, len, in) == len);
      frame(s, 2, m);
      messages++;
    }
    fclose(in);
    Collect c;
    WsReader r(c);
    feedInPieces(r, s);
    FILE *out = fopen(argv[2], "wb");
    fwrite(c.pcm.data(), 1, c.pcm.size(), out);
    fclose(out);
    printf("recorded: %d messages, %u audio bytes, setup=%d turn=%d handle=%s\nheard: %s\nsaid: %s\n", messages,
           (unsigned)c.pcm.size(), c.setups, c.turns, c.resume.empty() ? "no" : "yes", c.in.c_str(), c.out.c_str());
  }
  return 0;
}
