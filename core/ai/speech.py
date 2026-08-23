"""Voice-note transcription via Groq's OpenAI-compatible audio API."""
import logging

from core.ai.providers import get_client, providers

logger = logging.getLogger(__name__)

STT_MODEL = "whisper-large-v3"


class TranscribeError(RuntimeError):
    """Raised when voice can't be transcribed (no key, provider failure)."""


async def transcribe(audio_path: str) -> str:
    groq = next((p for p in providers() if p["name"] == "groq"), None)
    if groq is None:
        raise TranscribeError("no Groq API key configured")
    client = get_client(groq)
    try:
        with open(audio_path, "rb") as audio_file:
            res = await client.audio.transcriptions.create(
                model=STT_MODEL,
                file=(audio_path.split("/")[-1], audio_file, "audio/ogg"),
            )
        return (res.text or "").strip()
    except Exception as exc:
        logger.warning("Transcription failed: %s", exc)
        raise TranscribeError("transcription failed") from exc
