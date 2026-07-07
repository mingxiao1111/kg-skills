from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


GENERATED_STANDARD_COLUMNS = [
    "evidence_type",
    "path",
    "source_id",
    "source_name",
    "intermediate_id",
    "intermediate_name",
    "target_id",
    "target_name",
    "relation",
    "evidence_score",
]

GENERATED_OPTIONAL_COLUMNS = [
    "definition_or_description",
    "source_relation",
    "source_evidence_score",
    "target_relation",
    "target_evidence_score",
    "topic_hit",
    "gene_count",
]


def _slug(value: str, max_chars: int = 48) -> str:
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in value.strip().lower())
    cleaned = "_".join(part for part in cleaned.split("_") if part)
    return (cleaned or "kg_query")[:max_chars]


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, dict, tuple)):
        text = json.dumps(value, ensure_ascii=False, default=str)
    else:
        text = str(value)
    return text.replace("\r\n", "<br>").replace("\n", "<br>").replace("|", "\\|")


def _columns_for_result(result: dict[str, Any], rows: list[Any]) -> list[str]:
    if result.get("tool") == "generated_cypher":
        first_row = rows[0] if rows else []
        if isinstance(first_row, list) and len(first_row) >= len(GENERATED_STANDARD_COLUMNS):
            optional_count = min(
                max(len(first_row) - len(GENERATED_STANDARD_COLUMNS), 0),
                len(GENERATED_OPTIONAL_COLUMNS),
            )
            return GENERATED_STANDARD_COLUMNS + GENERATED_OPTIONAL_COLUMNS[:optional_count]
    max_width = max((len(row) for row in rows if isinstance(row, list)), default=0)
    return [f"col_{index + 1}" for index in range(max_width)]


def _markdown_table(columns: list[str], rows: list[Any]) -> str:
    if not rows:
        return "_No rows returned._\n"
    if not columns:
        columns = [f"col_{index + 1}" for index in range(max((len(row) for row in rows if isinstance(row, list)), default=0))]
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        row_values = row if isinstance(row, list) else [row]
        padded = list(row_values) + [""] * max(len(columns) - len(row_values), 0)
        lines.append("| " + " | ".join(_cell_text(value) for value in padded[: len(columns)]) + " |")
    return "\n".join(lines) + "\n"


def write_retrieval_report(
    *,
    runs_dir: str | Path,
    question: str,
    results: list[dict[str, Any]],
    generated_cypher: str | None = None,
) -> dict[str, Any]:
    runs_path = Path(runs_dir)
    runs_path.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    filename = f"{timestamp}_{_slug(question)}.md"
    output_path = runs_path / filename

    total_rows = sum(int(result.get("row_count") or 0) for result in results)
    lines = [
        "# KG Retrieval Report",
        "",
        f"- Generated at: {datetime.now().isoformat(timespec='seconds')}",
        f"- Question: {_cell_text(question)}",
        f"- Query count: {len(results)}",
        f"- Total returned rows before integration: {total_rows}",
        "",
    ]
    if generated_cypher:
        lines.extend(["## LLM Generated Cypher", "", "```cypher", generated_cypher.strip(), "```", ""])

    for index, result in enumerate(results, start=1):
        title = result.get("name") or result.get("tool") or f"query_{index}"
        rows = result.get("rows") or []
        lines.extend(
            [
                f"## Query {index}: {title}",
                "",
                f"- tool: {result.get('tool') or ''}",
                f"- path: {result.get('path') or ''}",
                f"- ok: {result.get('ok')}",
                f"- row_count: {result.get('row_count', len(rows))}",
                f"- elapsed_ms: {result.get('elapsed_ms', '')}",
            ]
        )
        if result.get("error"):
            lines.append(f"- error: {_cell_text(result.get('error'))}")
        if result.get("fallback_reason"):
            lines.append(f"- fallback_reason: {_cell_text(result.get('fallback_reason'))}")
        if result.get("query"):
            lines.extend(["", "```cypher", str(result.get("query")).strip(), "```"])
        lines.extend(["", _markdown_table(_columns_for_result(result, rows), rows), ""])

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "path": str(output_path),
        "filename": filename,
        "row_count": total_rows,
        "query_count": len(results),
    }
