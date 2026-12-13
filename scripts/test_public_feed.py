import unittest
from datetime import UTC, datetime
from types import SimpleNamespace

from public_feed import project


class Projection(unittest.TestCase):
    def test_public_fields(self):
        now = datetime.now(UTC)
        x = SimpleNamespace(
            title="Headline",
            url="https://example.org/news",
            error=None,
            source_name="Example",
            source_id="example",
            published_at=now.isoformat(),
            content_text="PRIVATE",
            summary="PRIVATE",
            authors=["PRIVATE"],
        )
        self.assertEqual(
            set(project(x, now, 2)),
            {"title", "url", "source", "source_id", "published_at"},
        )
        for x.url in [
            "https://x.org/?token=private",
            "https://user@x.org/",
            "file:///bad",
        ]:
            self.assertIsNone(project(x, now, 2))


class Feed(unittest.TestCase):
    def test_feed(self):
        from public_feed import entries

        rss = b'<rss version="2.0"><channel><item><title>News</title><link>https://a.org/n</link><pubDate>Thu, 10 Dec 2026 14:00:00 GMT</pubDate></item></channel></rss>'
        self.assertEqual(
            list(entries({"type": "rss"}, rss))[0][:2], ("News", "https://a.org/n")
        )
        html = (
            b'<div id="2026-12-10"><button>2026-12-10</button><div>Update</div></div>'
        )
        self.assertEqual(
            list(entries({"type": "web", "url": "https://x.org"}, html))[0][1],
            "https://x.org#2026-12-10",
        )


class Configuration(unittest.TestCase):
    def test_catalog(self):
        from public_feed import catalog

        src = "- id: a\n  name: Demo\n  url: https://a.org/rss\n"
        self.assertEqual(catalog(src)[0]["max_age_days"], 2)
        self.assertEqual(
            len(catalog(src + src.replace("id: a", "id: b") + "  enabled: false\n")), 1
        )
        for bad in [
            src + src,
            src + "  name: Duplicate\n",
            src + "  max_age_days: 0\n",
            src + "  type: unknown\n",
            src.replace("https://", "http://"),
            src + "  enbaled: false\n",
            src.replace("/rss", "/rss?token=private"),
        ]:
            with self.assertRaises(ValueError):
                catalog(bad)

    def test_preview(self):
        from unittest.mock import patch

        from public_feed import main

        with (
            patch(
                "public_feed.collect",
                return_value=([{"url": "https://example.com"}], "正常"),
            ),
            patch("public_feed.report"),
            patch("public_feed.Path.replace") as save,
        ):
            main("preview")
            save.assert_not_called()

    def test_failure_classification(self):
        from unittest.mock import patch

        import requests
        from public_feed import collect

        response = requests.Response()
        response.status_code = 404
        with patch(
            "public_feed.download", side_effect=requests.HTTPError(response=response)
        ):
            self.assertEqual(collect({"url": "https://x.org"})[1], "HTTP 404")
