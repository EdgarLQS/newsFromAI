"""Tests for TTS client with fake HTTP responses."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from news_from_ai.tts.client import TTSClient, TTSError


def _make_config(
    base_url: str = "https://api.siliconflow.cn/v1",
    model: str = "FunAudioLLM/CosyVoice2-0.5B",
    voice: str = "alex",
    timeout: int = 60,
    max_retries: int = 2,
) -> dict:
    return {
        "tts": {
            "enabled": True,
            "base_url": base_url,
            "model": model,
            "voice": voice,
            "timeout": timeout,
            "max_retries": max_retries,
        }
    }


def test_synthesize_returns_bytes() -> None:
    config = _make_config()
    client = TTSClient(config, api_key="test-key")

    mock_response = MagicMock()
    mock_response.content = b"fake-mp3-data"
    mock_response.raise_for_status = MagicMock()

    with patch("news_from_ai.tts.client.requests.post", return_value=mock_response):
        result = client.synthesize("测试文本")

    assert result == b"fake-mp3-data"
    mock_response.raise_for_status.assert_called_once()


def test_synthesize_sends_correct_request() -> None:
    config = _make_config()
    client = TTSClient(config, api_key="test-key")

    mock_response = MagicMock()
    mock_response.content = b"fake-mp3-data"
    mock_response.raise_for_status = MagicMock()

    with patch("news_from_ai.tts.client.requests.post", return_value=mock_response) as mock_post:
        client.synthesize("测试文本")

    mock_post.assert_called_once_with(
        "https://api.siliconflow.cn/v1/audio/speech",
        headers={
            "Authorization": "Bearer test-key",
            "Content-Type": "application/json",
        },
        json={
            "model": "FunAudioLLM/CosyVoice2-0.5B",
            "input": "测试文本",
            "voice": "alex",
            "response_format": "mp3",
            "speed": 1.0,
        },
        timeout=60,
    )


def test_synthesize_retries_on_timeout() -> None:
    config = _make_config(max_retries=2)
    client = TTSClient(config, api_key="test-key")

    import requests as req

    mock_response = MagicMock()
    mock_response.content = b"fake-mp3-data"
    mock_response.raise_for_status = MagicMock()

    # First call times out, second succeeds
    with patch(
        "news_from_ai.tts.client.requests.post",
        side_effect=[req.exceptions.Timeout("timeout"), mock_response],
    ):
        result = client.synthesize("测试文本")

    assert result == b"fake-mp3-data"


def test_synthesize_raises_after_all_retries_fail() -> None:
    config = _make_config(max_retries=2)
    client = TTSClient(config, api_key="test-key")

    import requests as req

    with patch(
        "news_from_ai.tts.client.requests.post",
        side_effect=req.exceptions.Timeout("timeout"),
    ):
        with pytest.raises(TTSError, match="Failed after .* retries"):
            client.synthesize("测试文本")


def test_synthesize_raises_on_http_error() -> None:
    config = _make_config(max_retries=1)
    client = TTSClient(config, api_key="test-key")

    import requests as req

    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = req.exceptions.HTTPError("401 Unauthorized")

    with patch("news_from_ai.tts.client.requests.post", return_value=mock_response):
        with pytest.raises(TTSError, match="401 Unauthorized"):
            client.synthesize("测试文本")


def test_synthesize_empty_text_raises() -> None:
    config = _make_config()
    client = TTSClient(config, api_key="test-key")

    with pytest.raises(TTSError, match="空文本"):
        client.synthesize("")
