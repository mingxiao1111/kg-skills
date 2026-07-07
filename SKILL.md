---
name: optimuskg-skill-pack
description: Use this skill for KG-grounded biomedical questions. Call kg_context before kg_execute; kg_context is grounding only, not evidence. If evidence is empty or weak, design a different read-only Cypher path and call kg_execute again.
---

# OptimusKG Skill Pack

## What It Is

Local Kuzu OptimusKG tools for biomedical entity grounding, read-only graph retrieval, evidence formatting, and optional Markdown reports.

## Use When

Use when the user asks for KG-grounded relationships, paths, or evidence among biomedical entities already covered by OptimusKG.

## Capabilities

- `kg_context`: retrieve candidate entities, resolved KG IDs, query skills, and the full schema contract.
- `kg_execute`: validate and run one read-only Cypher string per tool call; return `evidence_table` and `answer_evidence_pack`.
- `kg_report`: generate a Markdown report from a previous run when the user asks for detailed data.

The bundled tool code uses the company OptimusKG HTTP service and the schema file under this skill. Agent-level tool config only needs to override the service URL when deployment changes.

## Minimal Workflow

`kg_context` -> inspect `schema_contract` and query skills -> create `path_design` -> `kg_execute` -> if evidence is insufficient, revise paths and call `kg_execute` again -> answer from `answer_evidence_pack`.

Read `references/workflow.md` for detailed workflow rules. Read `references/cypher_rules.md` before writing Cypher. Use `references/retrieval_policy.md` to decide whether another query is needed. Use `references/answer_rules.md` for final answer boundaries.

## Limits

- Only read-only Cypher is allowed.
- Do not invent schema labels, relationships, directions, or properties.
- Use `schema_contract.full_schema_yaml` from `kg_context` as the authoritative schema.
- Do not use unbound `$parameters`; final Cypher must inline resolved KG IDs or safe literal terms.
- Missing `evidence_score` means no score was provided; it is not zero confidence.
- Do not answer a KG-matched biomedical question from model background knowledge alone when KG tools are available.
