from __future__ import annotations

import re
from typing import Any

import httpx

from kg_tools import FORBIDDEN_CYPHER, build_entity_search_query, coerce_limit


class RemoteKuzuKGTools:
    """HTTP implementation for the remote read-only OptimusKG service."""

    def __init__(
        self,
        base_url: str,
        api_token: str = "",
        default_limit: int = 20,
        timeout_seconds: float = 120.0,
        client: Any | None = None,
    ):
        self.base_url = str(base_url).rstrip("/")
        if not self.base_url:
            raise ValueError("KG_API_BASE_URL is required for the OptimusKG remote service.")
        self.default_limit = default_limit
        self.timeout_seconds = max(float(timeout_seconds), 1.0)
        headers = {"Accept": "application/json"}
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=httpx.Timeout(self.timeout_seconds, connect=min(self.timeout_seconds, 10.0)),
        )

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            return {"ok": False, "error_type": "remote_timeout", "error": str(exc), "rows": []}
        except httpx.RequestError as exc:
            return {"ok": False, "error_type": "remote_connection_error", "error": str(exc), "rows": []}
        except Exception as exc:
            return {"ok": False, "error_type": "remote_connection_error", "error": str(exc), "rows": []}

        try:
            payload = response.json()
        except Exception:
            return {
                "ok": False,
                "error_type": "remote_invalid_response",
                "error": f"Remote KG returned non-JSON response with HTTP {response.status_code}.",
                "rows": [],
            }
        if not isinstance(payload, dict):
            return {
                "ok": False,
                "error_type": "remote_invalid_response",
                "error": "Remote KG response must be a JSON object.",
                "rows": [],
            }
        if response.status_code >= 400:
            payload.setdefault("ok", False)
            if response.status_code in {401, 403}:
                payload.setdefault("error_type", "remote_auth_error")
            else:
                payload.setdefault("error_type", "remote_http_error")
            payload.setdefault("error", str(payload.get("detail") or f"Remote KG returned HTTP {response.status_code}."))
        return payload

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def search_entities(self, entity_type: str, term: str, limit: int | None = None) -> dict[str, Any]:
        prepared = build_entity_search_query(entity_type, term, limit or self.default_limit)
        if not prepared.get("ok"):
            return prepared
        return self.safe_cypher_query(str(prepared["query"]), int(prepared["limit"]))

    def safe_cypher_query(self, query: str, limit: int | None = None) -> dict[str, Any]:
        final_limit = coerce_limit(limit, self.default_limit, 200)
        cleaned = str(query).strip().rstrip(";")
        if ";" in cleaned:
            return {"ok": False, "error_type": "multiple_statements", "error": "Only one Cypher statement is allowed.", "rows": []}
        if FORBIDDEN_CYPHER.search(cleaned):
            return {"ok": False, "error_type": "write_query_rejected", "error": "Only read-only Cypher is allowed.", "rows": []}
        if not re.match(r"^(MATCH|OPTIONAL\s+MATCH|WITH|CALL)\b", cleaned, re.IGNORECASE):
            return {
                "ok": False,
                "error_type": "invalid_query_start",
                "error": "Cypher must start with MATCH, OPTIONAL MATCH, WITH, or CALL.",
                "rows": [],
            }
        if not re.search(r"\bLIMIT\b", cleaned, re.IGNORECASE):
            cleaned = f"{cleaned}\nLIMIT {final_limit}"
        result = self._request("POST", "/v1/query", json={"cypher": cleaned, "limit": final_limit})
        result.setdefault("query", cleaned)
        result.setdefault("rows", [])
        result.setdefault("row_count", len(result.get("rows") or []))
        return result
