from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml


def load_schema(path: str | Path) -> dict[str, Any]:
    schema_path = Path(path)
    if not schema_path.exists():
        return {}
    with schema_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else {}


def load_schema_text(path: str | Path) -> str:
    schema_path = Path(path)
    if not schema_path.exists():
        return ""
    return schema_path.read_text(encoding="utf-8-sig")


def build_schema_contract_from_data(
    schema: dict[str, Any],
    source: str,
    schema_text: str = "",
    include_full_schema: bool = True,
    schema_sha256: str | None = None,
) -> dict[str, Any]:
    node_types = schema.get("node_types") or {}
    relationship_types = schema.get("relationship_types") or {}
    contract: dict[str, Any] = {
        "schema_path": source,
        "source": source,
        "instruction": "Use only labels, relationship names, directions, and direct properties listed in this schema. Do not invent Cypher properties.",
        "query_rules": schema.get("query_rules") or [],
        "node_types": {
            label: {
                "direct_properties": spec.get("complete_direct_columns") or [],
                "property_types": spec.get("original_property_types") or {},
            }
            for label, spec in node_types.items()
        },
        "relationship_types": {
            rel_name: {
                "pattern": spec.get("pattern"),
                "semantics": spec.get("semantics"),
                "direct_properties": spec.get("direct_columns_complete") or [
                    "relation",
                    "evidence_score",
                    "edge_label",
                    "undirected",
                    "properties_json",
                ],
                "properties_inside_properties_json": spec.get("original_property_types") or {},
            }
            for rel_name, spec in relationship_types.items()
        },
        "relationship_property_rule": (
            "Only relationship direct_properties may be used as r.property in Cypher. "
            "Fields listed under properties_inside_properties_json are not direct Cypher columns; "
            "retrieve r.properties_json if those details are needed."
        ),
        "evidence_return_contract": {
            "required_columns": [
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
            ],
            "optional_columns": [
                "definition_or_description",
                "source_relation",
                "source_evidence_score",
                "target_relation",
                "target_evidence_score",
                "topic_hit",
                "gene_count",
            ],
            "rule": "For answer_evidence_pack, generated Cypher should return these columns in this order.",
        },
    }
    if schema_sha256:
        contract["schema_sha256"] = schema_sha256
    if include_full_schema:
        contract["full_schema_yaml"] = schema_text
    return contract


def build_schema_contract(path: str | Path, include_full_schema: bool = True) -> dict[str, Any]:
    schema_path = Path(path)
    schema_text = load_schema_text(schema_path)
    return build_schema_contract_from_data(
        load_schema(schema_path),
        source=str(schema_path),
        schema_text=schema_text,
        include_full_schema=include_full_schema,
        schema_sha256=hashlib.sha256(schema_text.encode("utf-8")).hexdigest() if schema_text else None,
    )


class SchemaRegistry:
    """Small schema wrapper used by cypher_guard for label/relation/property checks."""

    def __init__(self, schema_path: str | Path | None = None, schema: dict[str, Any] | None = None, source: str = ""):
        self.schema_path = Path(schema_path) if schema_path is not None else None
        self.source = source or (str(self.schema_path) if self.schema_path is not None else "in-memory-schema")
        self.schema = schema if schema is not None else load_schema(self.schema_path) if self.schema_path is not None else {}
        self.node_types: dict[str, dict[str, Any]] = self.schema.get("node_types") or {}
        self.relationship_types: dict[str, dict[str, Any]] = self.schema.get("relationship_types") or {}

    @property
    def labels(self) -> set[str]:
        return set(self.node_types.keys())

    @property
    def relationships(self) -> set[str]:
        return set(self.relationship_types.keys())

    def properties_for_label(self, label: str) -> set[str]:
        spec = self.node_types.get(label) or {}
        columns = spec.get("complete_direct_columns") or []
        return {str(col) for col in columns}

    def properties_for_relationship(self, relationship: str) -> set[str]:
        spec = self.relationship_types.get(relationship) or {}
        columns = spec.get("direct_columns_complete") or []
        if not columns:
            columns = ["relation", "evidence_score", "edge_label", "undirected", "properties_json"]
        return {str(col) for col in columns}
