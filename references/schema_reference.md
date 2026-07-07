# OptimusKG Schema Reference

Use real Kuzu labels, relationship names, directions, and properties. Do not invent labels, relationships, or direct properties. `kg_context` returns the full `kg_schema_for_llm_full.yaml` schema contract by default; that returned schema is authoritative when writing Cypher.

## Database

The runtime queries OptimusKG through the read-only company HTTP service configured in `scripts/runtime_config.py`.

```text
KG_API_BASE_URL=http://10.9.3.98:5524
```

This skill pack targets only the complete OptimusKG graph with full top-level node properties. `kg_context` reads the complete local YAML and returns it in `schema_contract.full_schema_yaml` before Cypher generation; Cypher execution is sent to the remote service.

Runtime schema file:

```text
D:\company-rag\optimuskg_skill_pack\references\kg_schema_for_llm_full.yaml
```

The Agent and remote Kuzu service each keep the same schema file. `/health` and `/v1/query` return the server SHA-256; the Agent rejects retrieval when it differs from the local schema SHA-256.

## Naming Conventions

OptimusKG entity names and IDs usually come from biomedical ontologies/databases:

- Gene: Ensembl-style IDs and gene symbols, e.g. `ENSG00000130203`, `APOE`.
- Drug: ChEMBL-style IDs, e.g. `CHEMBL25`, with names/synonyms/trade names.
- Disease: MONDO/ontology disease names, exact/related synonyms, UMLS/SNOMED fields.
- BiologicalProcess, MolecularFunction, CellularComponent: GO-style concepts.
- Pathway: pathway database concepts such as Reactome/KEGG-style names.
- Exposure: environmental/chemical exposure concepts.

For Chinese or informal user mentions, rewrite to likely English ontology/database terms before calling `kg_context`.

## Core Node Labels

- `Gene`
- `Disease`
- `Drug`
- `Pathway`
- `BiologicalProcess`
- `MolecularFunction`
- `CellularComponent`
- `Phenotype`
- `Exposure`
- `Anatomy`

## Common Direct Properties

Common to most nodes:

```text
id, label, name, description, properties_json
```

Important label-specific properties:

- `Gene`: `symbol`, `biotype`, `synonyms`, `symbol_synonyms`, `name_synonyms`, `function_descriptions`, `subcellular_locations`, `target_class`, `xrefs`, `tractability`, `safety_liabilities`.
- `Disease`: `code`, `xrefs`, `parents`, `children`, `ancestors`, `descendants`, `exact_synonyms`, `related_synonyms`, `therapeutic_areas`, `umls_cui`, `snomed_full_names`.
- `Drug`: `type`, `synonyms`, `trade_names`, `is_approved`, `maximum_clinical_trial_phase`, `has_been_withdrawn`, `black_box_warning`, `year_of_first_approval`, `canonical_smiles`, `inchi_key`, `status`, `fda_labels`.
- `Pathway`: `description`, `sources`, `xrefs`, `synonyms`.
- `BiologicalProcess` / `MolecularFunction` / `CellularComponent`: `definition`, `synonyms`, `xrefs`.
- `Phenotype`: `description`, `exact_synonyms`, `related_synonyms`.
- `Exposure`: `description`, `synonyms`.

## Core Relationships

Relationship tables expose:

```text
relation, evidence_score, edge_label, undirected, properties_json
```

Use these frequent paths:

- `(Drug)-[:drug_gene]->(Gene)`
- `(Drug)-[:drug_disease]->(Disease)`
- `(Drug)-[:drug_biological_process]->(BiologicalProcess)`
- `(Drug)-[:drug_drug]->(Drug)`
- `(Disease)-[:disease_gene]->(Gene)`
- `(Disease)-[:disease_phenotype]->(Phenotype)`
- `(Pathway)-[:pathway_gene]->(Gene)`
- `(BiologicalProcess)-[:biological_process_gene]->(Gene)`
- `(MolecularFunction)-[:molecular_function_gene]->(Gene)`
- `(CellularComponent)-[:cellular_component_gene]->(Gene)`
- `(Anatomy)-[:anatomy_gene]->(Gene)`
- `(Exposure)-[:exposure_disease]->(Disease)`
- `(Exposure)-[:exposure_biological_process]->(BiologicalProcess)`
- `(Exposure)-[:exposure_molecular_function]->(MolecularFunction)`

## Interpretation Notes

- `Drug->Gene->Pathway` and `Drug->Gene->BiologicalProcess` are target annotation paths, not direct pathway regulation.
- `Disease->Gene->Pathway` and `Disease->Gene->BiologicalProcess` are mechanism hypotheses through associated genes, not direct disease causality.
- `Exposure` paths are KG-linked associations and require cautious wording.
- Use Pathway and BiologicalProcess together for biomedical mechanism questions; Pathway alone often misses GO process evidence.
