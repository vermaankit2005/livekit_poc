# 🏠 Airbnb Voice Agent — local POC

Talk to an Airbnb-style booking assistant **in your browser**. You speak, it
understands, replies in a natural voice, and can **search, check availability,
book, and list bookings** against dummy in-memory data.

Everything runs **locally and for free** — no cloud, no telephony, no API keys
(except the local LiveKit dev key/secret).

---

## The pipeline

```
browser mic ─▶ Silero VAD ─▶ faster-whisper (STT) ─▶ Ollama / qwen2.5 (LLM + tools)
                                                              │
browser speaker ◀── Kokoro (TTS) ◀───────────────────────────┘
```

| Component      | What we use                              | Where it runs            |
| -------------- | ---------------------------------------- | ------------------------ |
| Orchestration  | LiveKit Agents 1.6 (`AgentSession`)      | Python (`agent.py`)      |
| VAD            | Silero VAD plugin                        | in-process               |
| STT            | faster-whisper (`base`, int8, CPU)       | in-process (`whisper_stt.py`) |
| LLM            | Ollama `qwen2.5:3b-instruct` (OpenAI API)| Ollama service           |
| TTS            | Kokoro via Kokoro-FastAPI                | Docker (`:8880`)         |
| Signaling/media| livekit-server `--dev`                   | Docker (`:7880`)         |
| Web client     | livekit-client + tiny token server       | Python (`server.py`)     |

---

## Project structure

```
livekit_demo/
├── agent.py            # the LiveKit voice agent (STT→LLM→TTS + the 4 tools)
├── whisper_stt.py      # custom local faster-whisper STT plugin
├── dummy_data.py       # 8 fake listings + booking store + 4 tool functions
├── server.py           # serves the web client + mints LiveKit tokens
├── web/index.html      # minimal browser voice client
├── docker-compose.yml  # livekit-server (dev) + Kokoro-FastAPI
├── run.py              # ONE-COMMAND launcher (sets up + starts everything)
├── run.bat             # double-click wrapper for run.py (Windows)
├── test_client.py      # headless end-to-end check (no mic/browser needed)
├── requirements.txt
├── .env                # local dev key/secret + ports (sane defaults)
├── README.md
└── TODO.md             # anything that needs YOU
```

---

## Where each piece comes from (plain language)

This app is made of several small pieces. They come from **3 places**:

1. **Docker** runs two of them:
   - **LiveKit server** — the "phone line" that connects your browser to the agent.
   - **Kokoro (TTS)** — turns the agent's text into a voice.
2. **Ollama** (a separate app on your computer, *not* Docker) runs:
   - **The LLM (qwen2.5)** — the brain that understands you and decides what to say.
3. **Python** (installed into a `.venv` folder) runs the rest:
   - **agent.py** — the conductor that glues everything together. It also loads,
     *inside its own process*, the **STT (Whisper)** that turns your speech into
     text and the **VAD (Silero)** that detects when you start/stop talking.
   - **server.py** — a tiny web server that hands the web page to your browser.

> The STT and VAD model files download automatically the first time you run the
> agent (and are then cached). Nothing here uses the cloud or needs an API key.

**So both run methods below depend on the same two things being installed and
running on your machine: Docker Desktop and Ollama.** Neither method works
without them.

---

## ✅ Install these first (required for BOTH methods)

| You need | Why | Check it works |
| -------- | --- | -------------- |
| **Docker Desktop** (running) | runs LiveKit + Kokoro TTS | `docker info` |
| **Ollama** (running)         | runs the LLM             | `ollama --version` |
| **Python 3.10+**             | runs the agent + server  | `python --version` |

> ⚠️ **Docker Desktop must be open/running and Ollama must be running** before you
> start — for *either* method below. If Docker isn't running you'll get
> "cannot connect to the Docker daemon"; if Ollama isn't running the agent can't
> reach the LLM.

---

## ▶️ Method A — one command (easiest)

```bash
python run.py
```
On Windows you can also **double-click `run.bat`**.

`run.py` does everything for you, and is safe to re-run. It will:
1. check Docker + Ollama + Python are installed and running,
2. download the LLM model into Ollama if it's missing,
3. create `.venv` and install the Python dependencies if needed,
4. start the Docker stack (LiveKit + Kokoro) and wait until it's healthy,
5. launch the agent and the web server,
6. open your browser at the app.

Then click **Connect & Talk**, allow the mic, and speak. Press **Ctrl+C** in the
terminal to stop the agent + web server (Docker keeps running; `docker compose
down` stops it).

> First run is slow — it downloads the LLM (~2 GB), the Docker images, and the
> Kokoro voice model. Later runs start in seconds.

---

## ▶️ Method B — step by step (to learn the pipeline)

Same result as Method A, just done by hand so you can see each part.
(Docker Desktop and Ollama still need to be running — see above.)

### 1. Download the LLM model (into Ollama)
```bash
ollama pull qwen2.5:3b-instruct
```

### 2. Install the Python dependencies
```bash
# from the project folder
python -m venv .venv
.venv\Scripts\activate           # Windows PowerShell/CMD
pip install -r requirements.txt
```
> The Whisper model (`base`, ~140 MB) auto-downloads the first time the agent
> transcribes — no manual download needed.

### 3. Start the Docker services (LiveKit + Kokoro)
Open **terminal 1** and leave it running:
```bash
docker compose up
```
Wait until Kokoro logs "Application startup complete". Check: `curl http://localhost:8880/health`.

### 4. Start the agent
Open **terminal 2**:
```bash
.venv\Scripts\activate
python agent.py dev
```
Wait for `registered worker`. (First run also loads Whisper + Silero into memory.)

### 5. Start the web server
Open **terminal 3**:
```bash
.venv\Scripts\activate
python server.py
```

### 6. Open the app
Go to **http://localhost:5000/** → **Connect & Talk** → allow the mic → speak.

---

## Talk to it — things you can say

- "I want a place in Barcelona."
- "Under 120 euros, one bedroom."
- "Is the sunny loft free from July 5th to July 9th?"
- "Book it, my name is Ankit."
- "What have I booked?"

You'll see a live transcript on the page and hear the replies.

> Tip: to check everything works *without* a mic or browser, run
> `.venv\Scripts\python.exe test_client.py` — it joins headlessly and confirms
> the agent connects and speaks.

---

## Quick health checks

```bash
ollama list                         # qwen2.5:3b-instruct present?
curl http://localhost:11434/v1/models   # Ollama OpenAI endpoint up?
curl http://localhost:8880/health       # Kokoro up?
curl http://localhost:7880              # LiveKit up (returns "OK")?
```

---

## Tuning / notes

- **Faster but rougher STT:** set `WHISPER_MODEL = "tiny"` in `agent.py`.
  **More accurate:** `"small"` (slower on CPU).
- **Different voice:** change `KOKORO_VOICE` in `agent.py` (e.g. `af_bella`,
  `am_michael`). Voice list: `curl http://localhost:8880/v1/audio/voices`.
- **Different LLM:** change `OLLAMA_MODEL` (e.g. `llama3.2:3b`). Must support
  tool calling.
- **All data is in-memory** (`dummy_data.py`). Restarting the agent resets
  bookings. Dates are within **2026** to match the sample availability.
- **GPU TTS:** swap the Kokoro image for `ghcr.io/remsky/kokoro-fastapi-gpu` in
  `docker-compose.yml`.
- **Offline note:** `web/index.html` loads the LiveKit browser SDK from a CDN on
  first load (then it's cached). Everything else — STT, LLM, TTS, signaling — is
  fully local. To go 100% offline, vendor `livekit-client.umd.min.js` into
  `web/` and point the `<script>` tag at it.

## Troubleshooting

- **Agent connects but never speaks** → check Terminal 1: is Kokoro healthy?
  Check Terminal 2 for an LLM/Ollama connection error.
- **"connection refused" to Ollama** → run `ollama serve` (or just `ollama run
  qwen2.5:3b-instruct` once) so the service is up.
- **No mic / no audio** → browsers only allow mic on `localhost` or HTTPS;
  `http://localhost:5000` is fine. Allow the mic permission prompt.
- **Whisper first response is slow** → it's downloading/loading the model once;
  later responses are fast.
