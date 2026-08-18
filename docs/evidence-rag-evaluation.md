# 证据 RAG 索引、召回与忠实度评测

## 当前实现

岗位文档 RAG 的工程闭环已经接入：

- 文档按可配置窗口和重叠量确定性切分，生成稳定的 `document_id`、`entity_id` 和 `chunk_id`；每个分块保留来源、URI、文档版本、索引版本、内容哈希、岗位和技能实体 ID。
- Elasticsearch 的 `job_evidence_index` 是岗位文本和证据材料的权威全文索引；增量写入会替换同一文档的旧分块，整库重建使用版本化物理索引并原子切换读别名。
- Milvus 使用独立的 `talent_evidence` 集合进行语义召回，与人才画像集合隔离，避免把候选人相似度误用为事实证据。
- Neo4j 只用于岗位—技能关系扩展和来源关系清理，不作为无文本证据时的单独发布依据。
- 召回采用 Neo4j 查询扩展、Elasticsearch BM25 和 Milvus 向量召回，再以 RRF 融合；响应包含逐阶段状态、耗时、命中来源和稳定引用 ID。
- 删除操作同步清理 Elasticsearch 分块、Milvus 向量和 Neo4j 中带文档来源标记的关系；索引清单记录当前版本和文档内容哈希。

API：

- `POST /api/competition/rag/documents/index`：增量索引。
- `POST /api/competition/rag/documents/rebuild`：全量重建。
- `DELETE /api/competition/rag/documents/{document_id}`：删除同步。
- `POST /api/competition/rag/retrieve`：混合召回。
- `POST /api/competition/rag/generate`：证据约束生成与无据阻断。

命令行可使用 `scripts/manage_job_document_rag.py`。写入前建议先运行：

```powershell
python scripts/manage_job_document_rag.py index documents.json --index-version 2026-08-14 --dry-run
```

运行 `scripts/evaluate_evidence_rag.py` 会同时计算检索 Recall@K、MRR@K、nDCG@K，以及引用覆盖率、引用可解析率、引用相关精确率、有据发布率、无据发布率和正确拒答率。

当前随仓库提供的 `rag_evaluation_v1.json` 是开发者构造的合成回归集，只用于确认多阶段检索、引用和拦截逻辑没有回退。报告状态必须保持为“仅合成回归（synthetic_regression_only）”，不能把其中数值写成生产准确率。

Milvus 使用独立的 `talent_evidence` 集合，避免把人才相似度结果误当成声明证据。可先运行 `scripts/sync_rag_evidence_to_milvus.py --dry-run` 检查同步规模，再在 Milvus 可连接时去掉 `--dry-run` 完成写入。

岗位文档真实索引的检索评测使用 `scripts/evaluate_job_document_rag.py`。数据模板位于 `data/benchmarks/job_document_rag_qrels_template.json`，报告包含 Recall@K、Precision@K、MRR@K、nDCG@K、Hit Rate@K、端到端平均延迟、P50 和 P95，以及各检索阶段的降级状态。报告同时固化数据集 SHA-256 和索引版本，避免评测集与线上索引错配。

正式评测需使用 `rag_evaluation_annotation_template.csv` 组织至少两名独立标注者，完成来源相关性判定和分歧仲裁，并达到评测脚本配置的最小样本数。只有数据集元数据同时声明 `gold_standard=true`、独立标注人数不少于 2 且样本规模达标时，脚本才输出 `formal_metrics`。

岗位文档实时检索评测还要求 `adjudicated=true`。在金标准、双人标注、仲裁和最小样本数四项条件同时满足前，评测脚本只输出 `diagnostic_metrics`，不会把合成回归或未审核 qrels 表述为生产准确率。
