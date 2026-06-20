# Running on a DGX Spark (or any strong NVIDIA GPU machine)

The default setup uses small models so it runs on a normal laptop CPU. A DGX
Spark has a powerful GPU and 128 GB of memory, so you can run **much bigger,
smarter models** and everything runs **faster**.

This file shows the few small changes to make. You don't need to understand the
code — just change the values shown.

> First, get the normal app working by following the main `README.md`
> (install Docker + Ollama, then `python run.py`). Then come back here to upgrade.

---

## 1. Use a bigger, smarter brain (the LLM)

This is the most important upgrade and gives the biggest jump in quality.

**Pick one model:**

| Choice | Model name | Notes |
| ------ | ---------- | ----- |
| **Recommended** (smart + fast enough for voice) | `qwen2.5:32b-instruct` | Best balance |
| **Maximum quality** (a little slower to reply)  | `llama3.3:70b`         | Smartest, fits easily in 128 GB |

For talking back and forth, start with **`qwen2.5:32b-instruct`**.

**Where to change it — 2 places (they must match):**

**a) In `agent.py`**, find this line near the top:
```python
OLLAMA_MODEL = "qwen2.5:3b-instruct"          # supports tool calling
```
Change it to:
```python
OLLAMA_MODEL = "qwen2.5:32b-instruct"
```

**b) In `run.py`**, find this line near the top:
```python
OLLAMA_MODEL = "qwen2.5:3b-instruct"
```
Change it to the same:
```python
OLLAMA_MODEL = "qwen2.5:32b-instruct"
```

That's all. The next time you run `python run.py`, it downloads the new model
automatically. (Or download it once by hand: `ollama pull qwen2.5:32b-instruct`.)

> The LLM uses the GPU automatically through Ollama — nothing else to set up.

---

## 2. (Optional) Better hearing — bigger speech-to-text model on GPU

This makes the app understand your speech more accurately and faster.

**In `agent.py`:**

**a)** Find this line:
```python
WHISPER_MODEL = "base"                        # base ~= good speed/accuracy on CPU
```
Change it to the best model:
```python
WHISPER_MODEL = "large-v3"
```

**b)** Find this line (inside the agent setup):
```python
        stt=WhisperSTT(model=WHISPER_MODEL, language="en"),
```
Change it to use the GPU:
```python
        stt=WhisperSTT(model=WHISPER_MODEL, language="en", device="cuda", compute_type="float16"),
```

---

## 3. (Optional) Faster voice — run the TTS on GPU

This makes the spoken replies generate faster.

**In `docker-compose.yml`**, find this line:
```yaml
    image: ghcr.io/remsky/kokoro-fastapi-cpu:latest
```
Change `cpu` to `gpu`:
```yaml
    image: ghcr.io/remsky/kokoro-fastapi-gpu:latest
```

> For Docker to use the GPU, the machine needs the **NVIDIA Container Toolkit**
> installed (DGX Spark systems normally have this already).

---

## 4. Run it

After making the changes, run it exactly like before:
```bash
python run.py
```
The first run downloads the bigger models (this takes a while — the LLM is
several GB). After that it starts quickly.

---

## Quick summary of what changed

| Part | Before (laptop) | After (DGX Spark) |
| ---- | --------------- | ----------------- |
| Brain (LLM)        | `qwen2.5:3b-instruct` | `qwen2.5:32b-instruct` (or `llama3.3:70b`) |
| Hearing (STT)      | `base` on CPU         | `large-v3` on GPU |
| Voice (TTS)        | Kokoro on CPU         | Kokoro on GPU |

Result: smarter answers, more accurate transcription, and faster responses —
all still running locally and free, no cloud or API keys.
