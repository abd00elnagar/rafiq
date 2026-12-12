// Frontend helper for the Rafiq Bridge. Works in any browser app (Vercel / GitHub Pages).
// BRIDGE_URL = the https://xxxx.trycloudflare.com URL printed by the launcher (run.bat / make run).
// API key: DON'T commit it. Ask for it at runtime (prompt/settings box) or use a short-lived env var
// on a throwaway deployment. Anyone who can read your frontend source can read the key.

export class RafiqBridge {
  constructor(baseUrl, apiKey) {
    this.base = baseUrl.replace(/\/$/, "");
    this.headers = { "X-API-Key": apiKey };
  }

  async _json(path, init) {
    const r = await fetch(this.base + path, init);
    if (!r.ok) throw new Error(`${path} -> ${r.status} ${await r.text()}`);
    return r;
  }

  /** Record from the mic. Returns {stop(): Promise<Blob>} */
  async startRecording() {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const rec = new MediaRecorder(stream); // webm/opus on Chrome, mp4 on Safari: server decodes both
    const chunks = [];
    rec.ondataavailable = (e) => chunks.push(e.data);
    rec.start();
    return {
      stop: () => new Promise((res) => {
        rec.onstop = () => { stream.getTracks().forEach((t) => t.stop()); res(new Blob(chunks, { type: rec.mimeType })); };
        rec.stop();
      }),
    };
  }

  /** Speech -> text. model: "whisper" (fast) | "whisper-turbo" (more accurate, slower). language: ar|en|auto */
  async transcribe(blob, { model = "whisper", language = "ar" } = {}) {
    const fd = new FormData();
    fd.append("audio", blob, "recording.webm");
    fd.append("model", model);
    fd.append("language", language);
    return (await this._json("/transcribe", { method: "POST", headers: this.headers, body: fd })).json();
    // -> { model, text, language, audio_seconds, latency_ms }
  }

  /** Text -> reply text (Gemini via OpenRouter, key stays on your PC). */
  async chat(text, lang = "ar") {
    return (await this._json("/chat", {
      method: "POST",
      headers: { ...this.headers, "Content-Type": "application/json" },
      body: JSON.stringify({ text, lang }),
    })).json(); // -> { model, text, latency_ms }
  }

  /** Text -> speech; plays it. */
  async speak(text, lang = "ar") {
    const r = await this._json("/tts", {
      method: "POST",
      headers: { ...this.headers, "Content-Type": "application/json" },
      body: JSON.stringify({ text, lang }),
    });
    const url = URL.createObjectURL(await r.blob());
    await new Audio(url).play();
  }
}

// ---- usage ----
// const bridge = new RafiqBridge("https://xxxx.trycloudflare.com", userEnteredKey);
// const rec = await bridge.startRecording();
// ...later:  const blob = await rec.stop();
// const { text } = await bridge.transcribe(blob, { language: "ar" });
// const reply = await bridge.chat(text, "ar");
// await bridge.speak(reply.text, "ar");
