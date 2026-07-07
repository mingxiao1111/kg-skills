# Retrieval Policy

## Default

Use:

```text
answer_evidence_mode=safe_aggregate
```

There is no hidden backend evidence expansion in this skill pack. The LLM is responsible for designing meaningful paths. If the returned evidence is too narrow, empty, or misses an obvious biomedical angle, use the retrieval sufficiency check below, then revise the path design and call `kg_execute` again with a new Cypher query.

## Evidence Presentation

- `safe_aggregate`: default. Compresses repeated rows by same subject + path + target while preserving intermediate nodes and edge semantics.
- `flat_table`: use when the user asks for raw rows, detailed evidence, row-level comparison, or "不要聚合".

## Multi-round Retrieval Policy

After every `kg_execute`, evaluate retrieval sufficiency with four general dimensions:

- `entity_coverage`: Are the user's core entities grounded to KG candidates or IDs?
- `path_coverage`: Do returned paths match the user's intent, such as profile, mechanism, association, intervention, or process analysis?
- `evidence_sufficiency`: Are there enough rows, target types, intermediate nodes, relation semantics, scores, definitions, or descriptions to support a professional answer?
- `answerability`: Can the current evidence support a useful answer with clear limitations?

Use another `kg_execute` call when the check says the evidence is not enough. The next query should use a meaningfully different strategy:

- different path type;
- looser topic filtering;
- different start node;
- direct node/property lookup;
- all-path context before topic-filtered context.

Stop exploring when:

- the current evidence can answer the user's core question;
- different path types have already been tried and remain empty or weak;
- the next query would repeat the same relationship pattern;
- the user asked for a quick/simple result.

If logging a sufficiency check, keep it short and use these field names: `enough_to_answer`, `entity_coverage`, `path_coverage`, `evidence_sufficiency`, `answerability`, and `next_search_strategy`.

## User Phrase Mapping

- "明细", "原始证据", "逐行", "不要聚合" -> `answer_evidence_mode=flat_table`
- "详细数据报告", "完整查询结果", "导出报告" -> after `kg_execute`, call `kg_report`
- "多查", "换个路径", "再想想", "结果不够" -> design another Cypher query and call `kg_execute` again
