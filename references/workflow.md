# OptimusKG Workflow

## One Orchestrating LLM Flow

Use one orchestrating LLM. Multiple `kg_execute` tool calls are allowed when retrieval is insufficient; use `retrieval_policy.md` for that judgment.

1. Extract structured intent:
   - `intent`: e.g. `drug_topic_pathway`, `disease_mechanism`, `gene_function`, `exposure_disease_gene`.
   - `entities`: mention, entity type, role, English query terms.
   - `topics`: biomedical topics such as inflammation, amyloid, lipid metabolism, cytokine signaling.
   - `target_types`: Gene, Disease, Drug, Pathway, BiologicalProcess, MolecularFunction, Exposure, Phenotype.
2. Call `kg_context`.
3. Inspect returned `schema_contract`, `entity_candidates`, `query_entity_ids`, and structured `query_skills`.
4. Use `schema_contract.full_schema_yaml` as the authoritative schema for labels, relationships, directions, and direct properties.
5. Treat matched query skills as candidate references. They provide `description`, `use_when`, `schema_patterns`, and reusable `cypher_examples`; they are not a closed routing table.
6. For broad or novel questions, select several relevant skills, combine their schema patterns, and design additional read-only paths from the real schema when needed.
7. Create a path design table before writing Cypher. Include key-entity one-hop neighborhood checks and task-specific multi-hop paths; do not stop at the first plausible path.
8. For each `kg_execute` call, submit one read-only retrieval Cypher string with the standard evidence return columns required by `cypher_rules.md`. That Cypher may cover several planned paths with `UNION` when the returned columns are aligned.
9. If the path design contains independent paths that would make one query too large or hard to interpret, run multiple `kg_execute` calls rather than collapsing everything into one query. Each `kg_execute` call should include the relevant subset of `path_design` for that Cypher.
10. Call `kg_execute`.
11. If needed, run the retrieval sufficiency check from `retrieval_policy.md` and issue another `kg_execute` with a different Cypher path.
12. Answer using `answer_input`:
   - `safe_aggregate`: use `answer_evidence_pack.grouped_evidence`.
   - `flat_table`: use row-level `evidence_table`.
13. If the user asks for a data report, call `kg_report`.

## Tool Input Contract

`kg_context` input should include `question`, extracted `intent`, `entities`, `topics`, and `target_types`. It returns entity candidates, resolved KG IDs, matched query skills, and `schema_contract.full_schema_yaml` by default.

Use returned query skills as references for path design. They are not a closed routing table; if the schema supports a better path, design it.

`kg_execute` input must include `question`, `understanding`, `entity_candidates`, `query_entity_ids`, `path_design`, `generated_cypher`, `answer_evidence_mode`, and `limit`.

`path_design` is required. It is a planning artifact produced by the LLM, not backend-generated Cypher. For most biomedical questions, include at least one key-entity one-hop neighborhood path plus the task-specific paths. `generated_cypher` is one executable Cypher string for the current tool call, not a claim that the whole question should be answered by only one query attempt.

## Report Flow

Do not generate Markdown reports by default. If the user asks for "详细数据报告", "完整查询结果", "导出", or "report", call:

```json
{"run_id": "the latest kg_execute run_id"}
```

with `kg_report`.
