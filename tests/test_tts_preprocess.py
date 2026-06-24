"""Tests for TTS text preprocessing."""

from __future__ import annotations

from news_from_ai.tts.preprocess import preprocess_for_tts


def test_removes_http_urls() -> None:
    text = "更多信息请访问 http://example.com 了解详情"
    result = preprocess_for_tts(text)
    assert "http://example.com" not in result
    assert "链接已省略" in result


def test_removes_https_urls() -> None:
    text = "详情见 https://example.com/path?q=1 页面"
    result = preprocess_for_tts(text)
    assert "https://example.com" not in result
    assert "链接已省略" in result


def test_collapses_whitespace() -> None:
    text = "多个    空格   测试"
    result = preprocess_for_tts(text)
    assert "   " not in result
    assert "多个 空格 测试" == result


def test_strips_leading_trailing_whitespace() -> None:
    text = "  首尾空白  "
    result = preprocess_for_tts(text)
    assert result == "首尾空白"


def test_removes_markdown_bold() -> None:
    text = "这是 **重要** 内容"
    result = preprocess_for_tts(text)
    assert "**" not in result
    assert "重要" in result


def test_removes_markdown_links() -> None:
    text = "点击 [这里](https://example.com) 查看"
    result = preprocess_for_tts(text)
    assert "[" not in result
    assert "]" not in result
    assert "https" not in result
    assert "这里" in result


def test_preserves_chinese_text() -> None:
    text = "大家好，欢迎收听今日 AI 资讯速览"
    result = preprocess_for_tts(text)
    assert result == "大家好，欢迎收听今日 AI 资讯速览"


def test_empty_string() -> None:
    assert preprocess_for_tts("") == ""


def test_removes_special_symbols() -> None:
    text = "测试：#标签 @提及 `代码`"
    result = preprocess_for_tts(text)
    assert "#" not in result
    assert "@" not in result
    assert "`" not in result
    assert "测试" in result
    assert "标签" in result
    assert "提及" in result
    assert "代码" in result


def test_multiple_urls_in_text() -> None:
    text = "访问 http://a.com 和 https://b.com 获取信息"
    result = preprocess_for_tts(text)
    assert "http" not in result
    assert result.count("链接已省略") == 2
