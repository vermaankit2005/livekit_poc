# TODO — things for YOU to check (Ankit)

POC is built AND end-to-end verified. **Everything is already running** — you can
talk to it right now.

## 🩹 Bugs found & fixed during live testing (all verified)
1. **"could not establish pc connection"** → LiveKit in Docker advertised its
   container IP for WebRTC. Fixed with `--node-ip 127.0.0.1` in docker-compose.yml.
2. **Connected but no voice reply** → the `openai.TTS` plugin parsed Kokoro's raw
   audio as an OpenAI SSE event stream (chosen by model name) → 0 frames. Fixed
   by using `model="tts-1"` + `response_format="pcm"` in agent.py.
3. **No transcript / agent not in room** → (a) LiveKit auto-dispatches an agent
   only when a room is first created; reusing one room name on reconnect skipped
   dispatch. Fixed: unique room per browser session (server.py). (b) The worker
   process had wedged after the churn; a clean restart fixed it.

Verified headlessly via `test_client.py`: agent dispatches, joins, greets, and
streams 599 audio frames back. End-to-end pipeline confirmed working.

## 🎤 Test it RIGHT NOW (services already started for you)
1. Open **http://localhost:5000/** in your browser.
2. Click **Connect & Talk**, **allow the microphone** when prompted (only you can
   grant this).
3. Speak: *"I want a place in Barcelona under 120 euros, one bedroom."*

That's it. (If you reboot / close terminals, see README "Run it" to restart.)

## ✅ Verified by the build (all green)
- [x] All source files written; project structure in place.
- [x] `qwen2.5:3b-instruct` in Ollama **+ tool-calling tested live** (it correctly
      called `search_listings` with city/price/bedrooms).
- [x] Docker images pulled; `docker compose up -d` → **livekit + kokoro both Up**.
- [x] LiveKit reachable (`:7880` HTTP 200).
- [x] Kokoro TTS **generated real audio** (24 kHz WAV) — voice `af_heart`.
- [x] Whisper `base` model **pre-downloaded** (first reply won't lag on download).
- [x] Python deps installed into `.venv`.
- [x] Custom faster-whisper STT matches the LiveKit 1.6.2 STT API (import + signature checked).
- [x] Agent worker **registered** with livekit-server (auto-dispatch).
- [x] Token server serves the client + mints valid tokens (grants verified).
- [x] dummy_data tools sanity-tested (search/availability/book/list + double-book guard).

## ⚠️ The ONE thing I couldn't do
- [ ] **Actually speak into a mic** — that needs your physical microphone +
      browser permission. Everything *up to* that point is verified working.

## 🔧 If something's off
- If TTS is silent: `curl http://localhost:8880/health` and check `docker compose`
  logs for the `kokoro` service.
- If the agent errors on the LLM: confirm Ollama is serving
  (`curl http://localhost:11434/v1/models`).
- Knobs to tweak (model size, voice, LLM) are documented in README "Tuning".

## 💡 Optional nice-to-haves (not done — out of POC scope)
- [ ] Vendor `livekit-client.umd.min.js` locally for 100% offline web client.
- [ ] Turn-detector plugin for smarter end-of-turn (needs extra model download).
- [ ] Persist bookings to a JSON file instead of in-memory.
