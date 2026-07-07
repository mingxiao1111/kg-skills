from __future__ import annotations

import os
from typing import Any, Protocol

from remote_kg_tools import RemoteKuzuKGTools
from runtime_config import DEFAULT_KG_API_BASE_URL, DEFAULT_KG_API_TIMEOUT


class KGBackend(Protocol):
    def search_entities(self, entity_type: str, term: str, limit: int | None = None) -> dict[str, Any]: ...

    def safe_cypher_query(self, query: str, limit: int | None = None) -> dict[str, Any]: ...

    def close(self) -> None: ...


def _configured_value(value: Any, env_name: str, default: Any = "") -> Any:
    if value not in {None, ""}:
        text = str(value)
        if text.startswith("$") and len(text) > 1:
            return os.getenv(text[1:], default)
        return value
    return os.getenv(env_name, default)


def backend_mode(payload: dict[str, Any]) -> str:
    return "http"


def create_kg_backend(
    payload: dict[str, Any],
    default_limit: int,
) -> KGBackend:
    base_url = str(_configured_value(payload.get("kg_api_base_url"), "KG_API_BASE_URL", DEFAULT_KG_API_BASE_URL)).strip()
    api_token = str(_configured_value(payload.get("kg_api_token"), "KG_API_TOKEN", "")).strip()
    timeout_value = _configured_value(payload.get("kg_api_timeout"), "KG_API_TIMEOUT", str(DEFAULT_KG_API_TIMEOUT))
    try:
        timeout_seconds = float(timeout_value)
    except (TypeError, ValueError):
        timeout_seconds = 120.0
    return RemoteKuzuKGTools(
        base_url=base_url,
        api_token=api_token,
        default_limit=default_limit,
        timeout_seconds=timeout_seconds,
    )
