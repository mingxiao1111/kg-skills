from __future__ import annotations

import re
from typing import Any


NODE_LABELS = {
    "Gene",
    "Disease",
    "Drug",
    "Phenotype",
    "Pathway",
    "BiologicalProcess",
    "CellularComponent",
    "MolecularFunction",
    "Anatomy",
    "Exposure",
}

FORBIDDEN_CYPHER = re.compile(
    r"\b(CREATE|DELETE|DETACH|DROP|COPY|ATTACH|SET|MERGE|LOAD|IMPORT|EXPORT|ALTER|REMOVE|INSTALL|UNINSTALL)\b",
    re.IGNORECASE,
)


def cypher_string(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace("'", "\\'")


def coerce_limit(limit: int | None, default: int = 20, maximum: int = 100) -> int:
    try:
        value = int(limit) if limit is not None else default
    except (TypeError, ValueError):
        value = default
    return max(1, min(value, maximum))


def build_entity_search_query(entity_type: str, term: str, limit: int | None = None) -> dict[str, Any]:
    label = entity_type.strip()
    if label not in NODE_LABELS:
        return {"ok": False, "error": f"Unsupported entity_type: {entity_type}"}

    limit = coerce_limit(limit, 20)
    safe_term = cypher_string(term)
    if label == "Gene":
        where_clause = (
            f"lower(n.name) CONTAINS lower('{safe_term}') "
            f"OR lower(n.symbol) CONTAINS lower('{safe_term}')"
        )
        return_clause = "n.id, n.name, n.symbol"
    elif label == "Drug":
        where_clause = (
            f"lower(n.name) CONTAINS lower('{safe_term}') "
            f"OR lower(n.synonyms) CONTAINS lower('{safe_term}') "
            f"OR lower(n.trade_names) CONTAINS lower('{safe_term}')"
        )
        return_clause = "n.id, n.name, n.synonyms"
    elif label == "Disease":
        where_clause = (
            f"lower(n.name) CONTAINS lower('{safe_term}') "
            f"OR lower(n.description) CONTAINS lower('{safe_term}') "
            f"OR lower(n.exact_synonyms) CONTAINS lower('{safe_term}') "
            f"OR lower(n.related_synonyms) CONTAINS lower('{safe_term}')"
        )
        return_clause = "n.id, n.name, n.description"
    elif label == "BiologicalProcess":
        where_clause = (
            f"lower(n.name) CONTAINS lower('{safe_term}') "
            f"OR lower(n.definition) CONTAINS lower('{safe_term}') "
            f"OR lower(n.synonyms) CONTAINS lower('{safe_term}')"
        )
        return_clause = "n.id, n.name, n.definition"
    elif label in {"MolecularFunction", "CellularComponent", "Anatomy"}:
        where_clause = (
            f"lower(n.name) CONTAINS lower('{safe_term}') "
            f"OR lower(n.description) CONTAINS lower('{safe_term}') "
            f"OR lower(n.definition) CONTAINS lower('{safe_term}') "
            f"OR lower(n.synonyms) CONTAINS lower('{safe_term}')"
        )
        return_clause = "n.id, n.name, n.definition"
    elif label in {"Pathway", "Exposure"}:
        where_clause = (
            f"lower(n.name) CONTAINS lower('{safe_term}') "
            f"OR lower(n.description) CONTAINS lower('{safe_term}')"
        )
        return_clause = "n.id, n.name, n.description"
    elif label == "Phenotype":
        where_clause = (
            f"lower(n.name) CONTAINS lower('{safe_term}') "
            f"OR lower(n.description) CONTAINS lower('{safe_term}') "
            f"OR lower(n.exact_synonyms) CONTAINS lower('{safe_term}') "
            f"OR lower(n.related_synonyms) CONTAINS lower('{safe_term}')"
        )
        return_clause = "n.id, n.name, n.description"
    else:
        where_clause = f"lower(n.name) CONTAINS lower('{safe_term}')"
        return_clause = "n.id, n.name, n.description"

    query = f"""
    MATCH (n:{label})
    WHERE {where_clause}
    RETURN {return_clause}
    LIMIT {limit}
    """
    return {"ok": True, "query": query, "limit": limit}
