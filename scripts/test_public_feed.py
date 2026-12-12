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
