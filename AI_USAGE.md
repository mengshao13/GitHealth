# AI_USAGE.md · AI 使用记录

## Hermes Agent 使用情况

- 工具：Hermes Agent v0.23.4（Windows 桌面版），开发全程由 Hermes 执行分析、编码、终端操作、测试与修复。
- 会话模型：qwen4-max（custom provider）——用于代码生成与推理。
- **应用内 AI 模块（阶段11）未接入任何真实模型**：默认返回明确标注 `source=mock` 的示例；用户自行配置 `AI_API_KEY/AI_BASE_URL/AI_MODEL` 后才调用 OpenAI 兼容接口。不存在"假装已接入"的情况。
- 使用的 Hermes 能力：terminal（bash/PowerShell）、文件读写/patch、web 无关（未联网检索）、browser_exec（真实浏览器截图验收）、computer_use（仅只读 list_apps 能力探针）、skills（approval-gated-development、computer-use）、memory（环境经验）。

## AI 参与的开发环节

环境检查与架构分析、全部后端模块（GitHub 客户端/四检测器/评分/调度/API）、全部前端组件与样式、171 项测试、五份文档、缺陷定位与修复。

## 人工验证方式（人工审批模式）

- 每个步骤执行前展示：阶段/步骤号、目标、操作、文件清单、命令、依赖、风险、验收标准；经用户明确"确认执行"后才执行。
- 两次审批等待超时 → **未视为同意**，停止并等待（有记录）。
- 阶段边界提交 Git（8 次提交，信息含阶段与验证结果）；`git ls-files` 确认 .venv/node_modules/dist 未入库。
- 功能完成以真实运行为准：pytest 171 项、npm run build、真实仓库扫描、浏览器交互实测、桌面/移动端截图视觉验收。
- 危险操作（force kill 进程）经用户单独批准。

## 实际发生的错误与修正记录（全部真实，无编造）

1. **工具链脱敏误伤代码**：写入载荷中 `critical_secret_warning: bool` 被传输层当作"密钥:值"替换为 `: ***`；测试 fixture 中虚构 Stripe 风格密钥被替换为 `sk_live...3456`（触发占位符规则致 3 个测试假失败）。显示层仍显示原文，靠**字符码点检查**确证磁盘真实内容。修正：字段改名 `critical_key_warning`；fixture 改分段拼接常量 + f-string；编辑脚本用 chr() 构造。已存入长期记忆。
2. **GitHub API 形态假设错误**：`/commits/{ref}` 真实返回单个提交对象（dict），离线 Mock 按 list 编写 → 真实扫描 KeyError: 0（HTTP 500）。修正：兼容 dict/list 双形态 + 2 个新测试。教训：离线 Mock 必须对照真实 API 文档/冒烟验证。
3. **系统代理导致持续限流**：httpx `trust_env=True` 读取 Windows 系统代理（v2rayN），出口为配额耗尽的共享 IP；`/rate_limit` 与实际请求走不同出口造成"有剩余却 429"的假象。对照实验（trust_env True/False 各 3 次）定位。修正：新增 `GITHUB_TRUST_ENV`（默认 false 直连）。
4. **Windows 后台进程孤儿**：`npm run dev` 被 kill 后 vite 子进程存活，占用端口并持管道 → kill 调用挂起 420s、再次启动静默漂移 5174。修正：node 直启 `vite.js --strictPort`；`taskkill /PID /T /F` 清理两棵孤儿树；验证 kill 即时返回、端口干净。
5. **测试 fixture 设计缺陷**：Windows"无跨平台证据"用例包含 main.py（其本身即跨平台证据），期望值错误。修正 fixture 与期望总分，并加注释说明。

6. **区间去重漏判反向包含**：新增 SEC-009 裸值规则后，赋值规则 SEC-003 的大区间包含已接受的小区间，但原去重只查"端点落入"，导致同一密钥被计两次（评分测试抓出）。修正为标准区间重叠判定（双向包含），并调整规则顺序使上下文规则优先。

## Vibe Coding 提示词附录（邮件要求 4 可选加分项）

本项目采用"说明书驱动 + 逐步审批"模式，核心提示词结构：

1. **总纲**：完整开发说明书（18 部分：背景/审批规则/目录/架构/视觉规范/检测模块/API/评分/阶段计划/测试/交付），作为唯一需求来源。
2. **每步审批提示词**：展示阶段/步骤号、目标、操作、文件清单、命令、依赖、风险、验收标准 → 用户回复"确认执行"后才动手；沉默不视为同意。
3. **迭代反馈提示词**：用户发标注截图（红框圈注）+ 自然语言要求（如"标题再大一点，字体渐变科技感""悬浮放大""检测记录放右上角"），AI 定位→修改→真实浏览器验证→截图回报。
4. **质量约束提示词**：所有测试必须真实运行；密钥只脱敏；未实现功能必须文档标注；AI 建议未接模型必须标 Mock。

运行/报告/交互截图见 `docs/screenshots/`。

## 密钥安全声明

- 开发全程未在聊天中接收任何真实密钥；GITHUB_TOKEN/AI_API_KEY 由用户自行放入 gitignore 的 .env。
- 测试全部使用虚构密钥；敏感检测模块不验证、不调用、不记录完整密钥。
