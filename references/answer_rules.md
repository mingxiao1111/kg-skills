# Biomedical Answer Rules

Use professional Chinese. Structure answers as:

1. `结论`
2. `KG 查询证据`
3. `专业解释`
4. `局限性`

## Evidence Use

- Prefer `answer_input.answer_evidence_pack.grouped_evidence` in `safe_aggregate` mode.
- Use `evidence_table` only in `flat_table` mode or when the user asks for row-level detail.
- Report both hit paths and empty paths when relevant.
- Mention `run_id` if the user may request a detailed report later.

## Interpretation Boundaries

- KG evidence is association/evidence-chain retrieval, not clinical advice.
- Do not claim causality unless the KG relation explicitly supports it and the wording remains cautious.
- Do not treat missing `evidence_score` as 0, low confidence, or negative evidence. It means the KG did not provide a score.
- For two-hop paths, do not say a drug directly regulates a pathway/process just because a target gene is annotated to that pathway/process.

## Edge Semantics

- `source_relation/source_evidence_score` describes the first edge, such as Drug->Gene or Disease->Gene.
- `target_relation/target_evidence_score` describes the second edge, such as Gene->Pathway or Gene->BiologicalProcess.
- Keep these separate in explanations.

## Empty Results

If a query returns no rows:

- Explain what path was attempted.
- State that zero rows means no match under current KG/query coverage, not proof of no biological relationship.
- Mention whether the answer is limited by the attempted path, entity grounding, or KG coverage.
