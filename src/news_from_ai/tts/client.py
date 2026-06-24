"""TTS client: wraps SiliconFlow TTS API (OpenAI-compatible /v1/audio/speech)."""

from __future__ import annotations

from typing import Any

import requests


class TTSError(Exception):
    """Raised when TTS synthesis fails."""


class TTSClient:
    """Simple TTS client for SiliconFlow CosyVoice2."""

    def __init__(self, config: dict[str, Any], api_key: str) -> None:
        tts_config = config.get("tts", {})
        self._base_url = tts_config.get("base_url", "https://api.siliconflow.cn/v1")
        self._model = tts_config.get("model", "FunAudioLLM/CosyVoice2-0.5B")
        self._voice = tts_config.get("voice", "alex")
        self._timeout = tts_config.get("timeout", 60)
        self._max_retries = tts_config.get("max_retries", 2)
        self._api_key = api_key

    def synthesize(self, text: str) -> bytes:
        """Synthesize text to MP3 audio bytes.

        Args:
            text: Text to synthesize (must be non-empty).

        Returns:
            MP3 audio data as bytes.

        Raises:
            TTSError: If synthesis fails after all retries.
        """
        if not text or not text.strip():
            raise TTSError("空文本，无法进行语音合成")

        url = f"{self._base_url}/audio/speech"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "input": text,
            "voice": self._voice,
            "response_format": "mp3",
            "speed": 1.0,
        }

        last_error: Exception | None = None
        for _attempt in range(self._max_retries + 1):
            try:
                response = requests.post(
                    url, headers=headers, json=payload, timeout=self._timeout
                )
                response.raise_for_status()
                return response.content
            except requests.exceptions.Timeout as exc:
                last_error = exc
                continue
            except requests.exceptions.HTTPError as exc:
                # Don't retry HTTP errors (auth, quota, etc.)
                raise TTSError(str(exc)) from exc
            except requests.exceptions.RequestException as exc:
                last_error = exc
                continue

        raise TTSError(
            f"Failed after {self._max_retries} retries: {last_error}"
        ) from last_error
