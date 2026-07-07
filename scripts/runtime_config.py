from __future__ import annotations

from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
PACK_DIR = SCRIPT_DIR.parent
ROOT_DIR = PACK_DIR.parent

# Company deployment defaults. Environment variables or tool config may still
# override the remote service address when deployment changes.
DEFAULT_KG_API_BASE_URL = "http://10.9.3.98:5524"
DEFAULT_KG_API_TOKEN = ""
DEFAULT_KG_API_TIMEOUT = 120

# The skill reads the local schema file for LLM context and Cypher validation.
# The Kuzu database itself is queried through the remote HTTP service.
PACKAGED_SCHEMA = PACK_DIR / "references" / "kg_schema_for_llm_full.yaml"
ROOT_SCHEMA = ROOT_DIR / "kg_schema_for_llm_full.yaml"

DEFAULT_SCHEMA = PACKAGED_SCHEMA if PACKAGED_SCHEMA.exists() else ROOT_SCHEMA
