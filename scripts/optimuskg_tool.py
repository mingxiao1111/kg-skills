from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from cypher_guard import validate_and_prepare_cypher
from entity_resolver import resolve_entities
from kg_backend import backend_mode, create_kg_backend
from query_skills import QuerySkillStore
from result_utils import (
    build_answer_evidence_pack,
    build_evidence_table,
    compact_evidence_table,
    summarize_attempted_paths,
)
from retrieval_report import write_retrieval_report
from runtime_config import DEFAULT_SCHEMA, PACK_DIR
from schema_registry import SchemaRegistry, build_schema_contract


LOGS_DIR = Path(os.getenv("OPTIMUSKG_LOGS_DIR") or PACK_DIR / "logs")
REPORTS_DIR = Path(os.getenv("OPTIMUSKG_REPORTS_DIR") or PACK_DIR / "reports")


def _json_default(value: Any) -> str:
    if isinstance(value, Path):
        return str(value)
    return str(value)


def emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default))


def read_input(args: argparse.Namespace) -> dict[str, Any]:
    if args.input_file:
        return json.loads(Path(args.input_file).read_text(encoding="utf-8-sig"))
    if args.input_json:
        return json.loads(args.input_json)
    raw = sys.stdin.read().strip()
    return json.loads(raw) if raw else {}


def int_value(value: Any, default: int, minimum: int = 1, maximum: int = 200) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(parsed, maximum))


def get_schema_path(payload: dict[str, Any]) -> Path:
    return Path(str(payload.get("schema_path") or os.getenv("KG_SCHEMA_PATH") or DEFAULT_SCHEMA))


class KGSchemaError(RuntimeError):
    def __init__(self, error_type: str, message: str):
        super().__init__(message)
        self.error_type = error_type


def load_schema_resources(
    payload: dict[str, Any],
    kg: Any,
    schema_path: Path,
    include_full_schema: bool,
) -> tuple[SchemaRegistry, dict[str, Any]]:
    registry = SchemaRegistry(schema_path)
    contract = build_schema_contract(schema_path, include_full_schema=include_full_schema)
    if not registry.labels or not registry.relationships or not contract.get("schema_sha256"):
        raise KGSchemaError("local_schema_invalid", f"Local KG schema is missing or invalid: {schema_path}")
    health = getattr(kg, "health", None)
    if not callable(health):
        raise KGSchemaError("remote_health_unavailable", "Remote KG backend does not provide a health endpoint.")
    response = health()
    if not response.get("ok"):
        raise KGSchemaError(
            str(response.get("error_type") or "remote_health_unavailable"),
            str(response.get("error") or "Failed to reach remote KG service."),
        )
    remote_hash = response.get("schema_sha256")
    local_hash = contract.get("schema_sha256")
    if not remote_hash:
        raise KGSchemaError("remote_schema_hash_missing", "Remote KG health response does not contain schema_sha256.")
    if remote_hash != local_hash:
        raise KGSchemaError(
            "schema_version_mismatch",
            f"Local schema SHA-256 {local_hash} does not match remote schema SHA-256 {remote_hash}.",
        )
    return registry, contract


def normalize_answer_evidence_mode(value: Any) -> str:
    text = str(value or os.getenv("KG_AGENT_ANSWER_EVIDENCE_MODE") or "safe_aggregate").strip().lower()
    return text if text in {"safe_aggregate", "flat_table"} else "safe_aggregate"


def normalize_path_design(value: Any) -> list[Any]:
    def keep(item: Any) -> bool:
        return item is not None and item != ""

    if isinstance(value, list):
        return [item for item in value if keep(item)]
    if isinstance(value, dict):
        for key in ("candidate_paths", "selected_paths", "paths", "path_design"):
            nested = value.get(key)
            if isinstance(nested, list):
                return [item for item in nested if keep(item)]
        return [value] if value else []
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def dict_value(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def normalize_entities(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        if any(key in value for key in ("mention", "name", "type", "entity_type", "query_terms", "search_terms")):
            return [value]
        normalized: list[dict[str, Any]] = []
        for entity_type, mentions in value.items():
            items = mentions if isinstance(mentions, list) else [mentions]
            for mention in items:
                if mention:
                    normalized.append({"mention": str(mention), "type": str(entity_type)})
        return normalized
    if isinstance(value, str):
        return [{"mention": value}]
    if isinstance(value, list):
        normalized = []
        for item in value:
            if isinstance(item, dict):
                normalized.append(item)
            elif item:
                normalized.append({"mention": str(item)})
        return normalized
    return []


def build_skill_request(payload: dict[str, Any]) -> dict[str, Any]:
    understanding = dict_value(payload.get("understanding"))
    entities = normalize_entities(payload.get("entities") or understanding.get("entities") or [])
    return {
        "intent": payload.get("intent") or understanding.get("intent"),
        "task": payload.get("question") or payload.get("task"),
        "topics": payload.get("topics") or understanding.get("topics") or [],
        "entity_types": [
            str(entity.get("type") or entity.get("entity_type"))
            for entity in entities
            if entity.get("type") or entity.get("entity_type")
        ],
        "target_types": payload.get("target_types") or understanding.get("target_types") or [],
    }


def default_query_entity_ids(entity_candidates: list[dict[str, Any]], max_ids_per_type: int = 5) -> dict[str, list[str]]:
    selected: dict[str, list[str]] = {}
    for entity in entity_candidates:
        for candidate in entity.get("candidates", []) or []:
            entity_type = str(candidate.get("entity_type") or "")
            if not entity_type:
                continue
            ids = selected.setdefault(entity_type, [])
            for row in candidate.get("rows") or []:
                if row and row[0] not in ids:
                    ids.append(str(row[0]))
                if len(ids) >= max_ids_per_type:
                    break
    return {key: value for key, value in selected.items() if value}


REQUIRED_EVIDENCE_RETURN_ALIASES = [
    "AS evidence_type",
    "AS path",
    "AS source_id",
    "AS source_name",
    "AS intermediate_id",
    "AS intermediate_name",
    "AS target_id",
    "AS target_name",
    "AS relation",
    "AS evidence_score",
]


def is_standard_evidence_cypher(cypher: Any) -> bool:
    text = str(cypher or "")
    upper = text.upper()
    return all(alias.upper() in upper for alias in REQUIRED_EVIDENCE_RETURN_ALIASES)


def compact_cypher_examples(skill: dict[str, Any]) -> list[dict[str, Any]]:
    examples = []
    for example in skill.get("cypher_examples") or []:
        if not isinstance(example, dict):
            continue
        if is_standard_evidence_cypher(example.get("cypher")):
            examples.append(example)
    return examples


def compact_skills(skills: list[dict[str, Any]]) -> list[dict[str, Any]]:
    compacted = []
    for skill in skills:
        cypher_examples = compact_cypher_examples(skill)
        compacted.append(
            {
                "id": skill.get("id"),
                "description": skill.get("description"),
                "entity_types": skill.get("entity_types"),
                "target_types": skill.get("target_types"),
                "schema_patterns": skill.get("schema_patterns"),
                "use_when": skill.get("use_when"),
                "less_relevant_when": skill.get("less_relevant_when"),
                "pairs_well_with": skill.get("pairs_well_with"),
                "path_strategy": skill.get("path_strategy"),
                "cypher_constraints": skill.get("cypher_constraints"),
                "interpretation_notes": skill.get("interpretation_notes"),
                "keywords": skill.get("keywords"),
                "trigger_intents": skill.get("trigger_intents"),
                "cypher_examples": cypher_examples,
                "cypher_example_policy": (
                    "Only examples with the standard evidence return shape are returned here. "
                    "If cypher_examples is empty, use schema_patterns/path_strategy plus schema_contract.full_schema_yaml."
                ),
            }
        )
    return compacted


def kg_context(payload: dict[str, Any]) -> dict[str, Any]:
    schema_path = get_schema_path(payload)
    limit = int_value(payload.get("limit"), 20, maximum=100)
    understanding = dict_value(payload.get("understanding"))
    entities = normalize_entities(payload.get("entities") or understanding.get("entities") or [])
    skill_store = QuerySkillStore(PACK_DIR / "query_skills")
    kg = create_kg_backend(payload, default_limit=limit)
    try:
        _, schema_contract = load_schema_resources(
            payload,
            kg,
            schema_path,
            include_full_schema=payload.get("include_full_schema", True) is not False,
        )
        entity_candidates = resolve_entities(kg, entities, limit_per_type=limit)
    except KGSchemaError as exc:
        return {"ok": False, "error_type": exc.error_type, "error": str(exc), "entity_candidates": [], "query_entity_ids": {}, "query_skills": []}
    finally:
        kg.close()
    query_entity_ids = payload.get("query_entity_ids") or default_query_entity_ids(entity_candidates)
    request = build_skill_request(payload)
    skills = skill_store.retrieve(request, limit=int_value(payload.get("skill_limit"), 12, maximum=20))
    result = {
        "ok": True,
        "entity_candidates": entity_candidates,
        "query_entity_ids": query_entity_ids,
        "query_skills": compact_skills(skills),
        "schema_contract": schema_contract,
        "kg_backend": backend_mode(payload),
    }
    if payload.get("include_formatted_skill_context"):
        result["formatted_skill_context"] = skill_store.format_skills(skills)
    return result


def write_log(run_id: str, payload: dict[str, Any]) -> Path:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    path = LOGS_DIR / f"{run_id}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")
    return path


def kg_execute(payload: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    schema_path = get_schema_path(payload)
    limit = int_value(payload.get("limit"), 100, maximum=200)
    answer_evidence_mode = normalize_answer_evidence_mode(payload.get("answer_evidence_mode"))
    run_id = payload.get("run_id") or datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]

    generated_cypher = str(payload.get("generated_cypher") or payload.get("cypher") or "")
    if not generated_cypher.strip():
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        result = {
            "ok": False,
            "run_id": run_id,
            "error_type": "missing_generated_cypher",
            "error": "kg_execute requires non-empty generated_cypher.",
            "required_next_step": "Generate a read-only Cypher query, then call kg_execute again.",
            "validated_cypher": None,
            "cypher_validation": {
                "ok": False,
                "error_type": "missing_generated_cypher",
                "error": "Empty Cypher.",
            },
            "attempted_path_summary": {"hit_paths": [], "empty_paths": [], "failed_paths": [], "total_paths": 0},
            "evidence_table": [],
            "answer_evidence_pack": build_answer_evidence_pack([]),
            "answer_input": {"mode": answer_evidence_mode, "answer_evidence_pack": build_answer_evidence_pack([])},
            "elapsed_ms": elapsed_ms,
        }
        log_path = write_log(str(run_id), {**result, "question": payload.get("question"), "generated_cypher": generated_cypher})
        result["log_path"] = str(log_path)
        return result

    path_design = normalize_path_design(payload.get("path_design"))
    if not path_design and not payload.get("allow_missing_path_design"):
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        result = {
            "ok": False,
            "run_id": run_id,
            "error_type": "missing_path_design",
            "error": "kg_execute requires path_design before executing generated_cypher.",
            "required_next_step": "List candidate KG path types to evaluate, then call kg_execute again with path_design and generated_cypher.",
            "validated_cypher": None,
            "cypher_validation": {
                "ok": False,
                "error_type": "missing_path_design",
                "error": "Missing path_design.",
            },
            "attempted_path_summary": {"hit_paths": [], "empty_paths": [], "failed_paths": [], "total_paths": 0},
            "evidence_table": [],
            "answer_evidence_pack": build_answer_evidence_pack([]),
            "answer_input": {"mode": answer_evidence_mode, "answer_evidence_pack": build_answer_evidence_pack([])},
            "elapsed_ms": elapsed_ms,
        }
        log_path = write_log(
            str(run_id),
            {**result, "question": payload.get("question"), "generated_cypher": generated_cypher, "path_design": payload.get("path_design")},
        )
        result["log_path"] = str(log_path)
        return result

    kg = create_kg_backend(payload, default_limit=limit)
    raw_results: list[dict[str, Any]] = []
    try:
        try:
            schema, schema_contract = load_schema_resources(payload, kg, schema_path, include_full_schema=False)
            validation = validate_and_prepare_cypher(generated_cypher, schema, limit=limit)
        except KGSchemaError as exc:
            validation = {"ok": False, "error_type": exc.error_type, "error": str(exc), "query": generated_cypher}
        if validation.get("ok"):
            primary_result = kg.safe_cypher_query(validation["query"], limit)
            primary_result["tool"] = "generated_cypher"
            primary_result["path"] = "llm_generated"
            expected_schema_hash = schema_contract.get("schema_sha256") if "schema_contract" in locals() else None
            actual_schema_hash = primary_result.get("schema_sha256")
            if expected_schema_hash and actual_schema_hash and expected_schema_hash != actual_schema_hash:
                primary_result = {
                    "tool": "generated_cypher",
                    "path": "llm_generated",
                    "ok": False,
                    "query": validation["query"],
                    "error_type": "schema_version_mismatch",
                    "error": "Remote KG schema changed between validation and query execution.",
                    "rows": [],
                    "row_count": 0,
                }
        else:
            primary_result = {
                "tool": "generated_cypher",
                "path": "llm_generated",
                "ok": False,
                "query": validation.get("query") or generated_cypher,
                "error": validation.get("error"),
                "error_type": validation.get("error_type") or "cypher_validation_error",
                "rows": [],
                "row_count": 0,
            }
        raw_results.append(primary_result)

    finally:
        kg.close()

    evidence_table = build_evidence_table(raw_results)
    answer_evidence_pack = build_answer_evidence_pack(evidence_table)
    attempted_path_summary = summarize_attempted_paths(raw_results)
    unsupported_return_shape = bool(
        raw_results
        and raw_results[0].get("ok")
        and (raw_results[0].get("row_count") or 0) > 0
        and not evidence_table
    )
    answer_input: dict[str, Any]
    if answer_evidence_mode == "flat_table":
        answer_input = {"mode": "flat_table", "evidence_table": compact_evidence_table(evidence_table)}
    else:
        answer_input = {"mode": "safe_aggregate", "answer_evidence_pack": answer_evidence_pack}

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    log_payload = {
        "run_id": run_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "question": payload.get("question"),
        "modes": {
            "answer_evidence_mode": answer_evidence_mode,
            "kg_backend": backend_mode(payload),
        },
        "understanding": payload.get("understanding") or {},
        "entity_candidates": payload.get("entity_candidates") or [],
        "query_entity_ids": payload.get("query_entity_ids") or {},
        "path_design": path_design,
        "retrieval_sufficiency_check": payload.get("retrieval_sufficiency_check") or {},
        "generated_cypher": generated_cypher,
        "validation": validation,
        "schema_source": schema_contract.get("source") if "schema_contract" in locals() else None,
        "schema_sha256": schema_contract.get("schema_sha256") if "schema_contract" in locals() else None,
        "tool_results_raw": raw_results,
        "tool_results": raw_results,
        "attempted_path_summary": attempted_path_summary,
        "evidence_table": evidence_table,
        "answer_evidence_pack": answer_evidence_pack,
        "elapsed_ms": elapsed_ms,
    }
    log_path = write_log(str(run_id), log_payload)
    execution_ok = bool(raw_results and raw_results[0].get("ok")) and not unsupported_return_shape
    primary_error_type = raw_results[0].get("error_type") if raw_results and not raw_results[0].get("ok") else None
    error_type = "unsupported_return_shape" if unsupported_return_shape else primary_error_type
    error_message = (
        "Cypher returned rows, but not in the required evidence return shape."
        if unsupported_return_shape
        else raw_results[0].get("error") if raw_results and not raw_results[0].get("ok") else None
    )
    return {
        "ok": execution_ok,
        "run_id": run_id,
        **(
            {
                "error_type": error_type,
                "error": error_message,
                **(
                    {"required_next_step": "Return the required evidence columns and call kg_execute again."}
                    if unsupported_return_shape
                    else {}
                ),
            }
            if error_type
            else {}
        ),
        "validated_cypher": validation.get("query"),
        "cypher_validation": validation,
        "attempted_path_summary": attempted_path_summary,
        "evidence_table": evidence_table,
        "answer_evidence_pack": answer_evidence_pack,
        "answer_input": answer_input,
        "log_path": str(log_path),
        "elapsed_ms": elapsed_ms,
    }


def kg_report(payload: dict[str, Any]) -> dict[str, Any]:
    run_id = str(payload.get("run_id") or "").strip()
    if not run_id:
        return {"ok": False, "error": "kg_report requires run_id."}
    log_path = LOGS_DIR / f"{run_id}.json"
    if not log_path.exists():
        return {"ok": False, "error": f"Run log not found: {log_path}"}
    log_payload = json.loads(log_path.read_text(encoding="utf-8"))
    report = write_retrieval_report(
        runs_dir=REPORTS_DIR,
        question=str(log_payload.get("question") or ""),
        results=log_payload.get("tool_results_raw") or log_payload.get("tool_results") or [],
        generated_cypher=log_payload.get("validation", {}).get("query") or log_payload.get("generated_cypher"),
    )
    return {"ok": True, "run_id": run_id, "report_path": report.get("path"), "report": report}


def main() -> int:
    parser = argparse.ArgumentParser(description="OptimusKG skill-pack JSON CLI tool")
    parser.add_argument("action", choices=["kg_context", "kg_execute", "kg_report"])
    parser.add_argument("--input-json", default="")
    parser.add_argument("--input-file", default="")
    args = parser.parse_args()
    try:
        payload = read_input(args)
        if args.action == "kg_context":
            result = kg_context(payload)
        elif args.action == "kg_execute":
            result = kg_execute(payload)
        else:
            result = kg_report(payload)
        emit(result)
        return 0
    except Exception as exc:
        emit({"ok": False, "error": str(exc), "action": args.action})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
