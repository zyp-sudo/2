# 参考文献

[1] Senger E, Zhang M, van der Goot R, Plank B. Deep Learning-based Computational Job Market Analysis: A Survey on Skill Extraction and Classification from Job Postings[C]//Proceedings of the First Workshop on Natural Language Processing for Human Resources. 2024: 1-15. DOI: 10.18653/v1/2024.nlp4hr-1.1.

[2] Gnehm A, Bühlmann E, Buchs H, Clematide S. Fine-Grained Extraction and Classification of Skill Requirements in German-Speaking Job Ads[C]//Proceedings of the Fifth Workshop on Natural Language Processing and Computational Social Science. 2022: 14-24. DOI: 10.18653/v1/2022.nlpcss-1.2.

[3] Kavas H, Serra-Vidal M, Wanner L. Multilingual Skill Extraction for Job Vacancy-Job Seeker Matching in Knowledge Graphs[C]//Proceedings of the Workshop on Generative AI and Knowledge Graphs. 2025: 146-155.

[4] Wasi A T. HRGraph: Leveraging LLMs for HR Data Knowledge Graphs with Information Propagation-based Job Recommendation[C]//Proceedings of the Workshop on Knowledge Augmented Methods for Natural Language Processing. 2024: 56-62. DOI: 10.18653/v1/2024.kallm-1.6.

[5] Cai B, Xiang Y, Gao L, et al. Temporal Knowledge Graph Completion: A Survey[EB/OL]. arXiv:2201.08236, 2022.

[6] Jiang X, Xu C, Shen Y, et al. On the Evolution of Knowledge Graphs: A Survey and Perspective[EB/OL]. arXiv:2310.04835, 2023.

[7] Vyas M, Chakraborty A, Gupta V. JobMatchAI: An Intelligent Job Matching Platform Using Knowledge Graphs, Semantic Search and Explainable AI[C]//Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics: System Demonstrations. 2026: 526-535. DOI: 10.18653/v1/2026.acl-demo.52.

[8] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks[C]//Advances in Neural Information Processing Systems. 2020, 33: 9459-9474.

[9] Es S, James J, Espinosa Anke L, Schockaert S. RAGAs: Automated Evaluation of Retrieval Augmented Generation[C]//Proceedings of the 18th Conference of the European Chapter of the Association for Computational Linguistics: System Demonstrations. 2024: 150-158. DOI: 10.18653/v1/2024.eacl-demo.16.

[10] Krishna S, Krishna K, Mohananey A, et al. Fact, Fetch, and Reason: A Unified Evaluation of Retrieval-Augmented Generation[EB/OL]. arXiv:2409.12941, 2024.

[11] Li C, Flanigan J. RAC: Efficient LLM Factuality Correction with Retrieval Augmentation[C]//Findings of the Association for Computational Linguistics: EMNLP 2025. 2025: 25145-25159. DOI: 10.18653/v1/2025.findings-emnlp.1370.

[12] FastAPI. FastAPI Documentation[EB/OL]. https://fastapi.tiangolo.com/.

[13] Neo4j. Neo4j Documentation[EB/OL]. https://neo4j.com/docs/.

[14] Elastic. Elasticsearch Reference[EB/OL]. https://www.elastic.co/guide/en/elasticsearch/reference/.

[15] Zilliz. Milvus Documentation[EB/OL]. https://milvus.io/docs/.

[16] Docker. Docker Compose Documentation[EB/OL]. https://docs.docker.com/compose/.

# 附录A 主张与证据对照

本附录把说明书中的关键主张拆解为“主张—证据—边界—状态”四项，避免将工程可运行性、规则回归结果和人工评测结果混为一谈。状态分为“已支持”“有限支持”“待验证”和“不支持”四级。只有证据可复现、口径一致且通过规定评测门槛时，主张才能升级。

| 编号 | 主张 | 主要证据 | 适用边界 | 状态 |
|---|---|---|---|---|
| A-01 | 系统形成从多源岗位数据到图谱、匹配和解释的可运行链路 | 仓库代码、启动脚本、健康检查、前端主流程与接口记录 | 证明工程链路可运行，不等于算法效果领先 | 已支持 |
| A-02 | 当前竞赛演示快照包含546条岗位 | 冻结快照、评测清单和前端统计口径 | 必须注明统计时间和“演示快照”，不得与累计ETL规模混写 | 已支持 |
| A-03 | 当前演示口径形成156个标准岗位族和1130条图谱关系 | 图谱摘要、接口返回与冻结版本清单 | 数字随数据版本变化，引用时必须绑定版本 | 已支持 |
| A-04 | 系统接入4个官方招聘渠道用于竞赛演示 | 来源注册表、采集清单和原始链接 | 仅指竞赛展示口径；其他历史来源需另行说明 | 已支持 |
| A-05 | 确定性规则链路具备稳定性 | 165条确定性回归用例 | 仅证明规则没有回归，不代表生产准确率 | 已支持 |
| A-06 | 技能抽取具备初步有效性 | 24条单标注者holdout中12条技能样本，F1=0.8125 | 样本小、单标注者、诊断性结果 | 有限支持 |
| A-07 | 岗位分类达到可部署水平 | 同一holdout中12条分类样本，准确率0.6667 | 样本和结果均不足以支持生产级主张 | 不支持 |
| A-08 | 当前混合检索优于基线 | 546条冻结快照上的统一评测管线与诊断输出 | 旧qrels大部分失效，正式指标为null，须完成双人标注与仲裁 | 待验证 |
| A-09 | 岗位技能需求可进行历史演化分析 | 月度聚合数据、岗位版本差异和趋势接口 | 仅表示历史对比，不表示未来预测 | 已支持 |
| A-10 | 生产级RAG工程闭环已经完成 | ES/Milvus/Neo4j 多阶段召回、RRF、引用、阻断、审计与索引生命周期 | 正式双人标注和生产效果指标尚未完成 | 支持工程实现，不支持正式效果数值 |
| A-11 | 匹配结果具备证据回查能力 | 命中技能、缺失技能、来源标识、规则分和复核状态 | 解释质量仍需人工评测，低置信度结论不得自动决策 | 有限支持 |
| A-12 | 扫描件简历OCR已生产可用 | 当前文本型PDF/DOCX解析链路 | 扫描件OCR、版面恢复和困难样本评测尚未完成 | 不支持 |

主张升级遵循三条规则：第一，演示数字必须绑定冻结版本和生成时间；第二，规则回归、人工标注和线上表现分别报告；第三，任何“领先、显著提升、生产可用”等强表述，必须由双人标注、统一基线、可复现脚本和失败案例共同支撑。

# 附录B 核心指标定义

## B.1 数据与图谱指标

| 指标 | 定义 | 计算口径 | 注意事项 |
|---|---|---|---|
| 有效岗位数 | 通过去重、质量门禁并进入指定快照的岗位记录数 | 对冻结版本内有效record_id计数 | 不与历史累计ETL规模相加 |
| 去重率 | 被识别为重复并归并的输入记录数占原始输入记录数比例 | duplicate_count / raw_count | 需说明主键去重与文本近重复策略 |
| Schema完整率 | 关键字段非空项占关键字段总项的比例 | non_empty_required_fields / all_required_fields | 覆盖率不是抽取准确率 |
| 高质量记录占比 | 质量等级达到A或B的记录数占有效记录数比例 | count(A,B) / valid_count | 阈值和扣分规则应版本化 |
| 图谱节点数 | 指定版本中岗位、技能、能力等节点的去重总数 | 按node_id去重计数 | 必须报告节点类型分布 |
| 图谱关系数 | 指定版本中有效关系边总数 | 按edge_id或主键组合计数 | 同一事实的不同时间版本需按规则处理 |
| 来源可追溯率 | 可回查到source_id、source_url和采集时间的事实占比 | traceable_facts / all_facts | 无有效URL的事实应降级或拦截 |

## B.2 抽取、分类与匹配指标

技能抽取使用精确率、召回率和F1。设TP为正确抽取技能数，FP为错误抽取技能数，FN为漏抽技能数，则 Precision=TP/(TP+FP)，Recall=TP/(TP+FN)，F1=2×Precision×Recall/(Precision+Recall)。岗位分类准确率为分类正确样本数除以分类样本总数。报告这些结果时同时给出样本量、类别分布、标注者数量和置信区间，禁止只给百分比。

匹配评分用于排序和差距诊断，不直接等同于“录用概率”。系统当前把技能命中、能力维度、经历、教育等信号规范化后加权融合，并保留命中证据和缺口项。评分权重与阈值属于待校准参数；在校准完成前，报告中应把总分称为“匹配分”或“适配度”，不得解释为真实成功率。

## B.3 检索与RAG指标

| 指标 | 定义 | 用途 |
|---|---|---|
| Precision@10 | 前10个结果中相关结果数/10 | 衡量头部结果纯度 |
| Recall@10 | 前10个结果中命中的相关结果数/该查询全部相关结果数 | 衡量相关岗位覆盖 |
| F1@10 | Precision@10与Recall@10的调和平均 | 综合衡量头部准确与覆盖 |
| MRR@10 | 第一个相关结果名次倒数，前10无相关结果时为0 | 衡量首个有效结果到达速度 |
| nDCG@10 | 使用分级相关性增益和位置折损计算的归一化累计增益 | 衡量排序质量 |
| Context Relevance | 检索上下文对问题的相关程度 | 诊断检索模块 |
| Faithfulness | 生成结论可由所给证据支持的比例 | 诊断幻觉与越界生成 |
| Citation Coverage | 带有效来源标识的可核查主张占比 | 衡量证据绑定完整度 |
| Abstention Accuracy | 证据不足时正确拒答或转人工的比例 | 衡量安全降级能力 |

当前546条冻结快照评测的正式指标保持为空，是因为旧qrels与现快照不一致，且双人独立标注和仲裁尚未完成。现有诊断数值只能验证评测管线是否可运行，不能用于证明方法优越性。

## B.4 系统质量指标

系统性能至少报告P50/P95响应时间、吞吐量、错误率、超时率和资源占用；并发测试需注明硬件、数据版本、持续时间、并发模型和预热策略。兼容性报告应覆盖主流浏览器、常见分辨率和键盘可访问路径。安全测试应覆盖鉴权绕过、越权、上传文件类型与大小限制、敏感信息日志泄漏以及过期令牌处理。

# 附录C 技术组件审查与成熟度

成熟度采用五级定义：M0为概念；M1为原型；M2为可演示；M3为工程可用；M4为经规模化与生产验证。等级只描述当前仓库证据，不代表组件本身的行业成熟度。

| 组件 | 当前实现 | 主要证据 | 成熟度 | 关键缺口 |
|---|---|---|---|---|
| React前端 | React 19、TypeScript、Vite、Express网关 | 前端源码、页面与构建脚本 | M3 | 需持续补充端到端与无障碍回归 |
| FastAPI业务服务 | 岗位、图谱、评估、检索与管理接口 | 路由、OpenAPI、健康检查 | M3 | 需强化生产配置、限流和观测 |
| Java分析引擎 | 图谱查询、历史演化、规则匹配等分析接口 | JDK 21源码与内部API | M2-M3 | 需统一错误码、契约测试和容量基线 |
| MySQL | 用户、岗位、评估等结构化数据 | Schema、同步脚本、运行态健康检查 | M3 | 需补生产备份恢复演练 |
| Elasticsearch | 全文搜索与聚合 | 索引导出、同步脚本、检索接口 | M3 | 需明确分词、索引版本和重建流程 |
| Neo4j | 岗位—技能—能力属性图 | 节点/边文件、Cypher导入与查询 | M3 | 需完善约束、版本迁移和图谱质量抽检 |
| Milvus | 人才向量写入、相似召回与图谱证据拼接 | 向量服务和API | M2-M3 | 需验证嵌入模型、召回效果和容量 |
| 多源采集与ETL | 多适配器、统一Schema、去重和质量评分 | 采集脚本、manifest、质量报告 | M3 | 需加强来源合规记录和失败重放 |
| 新岗位发现 | 规则样例与候选生成原型 | discoveries样例、岗位定义模板 | M1-M2 | 需完成聚类/增长检测与人工评测 |
| 简历解析 | 文本型PDF/DOCX解析与结构化抽取 | 解析接口与样例流程 | M2 | 扫描件OCR、复杂版式和困难样本不足 |
| 可解释匹配 | 规则分、命中/缺失技能、维度分与证据 | Java/Python匹配服务与界面 | M2-M3 | 评分校准、解释正确性和公平性评测不足 |
| 轻量证据检索 | 确定性检索、来源引用、低置信度拦截 | competition_rag服务与回归 | M2 | 需扩展正式标注与端到端评测 |
| 生产级RAG | 图谱+全文+向量的受控生成 | 完整编排、sourceIds 强制绑定、索引生命周期与诊断评测 | 已完成工程闭环 | 正式双人标注和生产效果指标待完成 |
| 大模型适配 | 多供应商配置与本地模型接口 | AI Hub配置、可选DeepSeek hook | M2 | 需补模型路由、成本、降级和安全审计 |
| JWT认证鉴权 | Bearer/Cookie校验、会话互斥和角色依赖 | 安全模块与路由依赖 | M3 | 必须替换开发密钥并补密钥轮换 |
| Docker Compose | 本地基础设施编排 | Compose文件与启动脚本 | M3 | 需补生产编排、密钥管理与灾备 |
| 评测体系 | 冻结快照、统一运行器、诊断输出与标注模板 | 546证据包、165回归、双人标注模板 | M2 | 正式qrels、双人标注、仲裁和统计检验未完成 |

综合判断：TalentMatch已形成可演示且局部工程可用的全链路系统，强项在于数据治理、图谱组织、规则匹配和证据边界意识；当前不宜宣称生产级算法领先。下一阶段应优先完成评分校准、正式双人评测、扫描件解析、生产级RAG闭环和隐私合规审查，再考虑扩展规模或强化宣传性指标。
