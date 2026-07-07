from __future__ import annotations

import json
import re
from typing import Any


def _normalize_cell(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 8)
    if isinstance(value, (list, tuple)):
        return [_normalize_cell(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _normalize_cell(value[key]) for key in sorted(value)}
    return value


def row_fingerprint(row: Any) -> str:
    normalized = _normalize_cell(row)
    return json.dumps(normalized, ensure_ascii=False, sort_keys=True, default=str)


def _cell(row: list[Any], index: int, default: Any = None) -> Any:
    return row[index] if isinstance(row, list) and len(row) > index else default


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _score_status(value: Any) -> str:
    return "reported" if value is not None else "not_provided"


def _directness(path: str) -> str:
    hops = path.count("->") + path.count("<-")
    if hops <= 0:
        return "node"
    if hops == 1:
        return "direct"
    if hops == 2:
        return "two-hop"
    return "multi-hop"


def _interpretation_limit(path: str) -> str:
    if "Drug" in path and "Gene" in path and any(label in path for label in ["Pathway", "BiologicalProcess", "MolecularFunction", "Disease"]):
        return "Drug-target association followed by target annotation; not direct drug regulation unless the relation explicitly says so."
    if "Disease" in path and "Gene" in path and any(label in path for label in ["Pathway", "BiologicalProcess", "Drug"]):
        return "Disease-gene association followed by gene annotation or intervention context; not direct disease causality."
    if "Exposure" in path and any(label in path for label in ["Disease", "Gene", "BiologicalProcess", "MolecularFunction"]):
        return "Exposure association path; interpret as KG-linked evidence, not direct causal proof."
    return "KG association evidence; relation semantics depend on the edge labels and source data."


def _score_sort_value(item: dict[str, Any]) -> float:
    score = item.get("evidence_score")
    if score is None:
        return float("inf")
    try:
        return -float(score)
    except (TypeError, ValueError):
        return float("inf")


def _truthy_topic_hit(value: Any) -> bool:
    return value in {1, True, "1", "true", "True"}


def _identity(id_value: Any, name_value: Any) -> str:
    if id_value not in {None, ""}:
        return str(id_value)
    if name_value not in {None, ""}:
        return str(name_value)
    return ""


def _short_text(value: Any, max_chars: int = 280) -> Any:
    if not isinstance(value, str):
        return value
    if len(value) <= max_chars:
        return value
    return value[:max_chars] + f"... <truncated {len(value) - max_chars} chars>"


def _append_unique(items: list[Any], value: Any, limit: int | None = None) -> None:
    if value in {None, ""}:
        return
    if value in items:
        return
    if limit is not None and len(items) >= limit:
        return
    items.append(value)


def _append_unique_dict(items: list[dict[str, Any]], value: dict[str, Any], identity_keys: list[str], limit: int | None = None) -> None:
    identity = tuple(value.get(key) for key in identity_keys)
    for item in items:
        if tuple(item.get(key) for key in identity_keys) == identity:
            for merge_key in ["query_names", "source_tools"]:
                for merge_value in value.get(merge_key) or []:
                    _append_unique(item.setdefault(merge_key, []), merge_value)
            if item.get("topic_hit") is not True:
                item["topic_hit"] = bool(item.get("topic_hit") or value.get("topic_hit"))
            if item.get("evidence_score") is None and value.get("evidence_score") is not None:
                item["evidence_score"] = value.get("evidence_score")
                item["evidence_score_status"] = value.get("evidence_score_status")
            return
    if limit is not None and len(items) >= limit:
        return
    items.append(value)


def _score_summary(scores: list[float]) -> dict[str, Any]:
    if not scores:
        return {"best": None, "min": None, "status": "not_provided", "reported_count": 0}
    return {
        "best": max(scores),
        "min": min(scores),
        "reported_count": len(scores),
        "status": "reported",
    }


def _query_name(result: dict[str, Any]) -> str | None:
    value = result.get("name") or result.get("tool")
    return str(value) if value not in {None, ""} else None


def _target_type_from_path(path: Any) -> str | None:
    text = str(path or "")
    cypher_labels = [match[1] for match in re.findall(r"\(([A-Za-z][A-Za-z0-9_]*)?:([A-Za-z][A-Za-z0-9_]*)\)", text)]
    template_labels = re.findall(r"\(([A-Z][A-Za-z0-9_]*)\)", text)
    labels = cypher_labels or template_labels
    if not labels:
        return None
    return labels[-1]


def _base_evidence(result: dict[str, Any], row: list[Any], row_index: int) -> dict[str, Any]:
    path = str(result.get("path") or result.get("name") or result.get("tool") or "")
    query_name = _query_name(result)
    source_tool = result.get("tool")
    return {
        "evidence_id": f"{result.get('tool', 'tool')}:{result.get('name') or result.get('path') or 'query'}:{row_index}",
        "source_tool": source_tool,
        "source_tools": [source_tool] if source_tool else [],
        "query_name": query_name,
        "query_names": [query_name] if query_name else [],
        "path": path,
        "directness": _directness(path),
        "interpretation_limit": _interpretation_limit(path),
        "relation": None,
        "evidence_score": None,
        "evidence_score_status": "not_provided",
        "source_relation": None,
        "source_evidence_score": None,
        "source_evidence_score_status": "not_provided",
        "target_relation": None,
        "target_evidence_score": None,
        "target_evidence_score_status": "not_provided",
        "topic_hit": None,
        "subject_id": None,
        "subject_name": None,
        "intermediate_id": None,
        "intermediate_name": None,
        "target_id": None,
        "target_name": None,
        "target_type": None,
        "definition_or_description": None,
        "raw_row": row,
    }


def _normalize_generated_row(result: dict[str, Any], row: list[Any], row_index: int) -> dict[str, Any]:
    evidence = _base_evidence(result, row, row_index)
    query = str(result.get("query") or "").lower()
    if len(row) >= 10:
        evidence.update(
            {
                "evidence_type": _cell(row, 0),
                "path": _cell(row, 1) or evidence["path"],
                "subject_id": _cell(row, 2),
                "subject_name": _cell(row, 3),
                "intermediate_id": _cell(row, 4),
                "intermediate_name": _cell(row, 5),
                "target_id": _cell(row, 6),
                "target_name": _cell(row, 7),
                "relation": _cell(row, 8),
                "evidence_score": _to_float(_cell(row, 9)),
                "definition_or_description": _cell(row, 10),
                "source_relation": _cell(row, 11),
                "source_evidence_score": _to_float(_cell(row, 12)),
                "target_relation": _cell(row, 13),
                "target_evidence_score": _to_float(_cell(row, 14)),
                "topic_hit": _cell(row, 15),
                "gene_count": _cell(row, 16),
            }
        )
        evidence["target_type"] = _target_type_from_path(evidence["path"])
        evidence["directness"] = _directness(str(evidence["path"]))
        evidence["interpretation_limit"] = _interpretation_limit(str(evidence["path"]))
    elif "disease_gene" in query and "d:disease" in query and "g:gene" in query and len(row) >= 5:
        evidence.update(
            {
                "path": "(Disease)-[:disease_gene]->(Gene)",
                "subject_name": _cell(row, 0),
                "target_id": _cell(row, 1),
                "target_name": _cell(row, 3) or _cell(row, 2),
                "target_type": "Gene",
                "definition_or_description": _cell(row, 2),
                "relation": _cell(row, 4),
                "evidence_score": _to_float(_cell(row, 5)),
            }
        )
        evidence["directness"] = _directness(str(evidence["path"]))
        evidence["interpretation_limit"] = _interpretation_limit(str(evidence["path"]))
    return evidence


def build_evidence_table(tool_results: list[dict[str, Any]], max_rows_per_result: int = 100) -> list[dict[str, Any]]:
    table: list[dict[str, Any]] = []
    for result in tool_results:
        if not result.get("ok"):
            continue
        for row_index, row in enumerate((result.get("rows") or [])[:max_rows_per_result]):
            if not isinstance(row, list):
                continue
            if result.get("tool") != "generated_cypher":
                continue
            evidence = _normalize_generated_row(result, row, row_index)
            if not any(
                evidence.get(key)
                for key in ["subject_id", "subject_name", "intermediate_id", "intermediate_name", "target_id", "target_name"]
            ):
                continue
            evidence["evidence_score_status"] = "reported" if evidence.get("evidence_score") is not None else "not_provided"
            evidence["source_evidence_score_status"] = _score_status(evidence.get("source_evidence_score"))
            evidence["target_evidence_score_status"] = _score_status(evidence.get("target_evidence_score"))
            evidence["support_count"] = 1
            table.append(evidence)
    table.sort(
        key=lambda item: (
            0 if item.get("topic_hit") in {1, True, "1", "true", "True"} else 1,
            0 if item.get("directness") == "direct" else 1 if item.get("directness") == "two-hop" else 2,
            _score_sort_value(item),
        )
    )
    return table


def compact_evidence_table(evidence_table: list[dict[str, Any]], max_rows: int = 120) -> list[dict[str, Any]]:
    compacted: list[dict[str, Any]] = []
    for item in evidence_table[:max_rows]:
        copied = {key: value for key, value in item.items() if key != "raw_row"}
        description = copied.get("definition_or_description")
        if isinstance(description, str) and len(description) > 500:
            copied["definition_or_description"] = description[:500] + f"... <truncated {len(description) - 500} chars>"
        compacted.append(copied)
    return compacted


def summarize_attempted_paths(tool_results: list[dict[str, Any]]) -> dict[str, Any]:
    summary = {"hit_paths": [], "empty_paths": [], "failed_paths": [], "total_paths": len(tool_results)}
    for result in tool_results:
        item = {
            "tool": result.get("tool"),
            "name": result.get("name"),
            "path": result.get("path"),
            "row_count": result.get("row_count"),
            "row_count_raw": result.get("row_count_raw"),
        }
        if not result.get("ok"):
            item["error"] = result.get("error")
            summary["failed_paths"].append(item)
        elif (result.get("row_count") or 0) > 0:
            summary["hit_paths"].append(item)
        else:
            summary["empty_paths"].append(item)
    return summary


def build_answer_evidence_pack(
    evidence_table: list[dict[str, Any]],
    max_groups: int = 60,
    max_intermediates_per_group: int = 12,
) -> dict[str, Any]:
    groups: dict[str, dict[str, Any]] = {}
    for item in evidence_table:
        subject_key = _identity(item.get("subject_id"), item.get("subject_name"))
        target_key = _identity(item.get("target_id"), item.get("target_name"))
        path = str(item.get("path") or "")
        target_type = item.get("target_type")
        group_key = row_fingerprint([subject_key, path, target_type, target_key])
        group = groups.get(group_key)
        if group is None:
            group = {
                "path": path,
                "directness": item.get("directness"),
                "subject": {"id": item.get("subject_id"), "name": item.get("subject_name")},
                "target": {
                    "id": item.get("target_id"),
                    "name": item.get("target_name"),
                    "type": target_type,
                    "description": _short_text(item.get("definition_or_description")),
                },
                "intermediates": [],
                "relations": [],
                "query_names": [],
                "evidence_types": [],
                "topic_hit_any": False,
                "support_count": 0,
                "gene_count": item.get("gene_count"),
                "interpretation_limit": item.get("interpretation_limit"),
                "aggregation_warning": "Grouped only to reduce repeated rows. Do not assume all intermediates share the same biological mechanism.",
                "_scores": [],
                "_not_provided_score_count": 0,
                "_intermediate_keys": set(),
                "_omitted_intermediate_names": [],
            }
            groups[group_key] = group

        group["support_count"] += int(item.get("support_count") or 1)
        topic_hit = _truthy_topic_hit(item.get("topic_hit"))
        group["topic_hit_any"] = bool(group["topic_hit_any"] or topic_hit)
        _append_unique(group["relations"], item.get("relation"), limit=8)
        query_names = item.get("query_names") or ([item.get("query_name")] if item.get("query_name") else [])
        for query_name in query_names:
            _append_unique(group["query_names"], query_name, limit=12)
        _append_unique(group["evidence_types"], item.get("evidence_type"), limit=12)
        if item.get("gene_count") not in {None, ""}:
            group["gene_count"] = item.get("gene_count")
        if item.get("evidence_score") is not None:
            group["_scores"].append(item["evidence_score"])
        else:
            group["_not_provided_score_count"] += 1

        intermediate_key = _identity(item.get("intermediate_id"), item.get("intermediate_name"))
        if intermediate_key and intermediate_key not in group["_intermediate_keys"]:
            intermediate = {
                "id": item.get("intermediate_id"),
                "name": item.get("intermediate_name"),
                "relation": item.get("relation"),
                "source_relation": item.get("source_relation"),
                "source_evidence_score": item.get("source_evidence_score"),
                "source_evidence_score_status": item.get("source_evidence_score_status"),
                "target_relation": item.get("target_relation"),
                "target_evidence_score": item.get("target_evidence_score"),
                "target_evidence_score_status": item.get("target_evidence_score_status"),
                "evidence_score": item.get("evidence_score"),
                "evidence_score_status": item.get("evidence_score_status"),
                "topic_hit": topic_hit,
                "query_names": query_names,
                "source_tools": item.get("source_tools") or ([item.get("source_tool")] if item.get("source_tool") else []),
            }
            if len(group["intermediates"]) < max_intermediates_per_group:
                _append_unique_dict(group["intermediates"], intermediate, ["id", "name", "relation"], limit=max_intermediates_per_group)
            else:
                _append_unique(group["_omitted_intermediate_names"], item.get("intermediate_name"), limit=20)
            group["_intermediate_keys"].add(intermediate_key)

    grouped = []
    for group in groups.values():
        score = _score_summary(group.pop("_scores"))
        score["not_provided_count"] = group.pop("_not_provided_score_count")
        omitted_intermediates = max(len(group.pop("_intermediate_keys")) - len(group["intermediates"]), 0)
        if omitted_intermediates:
            group["omitted_intermediate_count"] = omitted_intermediates
            group["omitted_intermediate_names"] = group.pop("_omitted_intermediate_names")
        else:
            group.pop("_omitted_intermediate_names")
        group["evidence_score"] = score
        grouped.append(group)

    grouped.sort(
        key=lambda group: (
            0 if group.get("topic_hit_any") else 1,
            0 if group.get("directness") == "direct" else 1 if group.get("directness") == "two-hop" else 2,
            -float(group.get("evidence_score", {}).get("best") or -1),
            -int(group.get("support_count") or 0),
        )
    )
    returned_groups = grouped[:max_groups]
    return {
        "summary": {
            "total_evidence_rows": len(evidence_table),
            "grouped_evidence_count": len(grouped),
            "returned_group_count": len(returned_groups),
            "truncated": len(grouped) > len(returned_groups),
            "grouping_rule": "same subject + same path template + same target; intermediate nodes are merged into intermediates[]",
            "compression_goal": "group repeated evidence patterns for answer readability; raw evidence_table rows are preserved",
        },
        "grouped_evidence": returned_groups,
    }
