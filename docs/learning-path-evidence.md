# 学习路径、课程资源与学习成效证据链

## 已实现能力

- 从最近一次匹配结果读取缺失技能、权重、能力维度、前置依赖和岗位要求来源；
- 先按依赖深度和阻塞关系排序，再生成“基础补足—工程实践—综合复评”三阶段任务；
- 持久化培养方案、任务状态、完成时间、总体进度和阶段复评记录；
- 阶段复评记录基线分、复评分、差值、目标分、成果证据、评估人和观察时间；
- 没有完成任务或没有成果证据时，服务拒绝登记学习成效。

相关接口：

```text
GET   /api/hr/development-plans
POST  /api/hr/development-plans
PATCH /api/hr/development-plans/:id
POST  /api/hr/development-plans/:id/reviews
GET   /api/hr/learning-resources/search?q=Kubernetes
```

## 课程资源检索

实时目录适配器使用 Microsoft Learn Platform API。部署时需配置：

```text
MICROSOFT_LEARN_API_TOKEN=<Microsoft Entra access token>
MICROSOFT_LEARN_API_URL=https://learn.microsoft.com/api/v1/modules
```

访问令牌应使用 Microsoft Learn 的 `.default` 或 `PublicContent.Read.All` 权限范围。未配置令牌、目录不可用或没有实时匹配结果时，接口返回经过筛选的官方教程清单，并将模式明确标记为 `curated_fallback`，不能写成实时检索成功。接口依据 Microsoft Learn Platform API 官方说明实现：<https://learn.microsoft.com/en-us/training/support/integrations-learn-platform-api-catalog-endpoints-developer-reference>。

## 评测边界

当前 5 项学习路径单元测试覆盖依赖排序、阶段生成、证据门禁、资源兜底和实时目录响应解析。仓库尚无长期真实培养样本，因此只能报告个体任务完成率和同版本复评分数变化，不能把分数提升归因为某门课程，也不能宣称学习路径具有普遍有效性。
