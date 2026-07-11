from __future__ import annotations

from pathlib import Path

import pytest

from news_from_ai.features.validation import ValidationBundleError, prepare_validation_bundle


def test_prepare_validation_bundle_rejects_non_empty_output_dir(tmp_path: Path) -> None:
    output_dir = tmp_path / "existing-report"
    output_dir.mkdir()
    (output_dir / "keep.txt").write_text("existing", encoding="utf-8")

    with pytest.raises(ValidationBundleError):
        prepare_validation_bundle(tmp_path, output_dir)

    assert (output_dir / "keep.txt").read_text(encoding="utf-8") == "existing"
