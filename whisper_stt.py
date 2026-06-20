"""
whisper_stt.py
==============
A *custom* LiveKit STT plugin that runs faster-whisper locally, in-process.

Why custom?  LiveKit ships plugins for cloud STT (Deepgram, OpenAI, ...) but not
for a local faster-whisper model, so we implement the small STT interface
ourselves.

How it fits the pipeline:
  - Whisper is NOT a streaming model: it transcribes a finished chunk of audio.
  - So we declare `streaming=False`. The AgentSession then uses the Silero VAD
    you pass to it to detect when the user *stops* talking, buffers that speech
    segment, and calls our `_recognize_impl()` once per utterance.
  - We hand the buffered audio (as WAV bytes) to faster-whisper. faster-whisper
    decodes + resamples to 16 kHz internally (via PyAV), so we don't resample.
  - Transcription is CPU-bound, so we run it in a thread executor to avoid
    blocking the asyncio event loop.
"""

from __future__ import annotations

import asyncio
import io

from livekit import rtc
from livekit.agents import (
    APIConnectOptions,
    stt,
)
from livekit.agents.stt import SpeechEventType, STTCapabilities
from livekit.agents.types import NOT_GIVEN, NotGivenOr
from livekit.agents.utils import AudioBuffer

from faster_whisper import WhisperModel


class WhisperSTT(stt.STT):
    def __init__(
        self,
        *,
        model: str = "base",          # tiny / base / small / medium ...
        language: str = "en",
        device: str = "cpu",          # "cpu" or "cuda"
        compute_type: str = "int8",   # int8 is fast + light on CPU
        beam_size: int = 1,           # 1 = greedy = fastest (fine for a POC)
    ) -> None:
        # Non-streaming: the session will segment speech for us using the VAD.
        super().__init__(
            capabilities=STTCapabilities(streaming=False, interim_results=False)
        )
        self._language = language
        self._beam_size = beam_size
        # Loading the model downloads weights from HuggingFace on first run,
        # then caches them under ~/.cache/huggingface.
        self._model = WhisperModel(model, device=device, compute_type=compute_type)

    def _transcribe_sync(self, wav_bytes: bytes) -> str:
        """Blocking call -> runs in a thread executor."""
        segments, _info = self._model.transcribe(
            io.BytesIO(wav_bytes),
            language=self._language,
            beam_size=self._beam_size,
            vad_filter=False,  # the LiveKit Silero VAD already gated this audio
        )
        return " ".join(seg.text.strip() for seg in segments).strip()

    async def _recognize_impl(
        self,
        buffer: AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions,
    ) -> stt.SpeechEvent:
        # Combine the buffered audio frames into a single WAV byte blob.
        wav_bytes = rtc.combine_audio_frames(buffer).to_wav_bytes()

        # faster-whisper is CPU bound -> keep the event loop responsive.
        text = await asyncio.get_running_loop().run_in_executor(
            None, self._transcribe_sync, wav_bytes
        )

        return stt.SpeechEvent(
            type=SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[stt.SpeechData(text=text, language=self._language)],
        )
