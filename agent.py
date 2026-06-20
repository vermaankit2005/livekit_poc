"""
agent.py
========
The LiveKit voice agent. This wires the whole pipeline together:

    microphone  ->  Silero VAD  ->  faster-whisper (STT)
                 ->  Ollama / qwen2.5 (LLM, with our 4 booking tools)
                 ->  Kokoro (TTS)  ->  speaker

The LLM is local (Ollama, OpenAI-compatible endpoint). The 4 booking tools are
defined here as `@function_tool` methods on the Agent; the LLM decides when to
call them during the conversation, and we read the results back as speech.

Run it as a LiveKit *worker*:

    python agent.py dev

The worker connects to the local livekit-server, and whenever a browser joins a
room it automatically dispatches this agent into that room.
"""

from __future__ import annotations

import logging

from dotenv import load_dotenv

from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    JobProcess,
    RunContext,
    WorkerOptions,
    cli,
    function_tool,
)
from livekit.plugins import openai, silero

import dummy_data
from whisper_stt import WhisperSTT

load_dotenv()
logger = logging.getLogger("airbnb-agent")

# ---------------------------------------------------------------------------
# Config (sane local defaults; override via .env if you like)
# ---------------------------------------------------------------------------
OLLAMA_BASE_URL = "http://localhost:11434/v1"
OLLAMA_MODEL = "qwen2.5:3b-instruct"          # supports tool calling
KOKORO_BASE_URL = "http://localhost:8880/v1"  # Kokoro-FastAPI (Docker)
KOKORO_VOICE = "af_heart"                     # a pleasant default voice
WHISPER_MODEL = "base"                        # base ~= good speed/accuracy on CPU


# ---------------------------------------------------------------------------
# The agent + its function tools
# ---------------------------------------------------------------------------
class AirbnbAgent(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions=(
                "You are a friendly Airbnb booking assistant talking to the user by VOICE. "
                "Keep every reply short, warm and natural — one or two sentences, no long lists. "
                "Your job: help the user find and book a place to stay.\n\n"
                "Flow:\n"
                "1. Greet, then find out the city, the dates, and the budget.\n"
                "2. Use search_listings to find options. Read back at most 2-3 options "
                "conversationally (title, price per night, bedrooms, rating) — never dump raw data.\n"
                "3. When they pick one, use check_availability for their dates.\n"
                "4. ALWAYS confirm the listing, dates and guest name out loud BEFORE booking.\n"
                "5. Only after they say yes, call create_booking and read back the confirmation code "
                "clearly, character by character.\n"
                "6. Use list_my_bookings if they ask what they've booked.\n\n"
                "Dates are ISO format YYYY-MM-DD. Today's year is 2026; if the user gives a vague date, "
                "ask a short clarifying question. Spell confirmation codes out so they're easy to hear. "
                "Never invent listings or prices — only use what the tools return."
            )
        )

    # --- Tool 1 --------------------------------------------------------------
    @function_tool
    async def search_listings(
        self,
        context: RunContext,
        city: str,
        max_price: int | None = None,
        bedrooms: int | None = None,
    ) -> dict:
        """Search available listings in a city.

        Args:
            city: The city to search in, e.g. "Barcelona".
            max_price: Optional max price per night in EUR.
            bedrooms: Optional minimum number of bedrooms.
        """
        results = dummy_data.search_listings(city, max_price, bedrooms)
        logger.info("search_listings(%s) -> %d hits", city, len(results))
        return {"count": len(results), "listings": results}

    # --- Tool 2 --------------------------------------------------------------
    @function_tool
    async def check_availability(
        self,
        context: RunContext,
        listing_id: str,
        check_in: str,
        check_out: str,
    ) -> dict:
        """Check whether a listing is free for the given dates.

        Args:
            listing_id: The listing id, e.g. "lst_001".
            check_in: Check-in date, YYYY-MM-DD.
            check_out: Check-out date, YYYY-MM-DD.
        """
        return dummy_data.check_availability(listing_id, check_in, check_out)

    # --- Tool 3 --------------------------------------------------------------
    @function_tool
    async def create_booking(
        self,
        context: RunContext,
        listing_id: str,
        check_in: str,
        check_out: str,
        guest_name: str,
    ) -> dict:
        """Book a listing for the given dates. Only call after the user confirms.

        Args:
            listing_id: The listing id, e.g. "lst_001".
            check_in: Check-in date, YYYY-MM-DD.
            check_out: Check-out date, YYYY-MM-DD.
            guest_name: The guest's name for the reservation.
        """
        result = dummy_data.create_booking(listing_id, check_in, check_out, guest_name)
        logger.info("create_booking -> %s", result.get("confirmation_code", "FAILED"))
        return result

    # --- Tool 4 --------------------------------------------------------------
    @function_tool
    async def list_my_bookings(self, context: RunContext, guest_name: str) -> dict:
        """List all bookings made by a guest.

        Args:
            guest_name: The guest's name to look up.
        """
        bookings = dummy_data.list_my_bookings(guest_name)
        return {"count": len(bookings), "bookings": bookings}


# ---------------------------------------------------------------------------
# Worker wiring
# ---------------------------------------------------------------------------
def prewarm(proc: JobProcess) -> None:
    # Load the Silero VAD once per worker process (it's reused across jobs).
    proc.userdata["vad"] = silero.VAD.load()


async def entrypoint(ctx: JobContext) -> None:
    # Connect this worker to the room it was dispatched to.
    await ctx.connect()

    session = AgentSession(
        # VAD: detects start/stop of speech so non-streaming Whisper knows the
        # boundaries of each utterance.
        vad=ctx.proc.userdata["vad"],
        # STT: our local faster-whisper wrapper.
        stt=WhisperSTT(model=WHISPER_MODEL, language="en"),
        # LLM: local Ollama via the OpenAI-compatible plugin. NO cloud.
        llm=openai.LLM.with_ollama(model=OLLAMA_MODEL, base_url=OLLAMA_BASE_URL),
        # TTS: Kokoro running in Docker, spoken to via the OpenAI TTS plugin.
        # IMPORTANT: model MUST be "tts-1" (or "tts-1-hd"). The openai plugin
        # switches response handling by model name: tts-1 -> raw audio bytes,
        # any other name -> OpenAI's SSE event stream. Kokoro-FastAPI returns
        # raw audio, not SSE, so a non-tts-1 name yields zero audio frames.
        # Kokoro ignores the model name itself and always uses kokoro-82M.
        # response_format="pcm" -> raw 24 kHz mono PCM, which the emitter expects.
        tts=openai.TTS(
            model="tts-1",
            voice=KOKORO_VOICE,
            response_format="pcm",
            base_url=KOKORO_BASE_URL,
            api_key="not-needed",  # Kokoro-FastAPI ignores the key, but the SDK wants one
        ),
    )

    await session.start(agent=AirbnbAgent(), room=ctx.room)

    # Speak first so the user knows the agent is live.
    await session.generate_reply(
        instructions="Greet the user warmly in one short sentence and ask which city "
        "they'd like to stay in."
    )


if __name__ == "__main__":
    # num_idle_processes=1 keeps one job process warmed up. In dev mode the
    # default is 0, which means the very first connection (and any reconnection
    # while a previous session is still tearing down) can be briefly declined
    # with "no servers available". Keeping a warm spare makes dispatch instant
    # and reconnects reliable for this single-user POC.
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            prewarm_fnc=prewarm,
            num_idle_processes=1,
        )
    )
