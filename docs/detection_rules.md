# GitHealth 检测规则与评分细则

规则版本：`1.2.0`（core/config.py RULES_VERSION）。规则变化须递增版本号，使 SHA 缓存失效。

## 一、项目完整度（analyzers/completeness.py）

| 规则 | 等级 | 触发条件 | 整改建议 |
|---|---|---|---|
| COMP-001 | 中危 | 根目录无 README（大小写不敏感，含 .md/.rst/.txt） | 添加含四要素的 README |
| COMP-002 | 低危 | README 缺少要素：项目介绍/安装/启动/使用（中英文特征正则） | 补充缺失要素 |
| COMP-003 | 中危 | 主要语言属包管理生态（Python/JS/TS/Java/Go/Rust/PHP 等）但无依赖清单 | 添加依赖清单 |
| COMP-005 | 低危 | 无任何启动证据（入口文件/scripts/Dockerfile），可能是库项目 | 补充入口或启动说明 |

- 依赖清单识别：requirements.txt、pyproject.toml、Pipfile、package.json、pom.xml、go.mod、Cargo.toml、composer.json（扩展：setup.py、setup.cfg、Gemfile）。
- 启动证据：main.py/app.py/manage.py/server.py（扩展 wsgi/asgi）、package.json scripts、Dockerfile、docker-compose/compose。
- README 存在但内容未读取 → unknown（不惩罚为缺失）。
- 非包管理语言缺清单 → unknown，不报 COMP-003。

## 二、Windows 脚本（analyzers/windows_check.py）

| 规则 | 等级 | 触发条件 |
|---|---|---|
| WIN-001 | 低危 | 每个 .bat/.cmd/.ps1/.vbs 文件（大小写不敏感，精确扩展名匹配） |
| WIN-002 | 中危 | 存在 Windows 脚本且无跨平台启动证据（.sh/Makefile/Docker/Python 入口/package.json） |

**原则：存在 Windows 脚本不直接判定项目不兼容；永不产生高危。**

## 三、硬编码路径（analyzers/path_check.py）

| 规则 | 等级 | 模式 |
|---|---|---|
| PATH-001 | 中危 | `X:\Users\...`（含源码双反斜杠转义） | <!-- githealth:allow 规则示例 -->
| PATH-002 | 低危 | `X:\Windows\...` / Program Files / ProgramData | <!-- githealth:allow 规则示例 -->
| PATH-003 | 中危 | 其他盘符绝对路径 `X:\...` | <!-- githealth:allow 规则示例 -->
| PATH-004 | 中危 | `/home/<user>/...` |
| PATH-005 | 中危 | `/Users/<user>/...`（macOS） |
| PATH-006 | 低危 | `/root/...` | <!-- githealth:allow 规则示例 -->

防误判：
- URL 中的路径不报（前置字符为字母/数字/斜杠/点等被_lookbehind_排除）；
- `os.path.join`/pathlib 正常拼接无绝对字面量，天然不命中；
- 模板占位（`{user}`、`$USER`、`%VAR%`、`<name>`）不报；
- lock 文件与 .min.js/.map 跳过；单文件命中上限 50；
- 同一位置高优先级规则命中后不叠加通用规则。

## 四、敏感信息（analyzers/secret_check.py）

| 规则 | 等级 | 目标 |
|---|---|---|
| SEC-001 | 高危 | AWS Access Key（AKIA/ASIA + 16 位大写字母数字） |
| SEC-002 | 高危 | 私钥标识（BEGIN … PRIVATE KEY，仅匹配头部标识） |
| SEC-003 | 高危 | 硬编码 API Key/Secret 赋值（api_key/secret_key/access_key/auth_token/client_secret = 长值） |
| SEC-004 | 高危 | Bearer Token（≥20 位） |
| SEC-005 | 中危 | 硬编码密码（password/passwd/pwd = ≥6 位值） |
| SEC-006 | 高危 | 数据库连接凭据（mysql/postgres/mongodb/redis/amqp/mssql://user:pass@host） | <!-- githealth:allow 规则示例 -->
| SEC-007 | 高危 | 被 Git 跟踪的真实 .env（含 .env.production 等；文件级判定，不枚举内容） |
| SEC-008 | 高危 | GitHub Token（ghp_/gho_/ghu_/ghs_/ghr_、github_pat_） |
| SEC-009 | 高危 | 独立出现的 OpenAI/Stripe 密钥（sk-… / sk-proj-… / sk_live_… / sk_test_…） |
| SEC-010 | 高危 | 腾讯云 AccessKey（AKID…） |

安全硬约束：
- **不验证、不调用任何密钥；不保存完整密钥；模块零日志。**
- 命中值脱敏：≤8 位全遮；长值保留前 4 后 2 + 星号。
- 占位符不报：your_xxx/example/changeme/${VAR}/{{VAR}}/全同字符等。
- `.env.example/.sample/.template/.dist` 仅记录，不判泄露。
- 单文件命中上限 30。
- 规则顺序：赋值上下文规则优先于裸值规则；同一位置区间重叠只报一条（标准区间重叠判定，含双向包含）。
- SEC-009/010 为 v1.1.0 新增，覆盖题目点名的 sk- / AKID 独立密钥场景。

## 五、评分算法（core/scorer.py）

| 维度 | 满分 | 计分 |
|---|---|---|
| 项目完整度 | 20 | README good：20×要素数/4；missing：0；unknown（未读取）：8 |
| 依赖与启动 | 25 | 依赖 present 15 / unknown 8 / missing 0；启动 present 10 / unknown 4 |
| Windows 兼容 | 15 | 15 − min(脚本数×3, 9)；WIN-002 再 −6；下限 0 |
| 路径规范 | 10 | 10 − 中危数×1 − 低危数×0.5；下限 0 |
| 敏感信息 | 30 | 30 − 高危数×10 − 中危数×4；下限 0 |

- 总分四舍五入到 0.1；每维附 `basis` 文字依据。
- 等级：≥90 接入就绪；75–89 基本就绪；60–74 需要整改；<60 高风险。
- **硬规则**：存在高危敏感信息 → `critical_key_warning=true`，等级最高"需要整改"；扫描失败不打分；部分扫描（truncated/读取失败/SHA 缺失）各维 basis 追加"仅供参考"。

## 六、文件选择与限额（services/scan_service.py）

- 优先级：根 README → 依赖清单 → .env* → 常见文本扩展名 → 其他。
- 上限 1000 文件；单文件 1MB；二进制扩展名跳过；请求 15s/读取 10s。
- 单文件读取失败记入 errors 并继续（部分扫描），不中断整体。

## 七、行内豁免标注（v1.2.0 新增）

- 源码/文档行内含 `githealth:allow`（大小写不敏感）时，该行跳过敏感信息与路径检测。
- 用途：安全检测器自身的**虚构测试 fixture**、规则示例文本（本题目要求"使用虚构测试密钥"，fixture 必须保留）。
- **安全边界**：仅豁免被显式标注的单行，其余内容（含 tests/ 目录未标注行）照常检测——不存在目录级盲区；标注在源码中审计可见。
- 本项目自扫描（mengshao13/GitHealth）经此机制消除 fixture 误报，真实风险检测能力不受影响。
