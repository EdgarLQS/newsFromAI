from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from news_from_ai.features.candidates import build_candidate_export
from news_from_ai.features.validation.recommendations import (
    SampleMatrix,
    build_sample_matrix,
    render_sample_matrix_markdown,
)
from news_from_ai.storage.json_io import write_json_atomic, write_text_atomic
from news_from_ai.storage.paths import date_paths


class ValidationBundleError(ValueError):
    """Raised when a validation bundle cannot be created safely."""


@dataclass(frozen=True)
class ValidationBundleResult:
    matrix: SampleMatrix
    manifest: dict[str, Any]
    written_files: tuple[str, ...]


def prepare_validation_bundle(
    root: str | Path,
    output_dir: str | Path,
) -> ValidationBundleResult:
    """Create a review bundle without modifying databases or existing artifacts."""
    root_path = Path(root).resolve()
    target = Path(output_dir)
    if target.is_dir() and any(target.iterdir()):
        raise ValidationBundleError("验收包输出目录必须不存在或为空")
    if target.exists() and not target.is_dir():
        raise ValidationBundleError("验收包输出路径必须是目录")
    target.mkdir(parents=True, exist_ok=True)

    matrix = build_sample_matrix(root_path)
    written: list[str] = []

    matrix_json_name = "sample-matrix.json"
    write_json_atomic(target / matrix_json_name, matrix.to_dict())
    written.append(matrix_json_name)

    matrix_markdown_name = "sample-matrix.md"
    write_text_atomic(target / matrix_markdown_name, render_sample_matrix_markdown(matrix))
    written.append(matrix_markdown_name)

    samples: list[dict[str, Any]] = []
    unavailable: list[dict[str, str]] = []
    for recommendation in matrix.recommendations:
        if recommendation.metrics is None:
            unavailable.append({
                "scenario": recommendation.scenario,
                "reason": recommendation.reason,
            })
            continue

        business_date = recommendation.metrics.date
        export_result = build_candidate_export(date_paths(business_date, root_path))
        filename = f"{recommendation.scenario}-{business_date}.candidates.json"
        result_filename = f"{recommendation.scenario}-{business_date}.validation.json"
        write_json_atomic(target / filename, export_result.payload)
        written.append(filename)
        samples.append({
            "scenario": recommendation.scenario,
            "date": business_date,
            "candidateFile": filename,
            "resultFile": result_filename,
            "candidateCount": len(export_result.payload.get("candidates", [])),
            "warnings": list(export_result.warnings),
            "reviewStatus": "pending",
        })

    manifest: dict[str, Any] = {
        "schemaVersion": "1.0",
        "generatedAt": matrix.generated_at,
        "matrixJson": matrix_json_name,
        "matrixMarkdown": matrix_markdown_name,
        "samples": samples,
        "unavailable": unavailable,
    }
    manifest_name = "validation-manifest.json"
    write_json_atomic(target / manifest_name, manifest)
    written.append(manifest_name)

    return ValidationBundleResult(
        matrix=matrix,
        manifest=manifest,
        written_files=tuple(written),
    )
