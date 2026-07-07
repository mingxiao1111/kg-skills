# Cypher Rules

## Safety

- Generate read-only Kuzu Cypher only.
- Allowed starts: `MATCH`, `OPTIONAL MATCH`, `WITH`, `CALL`.
- Forbidden operations: `CREATE`, `DELETE`, `DETACH`, `DROP`, `COPY`, `ATTACH`, `SET`, `MERGE`, `LOAD`, `IMPORT`, `EXPORT`, `ALTER`, `REMOVE`.
- Always include `LIMIT`.
- Do not use unbound `$parameters`; inline safe literal values from `query_entity_ids`.
- Query skill examples may contain sample IDs. Final Cypher must replace every sample value with the resolved KG candidate IDs or terms for the current user question.

## Path Design Before Cypher

Before writing Cypher, list likely useful path types in `path_design`. This is required before `kg_execute`. Include:

- key-entity one-hop neighborhood paths for the main Gene/Disease/Drug/Exposure entities;
- task-specific multi-hop paths needed to answer the question;
- a short purpose for each path, so the final query is selected deliberately.

Examples:

- Drug mechanism: `Drug->Gene`, `Drug->Gene->Pathway`, `Drug->Gene->BiologicalProcess`, `Drug->Gene->MolecularFunction`, `Drug->Disease`.
- Disease mechanism: `Disease->Gene`, `Disease->Gene->Pathway`, `Disease->Gene->BiologicalProcess`, `Disease->Phenotype`, `Disease->Gene->Drug`.
- Gene function: `Gene`, `Gene<-BiologicalProcess`, `Gene<-MolecularFunction`, `Gene<-CellularComponent`, `Gene<-Pathway`, `Gene<-Disease`, `Gene<-Drug`.
- Exposure biology: `Exposure->Disease`, `Exposure->BiologicalProcess`, `Exposure->MolecularFunction`.

Matched query skills are examples and path hints. Prefer them when they fit, combine several skills for broad questions, and design additional read-only paths from the real schema when the examples do not cover the user's question.

Query skills are not hard routes. Before using a skill, check `use_when`, `schema_patterns`, and `cypher_examples` against the resolved entity candidates. When no skill fully matches, build a new read-only query from `schema_contract.full_schema_yaml` returned by `kg_context`.

## Output Shape

For `kg_execute` main Cypher, return evidence rows with these columns in this order:

```text
evidence_type, path, source_id, source_name, intermediate_id, intermediate_name, target_id, target_name, relation, evidence_score
```

Use `CAST(NULL AS DOUBLE) AS evidence_score` when a branch has no meaningful edge score. Do not convert missing scores to `0.0`.

Optional columns may follow the 10 required columns in this order:

```text
definition_or_description, source_relation, source_evidence_score, target_relation, target_evidence_score, topic_hit, gene_count
```

If the query returns a different shape, `kg_execute` may return `error_type=unsupported_return_shape`; rewrite only the RETURN columns and call `kg_execute` again.

## Relationship Properties

Use only relationship properties listed in `schema_contract.relationship_types.<relationship>.direct_properties`.
Properties listed under `properties_inside_properties_json` are not direct Cypher columns. Retrieve `r.properties_json` if those details are needed.

For two-hop paths, relation semantics belong to the edge being returned:

- `Drug->Gene` relation can indicate drug-target action such as `INHIBITOR`, `AGONIST`, `TARGET`, `ENZYME`.
- `Gene<-Pathway` or `Gene<-BiologicalProcess` relation is annotation/context, not drug action direction.

If the final answer needs detailed two-hop edge semantics, return the first-hop and second-hop edge relations in the optional columns above. `answer_evidence_pack` preserves normalized `source_relation` and `target_relation` fields when those columns are present.
