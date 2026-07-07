# OptimusKG Skill 子智能体

OptimusKG是哈佛团队开源的超大型生物知识图谱，包含190,531 个节点、21,813,816 条边、10 类实体、27 类关系、超 1.1 亿属性值。该项目将 OptimusKG 生物知识图谱集成于agent中，把agent图谱检索能力抽象为可复用的 Skill 和 Python JSON 工具，使上层 Agent 可以通过工具调用完成实体召回、schema 校验、Cypher 安全执行、证据整理和检索报告生成。


该 Skill 包适合接入多智能体系统，作为专门负责 OptimusKG 检索和证据结构化的图谱子智能体。上层 Agent 负责问题理解、路径规划、Cypher 编写和最终回答；本 Skill 负责保证图谱查询安全、结果可信、证据结构统一。

## 核心能力

- 将 OptimusKG 检索能力封装为可被 Agent 调用的 Skill。
- 通过远程只读 KG HTTP 服务执行 Kuzu 查询。
- 在 Cypher 生成前向大模型提供完整 schema contract。
- 支持 Gene、Disease、Drug、Pathway、GO、Phenotype、Anatomy、Exposure 等实体候选召回。
- 基于 `query_skills/*.yaml` 粗召回相关路径示例，辅助大模型设计查询路径。
- 对大模型生成的 Cypher 做只读校验和 schema 合法性校验。
- 将查询结果统一整理为 `evidence_table` 和 `answer_evidence_pack`。
- 支持在证据不足时由上层 Agent 重新设计路径并再次查询。
- 用户需要详细数据时，可生成 Markdown 检索报告。

## 工作流程

```text
用户问题
  -> 上层 Agent 触发 OptimusKG Skill
  -> 大模型抽取 intent / entities / topics / target_types
  -> kg_context 召回实体候选、query skills 和完整 schema
  -> 大模型根据 schema 和候选实体设计可能有意义的图谱路径
  -> 大模型生成只读 Cypher
  -> kg_execute 校验 Cypher 并查询远程 OptimusKG
  -> 工具返回 evidence_table 和 answer_evidence_pack
  -> 大模型基于 KG 证据生成专业回答
  -> 如需详细数据，kg_report 生成 Markdown 报告
```

工具层不会自动替大模型编写 Cypher。它只负责执行和校验大模型生成的只读 Cypher，并把结果整理成稳定格式。

## 工具接口

主入口为：

```bash
python scripts/optimuskg_tool.py <action> --input-json "{...}"
```

支持三个 action。

### `kg_context`

用于 Cypher 生成前的图谱上下文准备。

输入示例：

```json
{
  "question": "阿司匹林对哪些炎症相关通路有作用？",
  "intent": "drug_mechanism",
  "entities": [
    {
      "mention": "阿司匹林",
      "type": "Drug",
      "query_terms": ["aspirin", "acetylsalicylic acid"]
    }
  ],
  "topics": ["inflammation", "prostaglandin"],
  "target_types": ["Pathway", "BiologicalProcess", "Gene"]
}
```

主要输出：

- `entity_candidates`：图谱实体候选。
- `query_entity_ids`：按实体类型整理出的候选 KG ID。
- `query_skills`：粗召回到的查询路径示例。
- `schema_contract`：完整图谱 schema，用于生成合法 Cypher。

### `kg_execute`

用于校验并执行一条只读 Cypher。

输入示例：

```json
{
  "question": "阿司匹林对哪些炎症相关通路有作用？",
  "path_design": [
    {"path": "Drug->Gene", "purpose": "查看药物直接靶点"},
    {"path": "Drug->Gene->BiologicalProcess", "purpose": "查看靶点关联的 GO 生物过程"}
  ],
  "generated_cypher": "MATCH ... RETURN ... LIMIT 100",
  "answer_evidence_mode": "safe_aggregate"
}
```

主要输出：

- `validated_cypher`：校验后的 Cypher。
- `cypher_validation`：Cypher 校验结果。
- `attempted_path_summary`：路径执行概览。
- `evidence_table`：统一结构化证据表。
- `answer_evidence_pack`：给回答大模型使用的聚合证据包。
- `log_path`：后台 JSON 日志路径。

### `kg_report`

用于根据某次查询日志生成 Markdown 数据报告。

输入示例：

```json
{
  "run_id": "20260707_120000_001"
}
```

## 项目结构

```text
optimuskg_skill_pack/
  SKILL.md                         # Skill 主说明，供上层 Agent 读取
  requirements.txt                 # 运行依赖
  references/
    kg_schema_for_llm_full.yaml     # OptimusKG 完整 schema
    workflow.md                    # 详细工作流规则
    cypher_rules.md                # Cypher 生成和安全规则
    answer_rules.md                # 回答生成边界
    retrieval_policy.md            # 何时继续查询
    schema_reference.md            # schema 和本体命名说明
  query_skills/
    *.yaml                         # 生物医学路径查询示例
  scripts/
    optimuskg_tool.py              # JSON CLI 主入口
    runtime_config.py              # 远程 KG 服务和 schema 默认配置
    kg_backend.py                  # 远程 KG backend 工厂
    remote_kg_tools.py             # KG HTTP 查询客户端
    cypher_guard.py                # 只读 Cypher 校验器
    schema_registry.py             # schema 加载和 schema contract 构建
    entity_resolver.py             # 实体候选召回
    query_skills.py                # query skill 粗召回
    result_utils.py                # 证据格式化和聚合
    retrieval_report.py            # Markdown 报告生成
```

## 配置

Skill 默认通过远程只读 KG 服务查询 OptimusKG。服务地址可在 `scripts/runtime_config.py` 中配置，也可以通过环境变量覆盖：

```text
KG_API_BASE_URL=http://your-kg-server:5524
KG_API_TOKEN=optional-token
KG_API_TIMEOUT=120
KG_SCHEMA_PATH=/path/to/kg_schema_for_llm_full.yaml
```

本地 schema 文件仍然是必需的，因为大模型生成 Cypher 前需要了解图谱结构，`cypher_guard` 也需要基于 schema 校验节点、关系和属性是否合法。

## 上层 Agent 集成方式

上层 Agent 推荐按以下顺序调用：

1. 读取 `SKILL.md`。
2. 对用户问题做意图识别、实体抽取、英文检索词重写和目标类型判断。
3. 调用 `kg_context` 获取实体候选、query skills 和完整 schema。
4. 先列出可能有意义的图谱路径，再生成 Cypher。
5. 调用 `kg_execute` 执行只读 Cypher。
6. 如果证据为空、不充分或路径覆盖不足，重新设计路径并再次调用 `kg_execute`。
7. 基于 `answer_evidence_pack` 生成最终回答。
8. 用户明确要求详细数据时，再调用 `kg_report`。

## 安全边界

- 只允许只读 Cypher。
- 拒绝 `CREATE`、`DELETE`、`DROP`、`MERGE`、`SET`、`LOAD`、`COPY`、`IMPORT`、`EXPORT` 等操作。
- 不允许使用不存在的节点类型、关系名或属性名。
- 查询必须有 `LIMIT`。
- 缺失 `evidence_score` 表示图谱未提供分数，不代表 0 分或低可信。

## 注意事项

本仓库不可商用，不包含 OptimusKG 数据库文件和生产部署凭据。图谱服务需要单独部署为只读 HTTP 服务。

KG 结果代表数据库中的关联证据和图谱路径，不等同于医学因果证明或临床建议。
