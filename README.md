# GitHealth · Git 仓库接入体检工具

> 仓库地址：https://github.com/mengshao13/GitHealth · 48 小时实战题交付

输入公开 GitHub 仓库地址，自动完成静态检测，生成可视化的**接入体检报告**与**接入就绪度评分**。

> 它不是普通的仓库信息查询页：具备数据获取、静态分析、规则风险检测、加权评分、统一报告与可视化能力，并提供可选的 AI 整改建议（未配置模型时明确标注 Mock）。

## 功能说明

- **仓库数据获取**：GitHub REST API 读取元数据、默认分支、最新 Commit SHA、Git Tree 与文本文件（contents API，base64）。
- **四大检测维度**：
  1. 项目完整度：README 四要素（介绍/安装/启动/使用）、依赖清单、启动配置；按语言与项目类型判断，库项目不误判。
  2. Windows 脚本兼容性：`.bat/.cmd/.ps1/.vbs` 识别；存在脚本≠不兼容，缺跨平台证据才升级提醒。
  3. 硬编码路径：Windows/Linux/macOS 绝对路径正则检测，输出文件与行号；防误判 URL、模板占位、正常路径拼接。
  4. 敏感信息：疑似 API Key、AWS Key、Bearer Token、私钥标识、硬编码密码、数据库凭据、被跟踪的真实 `.env`；**命中一律脱敏，不验证不调用任何密钥**。
- **评分与报告**：满分 100 的加权评分（逐项可解释）、四级等级、统一 JSON 报告、风险清单与整改建议。
- **前端**：React + Vite + Recharts，浅色专业风格；评分圆环、五维进度条、图表、风险筛选分页、SHA 复制、JSON 导出、重新扫描、加载/错误/空/部分扫描状态、响应式。
- **更新跟踪**：报告记录扫描时 Commit SHA；同仓库+同 SHA+同规则版本重复扫描复用缓存（`cache_hit` 标记）。

## 技术架构

前后端分离（详见 [docs/architecture.md](docs/architecture.md)）：

- 前端：React 19 + Vite 7 + Recharts 3（`frontend/`）
- 后端：Python 3.12 + FastAPI + httpx + Pydantic v2（`backend/`）
- 测试：Pytest（171 项离线测试）+ `npm run build`
- 数据：GitHub REST API（仅 https://github.com，防 SSRF）

## 目录结构

```
GitHealth/
├── backend/
│   ├── main.py               # FastAPI 入口与路由
│   ├── requirements.txt
│   ├── .env.example          # 环境变量示例（GITHUB_TOKEN / GITHUB_TRUST_ENV / AI_*）
│   ├── core/                 # config / github_client / scorer
│   ├── analyzers/            # completeness / windows_check / path_check / secret_check
│   ├── schemas/report.py     # 统一报告与 AI 建议模型
│   ├── services/             # scan_service / ai_advisor
│   └── tests/                # 8 个测试文件
├── frontend/
│   ├── src/components/       # 9 个组件
│   ├── src/pages/            # Home / Report
│   ├── src/services/api.js
│   └── vite.config.js        # 5173 端口，/api 代理到 8000
├── docs/                     # architecture / detection_rules / testing
├── README.md
├── AI_USAGE.md
└── .gitignore
```

## 环境要求

- Windows / macOS / Linux（本项目在 Windows 11 开发验证）
- Python 3.10+（推荐 3.12；Windows 多版本共存时用 `py -3.12`）
- Node.js 20.19+（本项目用 24.x）
- Git

## 安装步骤

```bash
# 后端
cd backend
py -3.12 -m venv .venv            # Windows；其他系统用 python3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# Linux/macOS: .venv/bin/python -m pip install -r requirements.txt

# 前端
cd ../frontend
npm install
```

可选配置：复制 `backend/.env.example` 为 `backend/.env`，按需填写 `GITHUB_TOKEN`（提升 API 配额至 5000/小时）与 `AI_*`（启用真实 AI 建议）。**密钥只放 .env，不要提交。**

## 启动步骤

```bash
# 后端（backend/ 目录）
.venv/Scripts/python.exe -m uvicorn main:app --port 8000

# 前端（frontend/ 目录，推荐 node 直启，避免 Windows 下 npm 包装产生孤儿进程）
node node_modules/vite/bin/vite.js --port 5173 --strictPort
```

打开 http://localhost:5173 ，输入 `https://github.com/owner/repository`，点击"开始体检"。
API 文档：http://localhost:8000/docs

## 使用说明

1. 首页输入公开仓库地址（Enter 或按钮提交；格式错误即时提示）。
2. 扫描为同步执行，页面显示"正在扫描"（不伪造进度百分比）。
3. 报告页查看：仓库信息（SHA 可复制）、评分圆环与五维构成、图表、四维检测卡片、风险详情（等级/类别筛选+分页）、整改建议。
4. 高危密钥触发独立红色警告，等级最高评"需要整改"，不被高分抵消。
5. 可导出 JSON、重新扫描；同 SHA 重复扫描命中缓存（`cache_hit=true`）。
6. "生成 AI 建议"：未配置模型时返回明确标注的 Mock 示例；配置后调用 OpenAI 兼容接口，来源徽章区分展示。

## 检测规则与评分

规则全表见 [docs/detection_rules.md](docs/detection_rules.md)。测试 fixture 可用行内 `githealth:allow` 标注豁免（审计可见，未标注内容照常检测）。评分权重：

| 维度 | 满分 | 规则摘要 |
|---|---|---|
| 项目完整度（README） | 20 | 20 × 四要素具备数/4；缺失 0；未读取 8 |
| 依赖与启动配置 | 25 | 依赖 present 15 / unknown 8 / missing 0；启动 present 10 / unknown 4 |
| Windows 兼容性 | 15 | 每脚本 −3（最多 −9）；缺跨平台证据再 −6 |
| 路径规范性 | 10 | 中危 −1/条、低危 −0.5/条 |
| 敏感信息安全 | 30 | 高危 −10/条、中危 −4/条 |

等级：≥90 接入就绪 · 75–89 基本就绪 · 60–74 需要整改 · <60 高风险。
**扫描失败不打分；部分扫描打分但标注"仅供参考"；未完成扫描不等于没有风险。**

## 更新跟踪设计

- **怎么发现更新**：每次扫描先取默认分支最新 Commit SHA，与缓存中该仓库历史报告的 SHA 比对；SHA 变化即代表仓库有更新。
- **怎么避免全量重算**：SHA 未变且规则版本（rules_version）未变 → 直接复用缓存报告（cache_hit=true），不再读取文件；规则版本升级则缓存自动失效。增量扫描（比对两次 Git Tree，只扫新增/修改文件、清理已删除文件的旧风险）为 P2 设计方案，当前未实现，特此标注。
- **报告如何标注所基于的 commit**：每份报告携带 commit_sha（扫描时最新提交）、rules_version、scanned_at 三个字段，前端报告页与导出 JSON 均可见。
- **失败或限流时怎么兜底（已实现）**：
  1. 扫描前预检剩余配额（/rate_limit 不消耗核心配额）；
  2. 配额不足时优先扫描关键文件（README/依赖清单/.env），其余跳过并在报告注明；
  3. 文件读取中途限流立即停止后续读取，降级为部分扫描并说明原因；
  4. 元数据/Tree 限流且重置时间 ≤30 秒时自动等待重试一次；
  5. 限流错误信息携带配额重置时间（如"配额将于 19:22 重置"）。

## 项目局限性

- 纯静态规则检测，无语义/运行时分析；密钥检测基于模式匹配，存在误报/漏报可能，命中需人工确认。
- 匿名 GitHub API 限流 60 次/小时（按出口 IP）；大仓库受 1000 文件/1MB 限制，可能为部分扫描。
- 同步扫描，超大仓库耗时较长；内存缓存重启后失效；不支持私有仓库。
- README 要素识别为启发式（中英文特征），非语义理解。

## 后续规划

- P2：真正的增量扫描、历史报告对比、深色主题、扫描异步化、前端分包优化。
- 规则持续扩充（更多密钥模式、更多语言生态）。

## 免责声明

静态检测结果仅供参考，不构成安全保证；请仅扫描你有权访问的公开仓库。工具不执行被扫描仓库的任何代码。
