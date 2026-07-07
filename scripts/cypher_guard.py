from __future__ import annotations

import re
from typing import Any

from kg_tools import FORBIDDEN_CYPHER, coerce_limit
from schema_registry import SchemaRegistry


ALLOWED_START = re.compile(r"^(MATCH|OPTIONAL\s+MATCH|WITH|CALL)\b", re.IGNORECASE)
LABEL_RE = re.compile(r"\([A-Za-z0-9_]*:([A-Za-z][A-Za-z0-9_]*)")
REL_RE = re.compile(r"\[[A-Za-z0-9_]*:([A-Za-z][A-Za-z0-9_]*)\]")
PROP_RE = re.compile(r"\b([a-z][A-Za-z0-9_]*)\.([A-Za-z][A-Za-z0-9_]*)")


def extract_cypher(text: str) -> str:
    cleaned = str(text).strip()
    if "```" in cleaned:
        parts = cleaned.split("```")
        for part in parts:
            candidate = part.strip()
            if candidate.lower().startswith("cypher"):
                return candidate[6:].strip()
            if candidate.upper().startswith(("MATCH", "OPTIONAL MATCH", "WITH", "CALL")):
                return candidate.strip()
    start_positions = [
        pos
        for token in ["MATCH", "OPTIONAL MATCH", "WITH", "CALL"]
        if (pos := cleaned.upper().find(token)) >= 0
    ]
    if start_positions:
        cleaned = cleaned[min(start_positions) :]
    return cleaned.strip().rstrip(";")


def validate_and_prepare_cypher(
    query: str,
    schema: SchemaRegistry,
    limit: int = 50,
    schema_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cleaned = extract_cypher(query)
    if not cleaned:
        return {"ok": False, "error": "Empty Cypher."}
    if ";" in cleaned:
        return {"ok": False, "error": "Only one Cypher statement is allowed.", "query": cleaned}
    if FORBIDDEN_CYPHER.search(cleaned):
        return {"ok": False, "error": "Only read-only Cypher is allowed.", "query": cleaned}
    if re.search(r"\$[A-Za-z_][A-Za-z0-9_]*", cleaned):
        return {"ok": False, "error": "Cypher must not contain unbound $parameters.", "query": cleaned}
    if not ALLOWED_START.match(cleaned):
        return {"ok": False, "error": "Cypher must start with MATCH, OPTIONAL MATCH, WITH, or CALL.", "query": cleaned}

    allowed_labels = set(schema_context.get("labels") or schema.labels) if schema_context else schema.labels
    allowed_rels = {rel.get("name") for rel in schema_context.get("relationships", [])} if schema_context else schema.relationships
    labels = set(LABEL_RE.findall(cleaned))
    relationships = set(REL_RE.findall(cleaned))
    unknown_labels = sorted(labels - allowed_labels)
    unknown_relationships = sorted(relationships - allowed_rels)
    if unknown_labels:
        return {"ok": False, "error": f"Unknown or unretrieved labels: {unknown_labels}", "query": cleaned}
    if unknown_relationships:
        return {"ok": False, "error": f"Unknown or unretrieved relationships: {unknown_relationships}", "query": cleaned}

    alias_to_labels: dict[str, set[str]] = {}
    for alias, label in re.findall(r"\(([A-Za-z][A-Za-z0-9_]*)\:([A-Za-z][A-Za-z0-9_]*)", cleaned):
        alias_to_labels.setdefault(alias, set()).add(label)

    alias_to_relationships: dict[str, set[str]] = {}
    for alias, relationship in re.findall(r"\[([A-Za-z][A-Za-z0-9_]*)\:([A-Za-z][A-Za-z0-9_]*)", cleaned):
        alias_to_relationships.setdefault(alias, set()).add(relationship)

    unknown_props: list[str] = []
    for alias, prop in PROP_RE.findall(cleaned):
        labels_for_alias = alias_to_labels.get(alias, set())
        rels_for_alias = alias_to_relationships.get(alias, set())
        if not labels_for_alias and not rels_for_alias:
            continue
        node_ok = any(prop in schema.properties_for_label(label) for label in labels_for_alias)
        rel_ok = any(prop in schema.properties_for_relationship(rel) for rel in rels_for_alias)
        if not node_ok and not rel_ok:
            types = sorted(labels_for_alias | rels_for_alias)
            unknown_props.append(f"{alias}.{prop} ({'/'.join(types)})")
    if unknown_props:
        return {"ok": False, "error": f"Unknown properties: {sorted(set(unknown_props))}", "query": cleaned}

    final_limit = coerce_limit(limit, 50, 200)
    if not re.search(r"\bLIMIT\b", cleaned, re.IGNORECASE):
        cleaned = f"{cleaned}\nLIMIT {final_limit}"
    return {"ok": True, "query": cleaned}
