"""Tests for the enrichment module — article content extraction.

v0.30+: Covers the extract_article() and enrich_raw_items() functions
with mocked HTTP responses to avoid real network calls.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from news_from_ai.enrichment.extractor import (
    _extract_meta,
    _merge_into_item,
    enrich_raw_items,
    extract_article,
)

# ── Sample HTML pages for testing ─────────────────────────────────────────────


_SAMPLE_ARTICLE_HTML = """\
<!DOCTYPE html>
<html>
<head>
  <meta property="og:image" content="https://example.com/og.jpg">
  <meta property="og:description" content="A groundbreaking advancement in AI.">
  <meta name="author" content="Jane Doe">
  <meta name="keywords" content="AI, machine learning, GPT-5, OpenAI">
  <meta property="article:tag" content="breakthrough">
  <meta property="article:published_time" content="2026-07-04T08:00:00Z">
  <title>OpenAI Launches GPT-5</title>
</head>
<body>
  <article>
    <h1>OpenAI Launches GPT-5</h1>
    <p>OpenAI has announced the launch of GPT-5, a groundbreaking
    multimodal model that represents a significant leap forward in artificial
    intelligence capabilities. The model can process text, images, and audio
    simultaneously, enabling new use cases across industries.</p>
    <p>According to OpenAI CEO Sam Altman, GPT-5 demonstrates remarkable
    improvements in reasoning, creativity, and factual accuracy compared to
    its predecessor GPT-4. Early benchmarks show a 40% improvement on
    complex reasoning tasks.</p>
    <p>The company plans to roll out GPT-5 to developers via API access
    starting next month, with consumer-facing features following shortly
    after.</p>
  </article>
</body>
</html>
"""

_SAMPLE_MINIMAL_HTML = """\
<!DOCTYPE html>
<html>
<head>
  <title>Minimal Page</title>
</head>
<body>
  <p>Just a short paragraph.</p>
</body>
</html>
"""

_SAMPLE_RICH_META_HTML = """\
<!DOCTYPE html>
<html>
<head>
  <meta property="og:image" content="https://example.com/hero.png">
  <meta name="twitter:image" content="https://example.com/twitter.png">
  <link rel="image_src" href="https://example.com/link-src.png">
  <meta name="author" content="John Smith">
  <meta property="article:author" content="John Smith">
  <meta name="twitter:creator" content="@johnsmith">
  <meta name="keywords" content="tech, startup, funding, AI">
  <meta name="news_keywords" content="breaking, tech news">
  <meta name="date" content="2026-07-03">
</head>
<body>
  <p>Article body text goes here.</p>
</body>
</html>
"""


# ── extract_article ──────────────────────────────────────────────────────────


class TestExtractArticle:
    """Unit tests for extract_article()."""

    def test_full_article_extraction(self) -> None:
        """Should extract body text, OG image, author, tags, and date."""
        with patch("news_from_ai.enrichment.extractor._fetch") as mock_fetch:
            mock_fetch.return_value = _SAMPLE_ARTICLE_HTML
            result = extract_article("https://example.com/article")

        assert result["content_text"] is not None
        assert "GPT-5" in result["content_text"]

        assert len(result["image_candidates"]) == 1
        assert result["image_candidates"][0]["url"] == "https://example.com/og.jpg"

        assert "Jane Doe" in result["authors"]

        # Tags from meta keywords + article:tag
        assert "AI" in result["tags"]
        assert "breakthrough" in result["tags"]

        assert result["meta_description"] == "A groundbreaking advancement in AI."
        assert result["published_at"] == "2026-07-04T08:00:00Z"

    def test_missing_url_returns_empty(self) -> None:
        """Should return empty result for None or invalid URL."""
        for url in [None, "", "not-a-url", "ftp://invalid"]:
            result = extract_article(url)
            assert result["content_text"] is None
            assert result["image_candidates"] == []

    def test_fetch_failure_graceful_degradation(self) -> None:
        """Should return empty result when fetch fails."""
        with patch("news_from_ai.enrichment.extractor._fetch") as mock_fetch:
            mock_fetch.return_value = None
            result = extract_article("https://example.com/fail")

        assert result["content_text"] is None
        assert result["image_candidates"] == []

    def test_non_html_response_returns_empty(self) -> None:
        """Should skip non-HTML content types by exercising _fetch's content-type guard."""
        import requests as req_module

        # Build a PDF-like response to exercise the content-type check in _fetch
        pdf_resp = req_module.Response()
        pdf_resp.status_code = 200
        pdf_resp.headers["content-type"] = "application/pdf"
        pdf_resp.encoding = "utf-8"
        pdf_resp._content = b"%PDF-1.4 fake pdf content"

        with patch("requests.get", return_value=pdf_resp) as mock_get:
            result = extract_article("https://example.com/doc.pdf")

        mock_get.assert_called_once()
        assert result["content_text"] is None
        assert result["image_candidates"] == []

    def test_trafilatura_extraction_falls_back(self) -> None:
        """When trafilatura fails on an article, meta extraction should remain."""
        with (
            patch("news_from_ai.enrichment.extractor._fetch") as mock_fetch,
            patch("trafilatura.extract") as mock_extract,
        ):
            mock_fetch.return_value = _SAMPLE_ARTICLE_HTML
            mock_extract.side_effect = Exception("trafilatura crashed")
            result = extract_article("https://example.com/article")

        # Meta fields should still be populated
        assert result["content_text"] is None  # trafilatura failed
        assert len(result["image_candidates"]) == 1  # meta still works
        assert "Jane Doe" in result["authors"]

    def test_short_article_discarded(self) -> None:
        """Very short content (under 50 chars) should be discarded."""
        with (
            patch("news_from_ai.enrichment.extractor._fetch") as mock_fetch,
            patch("trafilatura.extract") as mock_extract,
        ):
            mock_fetch.return_value = _SAMPLE_MINIMAL_HTML
            mock_extract.return_value = "Short."  # < 50 chars
            extracted = extract_article("https://example.com/short")

        # Short content (< 50 chars) should be discarded
        assert extracted["content_text"] is None


# ── enrich_raw_items ─────────────────────────────────────────────────────────


class TestEnrichRawItems:
    """Unit tests for enrich_raw_items()."""

    def test_skip_items_with_existing_content(self) -> None:
        """Items that already have content_text should not be fetched."""
        items = [
            {"url": "https://a.com", "content_text": "Existing content", "title": "A"},
            {"url": "https://b.com", "content_text": None, "title": "B"},
        ]
        enriched = enrich_raw_items(items, timeout=5)
        assert enriched[0]["content_text"] == "Existing content"

    def test_fetch_success_updates_item(self) -> None:
        """Item with URL and no content should be fetched and enriched."""
        items = [
            {
                "title": "GPT-5 Launch",
                "url": "https://example.com/gpt5",
                "content_text": None,
                "summary": "Some short summary.",
                "authors": [],
                "tags": [],
                "image_candidates": [],
                "published_at": None,
            }
        ]
        with patch(
            "news_from_ai.enrichment.extractor.extract_article"
        ) as mock_extract:
            mock_extract.return_value = {
                "content_text": "OpenAI announced GPT-5 today...",
                "image_candidates": [{"url": "https://example.com/img.jpg", "type": "image/og"}],
                "authors": ["Jane Doe"],
                "tags": ["AI", "OpenAI"],
                "meta_description": "OpenAI announces GPT-5.",
                "published_at": "2026-07-04T08:00:00Z",
            }
            enriched = enrich_raw_items(items)

        assert enriched[0]["content_text"] == "OpenAI announced GPT-5 today..."
        assert len(enriched[0]["image_candidates"]) == 1
        assert "Jane Doe" in enriched[0]["authors"]
        assert "AI" in enriched[0]["tags"]

    def test_fetch_failure_keeps_item_unchanged(self) -> None:
        """When fetch fails, item should be left as-is."""
        items = [
            {
                "title": "Failing Article",
                "url": "https://example.com/fail",
                "content_text": None,
                "summary": "Summary.",
                "authors": [],
                "tags": [],
                "image_candidates": [],
                "published_at": None,
            }
        ]
        with patch(
            "news_from_ai.enrichment.extractor.extract_article"
        ) as mock_extract:
            mock_extract.return_value = {
                "content_text": None,
                "image_candidates": [],
                "authors": [],
                "tags": [],
                "meta_description": None,
                "published_at": None,
            }
            enriched = enrich_raw_items(items)

        assert enriched[0]["content_text"] is None

    def test_all_have_content_skips_fetch(self) -> None:
        """If all items already have content_text, no fetch should happen."""
        items = [
            {"url": "https://a.com", "content_text": "A"},
            {"url": "https://b.com", "content_text": "B"},
        ]
        with patch(
            "news_from_ai.enrichment.extractor.extract_article"
        ) as mock_extract:
            enriched = enrich_raw_items(items)
            mock_extract.assert_not_called()

        assert len(enriched) == 2


# ── _merge_into_item ─────────────────────────────────────────────────────────


class TestMergeIntoItem:
    """Unit tests for _merge_into_item()."""

    def _extracted(self, **overrides: object) -> dict[str, object]:
        """Build an extracted dict with defaults for unspecified fields."""
        return {
            "content_text": None,
            "image_candidates": [],
            "authors": [],
            "tags": [],
            "meta_description": None,
            "published_at": None,
            **overrides,
        }

    def test_merge_content_text(self) -> None:
        item = {"content_text": None}
        _merge_into_item(item, self._extracted(content_text="New text"))
        assert item["content_text"] == "New text"

    def test_preserve_existing_content_text(self) -> None:
        item = {"content_text": "Existing"}
        _merge_into_item(item, self._extracted(content_text="New text"))
        assert item["content_text"] == "Existing"

    def test_merge_authors_no_duplicates(self) -> None:
        item = {"authors": ["Alice"]}
        _merge_into_item(item, self._extracted(
            authors=["Alice", "Bob"], content_text="x",
        ))
        assert item["authors"] == ["Alice", "Bob"]

    def test_merge_tags_no_duplicates(self) -> None:
        item = {"tags": ["AI"]}
        _merge_into_item(item, self._extracted(tags=["AI", "ML"], content_text="x"))
        assert item["tags"] == ["AI", "ML"]

    def test_merge_images_no_duplicates(self) -> None:
        item = {"image_candidates": [{"url": "https://a.jpg", "type": "image/og"}]}
        _merge_into_item(item, self._extracted(
            image_candidates=[
                {"url": "https://a.jpg", "type": "image/og"},
                {"url": "https://b.jpg", "type": "image/og"},
            ],
            content_text="x",
        ))
        assert len(item["image_candidates"]) == 2

    def test_merge_short_summary_updates_meta_description(self) -> None:
        item = {"summary": "Short.", "content_text": None}
        _merge_into_item(item, self._extracted(
            meta_description="Longer description.", content_text="x",
        ))
        assert item.get("meta_description") == "Longer description."

    def test_preserve_long_summary(self) -> None:
        long_summary = (
            "This is a sufficiently long summary that should be preserved "
            "because it already contains enough useful information."
        )
        item = {"summary": long_summary, "content_text": None}
        _merge_into_item(item, self._extracted(
            meta_description="Short.", content_text="x",
        ))
        # summary_len >= 50 (actually 108), so meta_description should NOT be set
        assert item.get("meta_description") is None

    def test_set_published_at_when_missing(self) -> None:
        item = {"published_at": None, "content_text": None}
        _merge_into_item(item, self._extracted(
            published_at="2026-07-04T08:00:00Z", content_text="x",
        ))
        assert item["published_at"] == "2026-07-04T08:00:00Z"

    def test_preserve_existing_published_at(self) -> None:
        item = {"published_at": "2026-07-03T10:00:00Z", "content_text": None}
        _merge_into_item(item, self._extracted(
            published_at="2026-07-04T08:00:00Z", content_text="x",
        ))
        assert item["published_at"] == "2026-07-03T10:00:00Z"


# ── _extract_meta ────────────────────────────────────────────────────────────


class TestExtractMeta:
    """Unit tests for internal _extract_meta()."""

    def test_multiple_image_sources(self) -> None:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(_SAMPLE_RICH_META_HTML, "lxml")
        meta = _extract_meta(soup)
        urls = [c["url"] for c in meta["image_candidates"]]
        assert "https://example.com/hero.png" in urls
        assert "https://example.com/twitter.png" in urls
        assert "https://example.com/link-src.png" in urls

    def test_authors_dedup(self) -> None:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(_SAMPLE_RICH_META_HTML, "lxml")
        meta = _extract_meta(soup)
        # John Smith appears twice (author + article:author), should be deduped
        # twitter:creator also adds "@johnsmith"
        assert "John Smith" in meta["authors"]
        assert len(meta["authors"]) == 2

    def test_tags_from_multiple_sources(self) -> None:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(_SAMPLE_RICH_META_HTML, "lxml")
        meta = _extract_meta(soup)
        assert "tech" in meta["tags"]
        assert "startup" in meta["tags"]


# ── CLI integration ──────────────────────────────────────────────────────────


class TestEnrichCLI:
    """Integration-ish tests for the enrich CLI command."""

    def test_enrich_command_registered(self) -> None:
        """The 'enrich' subcommand should be registered and not error."""
        from news_from_ai.cli import main
        # Just check that --help prints usage (argparse raises SystemExit(0))
        with pytest.raises(SystemExit) as exc:
            main(["--root", "/tmp", "enrich", "--help"])
        assert exc.value.code == 0


class TestEnrichConfig:
    """Tests for enrichment config loading."""

    def test_enrichment_config_empty(self) -> None:
        from news_from_ai.enrichment.extractor import _enrichment_config
        assert _enrichment_config(None) == {}
        assert _enrichment_config({}) == {}

    def test_enrichment_config_uses_subkey(self) -> None:
        from news_from_ai.enrichment.extractor import _enrichment_config
        cfg = {"enrichment": {"timeout": 15, "max_concurrent": 3}}
        result = _enrichment_config(cfg)
        assert result["timeout"] == 15
        assert result["max_concurrent"] == 3

    def test_enrichment_config_non_dict_ignored(self) -> None:
        from news_from_ai.enrichment.extractor import _enrichment_config
        cfg = {"enrichment": "invalid"}
        assert _enrichment_config(cfg) == {}


# ── Internal helpers: _collect_meta_values / _first_meta_value ──────────────


_SAMPLE_MULTI_KEYWORD_HTML = """\
<!DOCTYPE html>
<html>
<head>
  <meta name="keywords" content="AI, machine learning, GPT">
  <meta name="news_keywords" content="technology, AI, robotics">
  <meta property="og:description" content="First description">
  <meta name="description" content="Second description">
</head>
<body></body>
</html>
"""

_SAMPLE_SINGLE_VALUES_HTML = """\
<!DOCTYPE html>
<html>
<head>
  <meta name="author" content="Alice">
  <meta property="article:author" content="Bob">
  <meta property="article:published_time" content="2026-07-04T08:00:00Z">
</head>
<body></body>
</html>
"""


class TestCollectMetaValues:
    """Unit tests for _collect_meta_values()."""

    def test_split_tags_splits_commas(self) -> None:
        from bs4 import BeautifulSoup

        from news_from_ai.enrichment.extractor import _collect_meta_values

        soup = BeautifulSoup(_SAMPLE_MULTI_KEYWORD_HTML, "html.parser")
        tags = _collect_meta_values(
            soup,
            (("name", "keywords"), ("name", "news_keywords")),
            split_tags=True,
        )
        assert "AI" in tags  # appears in both, should be deduplicated
        assert "machine" in tags  # split on comma then whitespace separates
        assert "learning" in tags
        assert "GPT" in tags
        assert "technology" in tags
        assert "robotics" in tags
        # "AI" should only appear once
        assert tags.count("AI") == 1

    def test_collect_values_no_split(self) -> None:
        from bs4 import BeautifulSoup

        from news_from_ai.enrichment.extractor import _collect_meta_values

        soup = BeautifulSoup(_SAMPLE_SINGLE_VALUES_HTML, "html.parser")
        authors = _collect_meta_values(
            soup,
            (("name", "author"), ("property", "article:author")),
        )
        assert authors == ["Alice", "Bob"]

    def test_no_meta_returns_empty(self) -> None:
        from bs4 import BeautifulSoup

        from news_from_ai.enrichment.extractor import _collect_meta_values

        soup = BeautifulSoup("<html><body></body></html>", "html.parser")
        assert _collect_meta_values(soup, (("name", "author"),)) == []


class TestFirstMetaValue:
    """Unit tests for _first_meta_value()."""

    def test_returns_first_matching_value(self) -> None:
        from bs4 import BeautifulSoup

        from news_from_ai.enrichment.extractor import _first_meta_value

        soup = BeautifulSoup(_SAMPLE_MULTI_KEYWORD_HTML, "html.parser")
        desc = _first_meta_value(
            soup,
            (("property", "og:description"), ("name", "description")),
        )
        assert desc == "First description"

    def test_returns_none_when_no_match(self) -> None:
        from bs4 import BeautifulSoup

        from news_from_ai.enrichment.extractor import _first_meta_value

        soup = BeautifulSoup("<html><body></body></html>", "html.parser")
        assert _first_meta_value(soup, (("name", "author"),)) is None