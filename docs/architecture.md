# GitHealth 架构说明

## 总体结构

前后端分离，同步扫描 MVP（不引入 Redis/Celery/数据库）。

```
浏览器 (React 19 + Vite + Recharts)
   │  fetch /api/*（开发期 Vite 代理 → 8000）
   ▼
FastAPI (backend/main.py)
   ├── POST /api/scan          → services/scan_service.run_scan
   ├── GET  /api/scan/{id}     → 内存报告缓存（最近 100 份）
   ├── POST /api/advice        → services/ai_advisor.get_ai_advice
   └── GET  /health
   ▼
scan_service 编排：
   URL 校验 → 元数据 → Commit SHA → [SHA 缓存命中?] → Git Tree
   → 文件选择(优先级排序/限额) → 读取(contents API, base64)
   → 四大 analyzers → 风险汇总 → scorer 评分 → ScanReport
   ▼
core/github_client (httpx)  →  https://api.github.com（只读）
```

## 模块职责

| 模块 | 职责 |
|---|---|
| `core/config.py` | 集中配置：限额、超时、CORS、GITHUB_TOKEN/GITHUB_TRUST_ENV/AI_*（仅环境变量） |
| `core/github_client.py` | URL 防 SSRF 解析、REST 只读客户端、错误分类（404/403/429/5xx/超时/网络）、二进制/大小跳过 |
| `core/scorer.py` | 五维加权评分（逐项 basis 可解释）、等级、高危密钥封顶 |
| `analyzers/completeness.py` | README 四要素、依赖清单、启动配置；语言感知 unknown |
| `analyzers/windows_check.py` | Windows 脚本识别 + 跨平台证据判断 |
| `analyzers/path_check.py` | 硬编码路径正则（6 规则）、防误判、单文件封顶 |
| `analyzers/secret_check.py` | 8 条敏感规则、脱敏、占位符过滤、.env 文件级判定 |
| `schemas/report.py` | Pydantic 统一报告（16+ 字段）、风险、维度分、AI 建议模型 |
| `services/scan_service.py` | 扫描编排、文件选择策略、SHA 缓存、内存报告缓存 |
| `services/ai_advisor.py` | 脱敏 prompt、OpenAI 兼容调用、Mock 标注、失败降级 |

## 数据流与安全边界

1. **SSRF 防护**：仅接受 `https://github.com/owner/repo`（拒绝其他主机/协议/端口/内嵌凭据/子路径）；API 基址固定 `https://api.github.com`；不跟随重定向。
2. **只读不执行**：不执行仓库代码、不安装依赖、不运行脚本；文件内容仅做静态正则/结构分析。
3. **限额**：≤1000 文件、单文件 ≤1MB、请求 15s/读取 10s；二进制扩展名 + NUL 字节双重跳过；Tree truncated → 部分扫描。
4. **密钥安全**：命中值脱敏（前4后2+星号）后才进入报告/前端/AI prompt；模块零日志；Token 仅环境变量，不进前端与日志；`.env.example/.sample/.template` 不判泄露。
5. **代理控制**：`GITHUB_TRUST_ENV` 默认 false（直连），避免 Windows 系统代理指向配额耗尽的共享出口。
6. **错误分类**：GitHubError.kind → HTTP 422/404/429/403/502/504，前端展示中文原因。

## 缓存设计

- 报告缓存：内存 dict，scan_id → ScanReport，上限 100（FIFO 淘汰），重启失效。
- SHA 复用：取得最新 SHA 后，匹配 full_name + commit_sha + rules_version + status=completed → 返回原报告并置 `cache_hit=true`。
- 增量扫描（树比对）为设计方案，未实现（见 README）。

## 前端结构

- 状态集中于 `App.jsx`（view/report/scanning/error），无路由库。
- `services/api.js` 封装 fetch 与错误 detail 提取。
- 组件：Navbar / RepoInput / RepoInfo / ScoreCard / ScoreBreakdown / ReportChart / CheckResults / RiskList / RecommendationPanel。
- 设计系统：`index.css` CSS 变量统一色板（#F7F8FA/#FFFFFF/#1F2937/#6B7280/#2563EB/#16A34A/#F59E0B/#DC2626/#E5E7EB），响应式断点 900/640px。
- 图表数据全部来自真实报告；无风险时显示空状态，不渲染假数据。

## 测试策略

离线优先：GitHub 客户端用 httpx MockTransport，API 用 FakeClient + TestClient，评分/分析器用本地 fixture。真实网络验证作为独立步骤（3 个公开仓库实测，见 docs/testing.md）。
