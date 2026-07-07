from __future__ import annotations

from typing import Any

from kg_backend import KGBackend


SUPPORTED_ENTITY_TYPES = {
    "Gene",
    "Disease",
    "Drug",
    "Pathway",
    "BiologicalProcess",
    "Exposure",
    "Phenotype",
    "MolecularFunction",
    "CellularComponent",
    "Anatomy",
}


TYPE_HINTS = {
    "gene": "Gene",
    "基因": "Gene",
    "disease": "Disease",
    "疾病": "Disease",
    "drug": "Drug",
    "药": "Drug",
    "pathway": "Pathway",
    "通路": "Pathway",
    "process": "BiologicalProcess",
    "过程": "BiologicalProcess",
    "biological process": "BiologicalProcess",
    "生物过程": "BiologicalProcess",
    "molecular function": "MolecularFunction",
    "function": "MolecularFunction",
    "分子功能": "MolecularFunction",
    "功能": "MolecularFunction",
    "cellular component": "CellularComponent",
    "component": "CellularComponent",
    "细胞组分": "CellularComponent",
    "定位": "CellularComponent",
    "phenotype": "Phenotype",
    "表型": "Phenotype",
    "anatomy": "Anatomy",
    "组织": "Anatomy",
    "器官": "Anatomy",
    "exposure": "Exposure",
    "暴露": "Exposure",
}

COMMON_ALIASES = {
    "BACE1": ["BACE1", "beta-secretase 1", "beta site APP cleaving enzyme 1", "beta-site amyloid precursor protein cleaving enzyme 1"],
    "β-secretase": ["BACE1", "beta-secretase 1", "beta site APP cleaving enzyme 1"],
    "Aβ": ["amyloid beta", "amyloid-beta", "amyloid beta peptide", "amyloid-beta peptide"],
    "tau": ["tau", "MAPT", "microtubule associated protein tau"],
    "阿司匹林": ["阿司匹林", "aspirin", "acetylsalicylic acid"],
    "乙酰水杨酸": ["乙酰水杨酸", "aspirin", "acetylsalicylic acid"],
    "阿莫西林": ["阿莫西林", "amoxicillin", "amoxicilline", "amoxil"],
    "西替利嗪": ["西替利嗪", "cetirizine", "zyrtec", "levocetirizine"],
    "阿尔兹海默": ["阿尔兹海默", "Alzheimer disease", "Alzheimer"],
    "阿尔茨海默": ["阿尔茨海默", "Alzheimer disease", "Alzheimer"],
    "抑郁症": ["major depressive disorder", "depressive disorder", "depression", "MDD"],
    "空气污染": ["空气污染", "air pollution", "particulate matter", "PM2.5"],
}

def normalize_entity_type(value: str | None) -> str:
    if not value:
        return ""
    text = str(value).strip()
    if text in SUPPORTED_ENTITY_TYPES:
        return text
    lower = text.lower()
    return TYPE_HINTS.get(lower, "")


def infer_candidate_types(mention: str, explicit_type: str | None = None) -> list[str]:
    normalized = normalize_entity_type(explicit_type)
    if normalized:
        return [normalized]
    return ["Gene", "Disease", "Drug", "Pathway", "BiologicalProcess", "MolecularFunction", "Phenotype", "Exposure"]


def resolve_entities(
    kg_tools: KGBackend,
    entities: list[dict[str, Any]],
    limit_per_type: int = 20,
) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    for entity in entities:
        if not isinstance(entity, dict):
            entity = {"mention": str(entity)}
        mention = str(entity.get("mention") or entity.get("name") or "").strip()
        if not mention:
            continue
        candidate_types = entity.get("candidate_types") or entity.get("types")
        if not candidate_types:
            candidate_types = infer_candidate_types(mention, entity.get("type") or entity.get("entity_type"))
        if isinstance(candidate_types, str):
            candidate_types = [candidate_types]

        search_terms: list[str] = []
        for field in ["query_terms", "search_terms", "normalized", "canonical", "english_name", "normalized_mentions"]:
            value = entity.get(field)
            if isinstance(value, list):
                search_terms.extend(str(item) for item in value if str(item).strip())
            elif value:
                search_terms.append(str(value))
        for key, aliases in COMMON_ALIASES.items():
            if key in mention or mention.lower() in {alias.lower() for alias in aliases}:
                search_terms.extend(aliases)
        search_terms.append(mention)
        search_terms = list(dict.fromkeys(term.strip() for term in search_terms if term and term.strip()))

        candidates: list[dict[str, Any]] = []
        for raw_type in candidate_types:
            entity_type = normalize_entity_type(str(raw_type))
            if not entity_type:
                continue
            seen_rows: list[list[Any]] = []
            queries: list[str] = []
            errors: list[str] = []
            for term in search_terms[:12]:
                result = kg_tools.search_entities(entity_type, term, limit_per_type)
                if result.get("query"):
                    queries.append(result["query"])
                if result.get("error"):
                    errors.append(str(result["error"]))
                for row in result.get("rows", []):
                    if row not in seen_rows:
                        seen_rows.append(row)
            lower_terms = {term.lower() for term in search_terms}
            term_rank = {term.lower(): index for index, term in enumerate(search_terms)}

            def row_rank(row: list[Any]) -> tuple[int, int]:
                name = str(row[1]).lower() if len(row) > 1 else ""
                description = str(row[2]).lower() if len(row) > 2 else ""
                if name in lower_terms:
                    return (0, min(term_rank.get(name, 99), 99))
                if any(term in name for term in lower_terms):
                    first = min((term_rank.get(term, 99) for term in lower_terms if term in name), default=99)
                    return (1, first)
                if any(term in description for term in lower_terms):
                    first = min((term_rank.get(term, 99) for term in lower_terms if term in description), default=99)
                    return (2, first)
                return (3, 99)

            seen_rows.sort(key=row_rank)
            candidates.append(
                {
                    "entity_type": entity_type,
                    "search_terms": search_terms,
                    "ok": bool(seen_rows) or not errors,
                    "row_count": len(seen_rows),
                    "rows": seen_rows[:limit_per_type],
                    "queries": queries,
                    "error": "; ".join(errors[:2]) if errors else None,
                }
            )

        resolved.append(
            {
                "mention": mention,
                "llm_type": entity.get("type") or entity.get("entity_type"),
                "role": entity.get("role"),
                "candidates": candidates,
            }
        )
    return resolved
