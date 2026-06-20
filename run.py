"""
run.py  —  one-command launcher for the Airbnb Voice Agent POC.

    python run.py

It does ALL of this for you, idempotently (safe to re-run):
  1. Checks prerequisites (Python, Docker, Ollama are installed + running).
  2. Pulls the Ollama LLM model if it's missing.
  3. Creates the .venv and installs requirements.txt if not already done.
  4. Starts the Docker stack (livekit-server + Kokoro TTS) and waits until healthy.
  5. Launches the agent worker and the web/token server.
  6. Opens your browser at the client.
  7. Keeps everything running until you press Ctrl+C, then cleans up.

Nothing here needs API keys or the cloud. First run is slow (model + image
downloads); later runs are fast.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

# --- config (keep in sync with agent.py) -----------------------------------
OLLAMA_MODEL = "qwen2.5:3b-instruct"
PROJECT = Path(__file__).resolve().parent
VENV = PROJECT / ".venv"
LOGS = PROJECT / "logs"
IS_WIN = platform.system() == "Windows"
VENV_PY = VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")

CLIENT_URL = "http://localhost:5000/"
KOKORO_HEALTH = "http://localhost:8880/health"
LIVEKIT_URL = "http://localhost:7880"

procs: list[subprocess.Popen] = []


# --- tiny helpers ----------------------------------------------------------
def say(msg: str) -> None:
    print(f"\n\033[1;36m▶ {msg}\033[0m" if not IS_WIN else f"\n>> {msg}")


def ok(msg: str) -> None:
    print(f"  [ok] {msg}")


def die(msg: str) -> None:
    print(f"\n  [ERROR] {msg}\n")
    sys.exit(1)


def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=PROJECT, **kw)


def http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def wait_until(label: str, check, timeout: int = 180) -> None:
    print(f"  waiting for {label} ", end="", flush=True)
    start = time.time()
    while time.time() - start < timeout:
        if check():
            print(" ok")
            return
        print(".", end="", flush=True)
        time.sleep(2)
    print()
    die(f"timed out waiting for {label}")


# --- steps -----------------------------------------------------------------
def check_prereqs() -> None:
    say("Checking prerequisites")
    if sys.version_info < (3, 10):
        die(f"Python 3.10+ required (you have {platform.python_version()}).")
    ok(f"Python {platform.python_version()}")

    if not have("docker"):
        die("Docker not found. Install Docker Desktop and start it.")
    if run(["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
        die("Docker is installed but the daemon isn't running. Start Docker Desktop.")
    ok("Docker is running")

    if not have("ollama"):
        die("Ollama not found. Install it from https://ollama.com and start it.")
    if run(["ollama", "list"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
        die("Ollama is installed but not responding. Run 'ollama serve' (or open the app).")
    ok("Ollama is running")


def ensure_model() -> None:
    say(f"Ensuring Ollama model '{OLLAMA_MODEL}'")
    res = run(["ollama", "list"], capture_output=True, text=True)
    if OLLAMA_MODEL.split(":")[0] in res.stdout and OLLAMA_MODEL in res.stdout:
        ok("model already present")
        return
    print(f"  pulling {OLLAMA_MODEL} (this can take a few minutes the first time)...")
    if run(["ollama", "pull", OLLAMA_MODEL]).returncode != 0:
        die(f"failed to pull {OLLAMA_MODEL}")
    ok("model pulled")


def ensure_venv() -> None:
    say("Ensuring Python virtual environment + dependencies")
    if not VENV_PY.exists():
        print("  creating .venv ...")
        if run([sys.executable, "-m", "venv", str(VENV)]).returncode != 0:
            die("failed to create .venv")
    # Is everything already installed? Cheap import check.
    probe = run(
        [str(VENV_PY), "-c", "import livekit.agents, faster_whisper, livekit.api"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if probe.returncode == 0:
        ok("dependencies already installed")
        return
    print("  installing requirements.txt (first time only, a few minutes)...")
    run([str(VENV_PY), "-m", "pip", "install", "--upgrade", "pip"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if run([str(VENV_PY), "-m", "pip", "install", "-r", "requirements.txt"]).returncode != 0:
        die("pip install failed")
    ok("dependencies installed")


def start_docker() -> None:
    say("Starting Docker stack (LiveKit + Kokoro TTS)")
    print("  docker compose up -d (first run pulls images + downloads the voice model)...")
    if run(["docker", "compose", "up", "-d"]).returncode != 0:
        die("docker compose up failed")
    wait_until("LiveKit server", lambda: http_ok(LIVEKIT_URL), timeout=120)
    wait_until("Kokoro TTS", lambda: http_ok(KOKORO_HEALTH), timeout=300)
    ok("infra healthy")


def start_python_services() -> None:
    LOGS.mkdir(exist_ok=True)
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}

    say("Starting the agent worker")
    agent_log = LOGS / "agent.log"
    with open(agent_log, "w") as f:
        procs.append(subprocess.Popen([str(VENV_PY), "agent.py", "dev"],
                                      cwd=PROJECT, stdout=f, stderr=subprocess.STDOUT, env=env))

    def agent_ready() -> bool:
        try:
            return "registered worker" in agent_log.read_text(errors="ignore")
        except Exception:
            return False

    wait_until("agent worker to register", agent_ready, timeout=120)
    ok(f"agent worker up (logs: {agent_log})")

    say("Starting the web / token server")
    server_log = LOGS / "server.log"
    with open(server_log, "w") as f:
        procs.append(subprocess.Popen([str(VENV_PY), "server.py"],
                                      cwd=PROJECT, stdout=f, stderr=subprocess.STDOUT, env=env))
    wait_until("web server", lambda: http_ok(CLIENT_URL), timeout=30)
    ok(f"web server up (logs: {server_log})")


def cleanup() -> None:
    say("Shutting down")
    for p in procs:
        try:
            p.terminate()
        except Exception:
            pass
    for p in procs:
        try:
            p.wait(timeout=8)
        except Exception:
            p.kill()
    ok("stopped agent + web server")
    print("  (Docker infra left running — stop it with: docker compose down)")


def main() -> None:
    print("=" * 64)
    print("  Airbnb Voice Agent - one-command launcher")
    print("=" * 64)
    check_prereqs()
    ensure_model()
    ensure_venv()
    start_docker()
    start_python_services()

    say("READY")
    print(f"  Opening {CLIENT_URL}")
    print("  Click 'Connect & Talk', allow the microphone, and speak.")
    print("  Press Ctrl+C here to stop the agent + web server.\n")
    try:
        webbrowser.open(CLIENT_URL)
    except Exception:
        pass

    try:
        while True:
            time.sleep(1)
            # If a service dies unexpectedly, surface it.
            for p in procs:
                if p.poll() is not None:
                    print("\n  [WARN] a service exited; check the logs/ folder.")
                    raise KeyboardInterrupt
    except KeyboardInterrupt:
        cleanup()


if __name__ == "__main__":
    main()
