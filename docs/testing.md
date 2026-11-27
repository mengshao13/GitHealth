# GitHealth 测试说明

## 运行方式

```bash
# 后端（backend/ 目录，激活 venv 后）
.venv/Scripts/python.exe -m pytest tests/ -v      # Windows
# 前端（frontend/ 目录）
npm run build
```

## 测试清单（183 项，全部离线，不消耗 API 配额）

| 文件 | 数量 | 覆盖 |
|---|---|---|
| test_github_client.py | 44 | URL 合法/非法（含 SSRF 伪装子域/内网 IP/内嵌凭据/非标准端口）、404/403/429/5xx/超时/网络错误分类、元数据/SHA（dict 与 list 双形态）/Tree/truncated、base64 解码、超大/二进制/NUL/非 base64 跳过、Token 注入且不进错误信息 |
| test_completeness.py | 23 | 完整 Python/Node 项目、缺 README、纯标题 README、中英文要素、库类 unknown、空仓库、C 语言不误判、monorepo 嵌套清单、坏 JSON 容错、11 种清单识别 |
| test_windows.py | 10 | 四类脚本大小写识别、跨平台证据（sh/Docker/Python 入口/scripts）、无证据升级中危、永不高危、扩展名精确匹配 |
| test_path.py | 16 | 六规则命中与行号、双反斜杠转义、URL/模板占位/pathlib 防误判、重叠去重、单文件封顶、lock 跳过 |
| test_secret.py | 37 | 八规则、虚构密钥、**完整密钥不出现在任何输出字段（JSON 级断言）**、占位符过滤、.env 与示例区分、脱敏函数、封顶 |
| test_scorer.py | 25 | 满分 100、各扣分项、等级边界（90/75/60）、高危封顶、部分扫描标注、fixture 完整性守卫 |
| test_api.py | 15 | /health、正常扫描、422/404/429/502、部分扫描（读取失败/truncated/SHA 失败）、高危警告与脱敏响应、scan_id 查询、报告结构、**SHA 缓存命中与失效** |
| test_ai_advisor.py | 7 | 无 key 走标注 Mock、prompt 仅脱敏、模型响应解析（含代码围栏）、HTTP 错误/超时/坏 JSON 降级、/api/advice 端点 |
| test_fallback.py | 6 | 限流兜底：重置时间文案、配额预检关键文件优先、限流停读、临界自动重试、远重置不阻塞、正常扫描不受影响 |

## 说明书第十五部分覆盖矩阵

| 要求 | 覆盖 |
|---|---|
| 1 正常 GitHub URL | ✅ 解析测试 + 3 个真实仓库扫描 |
| 2 非法 URL | ✅ 14 个拒绝用例 + API 422 |
| 3 不存在的仓库 | ✅ 404 分类测试 |
| 4 无权限或限流 | ✅ 403/429 测试 + 真实限流遭遇与处理 |
| 5 README 缺失 | ✅ COMP-001 |
| 6 依赖文件缺失 | ✅ COMP-003 + unknown 分支 |
| 7 Windows 专用脚本 | ✅ WIN-001/002 |
| 8 硬编码路径 | ✅ PATH-001..006 |
| 9 虚构敏感密钥 | ✅ SEC 全规则（虚构值） |
| 10 .env 与 .env.example 区分 | ✅ SEC-007 + 模板白名单 |
| 11 扫描部分失败 | ✅ partial 状态 + errors + 仅供参考 |
| 12 评分算法 | ✅ 25 项评分测试 |
| 13 统一报告结构 | ✅ 字段断言 + Pydantic 校验 |

## 真实公开仓库验证记录（2026-11-27，完整前后端链路，未执行任何仓库代码）

| 仓库 | 类型 | 得分 | 等级 | 关键事实 |
|---|---|---|---|---|
| octocat/Hello-World | 极简仓库 | 67 | 需要整改 | SHA 7fd1a60b01f91b314f59955a4e4d4e80d8edf11d；1 文件读取；2 低危（COMP-002/005）；五维 0+12+15+10+30 自洽 |
| octocat/Spoon-Knife | HTML 演示 | 77 | 基本就绪 | SHA d0dd1f61b33d…（前 12 位）；2 低危；五维 10+12+15+10+30 自洽 |
| sindresorhus/awesome | 文档清单 | 82 | 基本就绪 | 20 文件读取；2 风险 0 高危；URL 密集内容零路径误报；五维 15+12+15+10+30 自洽 |

另实测：`GET /api/scan/{scan_id}` 返回缓存报告；未知 ID → 404；前端风险筛选/SHA 复制/JSON 导出交互通过；桌面与 390px 移动端截图视觉验收通过。

## 限流兜底专项（test_fallback.py，v1.1.0）

真实场景验证（2026-11-27）：匿名配额耗尽时扫描返回"配额将于 19:22 重置"；重置后重扫自动恢复 completed。离线测试覆盖：配额预算裁剪、关键文件优先、读取中途限流即停、重置 ≤30s 自动等待重试、重置过远不阻塞。

## 已知限制

- 真实网络测试受匿名配额（60/小时/出口 IP）约束；配置 GITHUB_TOKEN 可稳定复测。
- 离线 Mock 无法覆盖全部真实 API 形态——已发生一次（commits dict 形态），由真实冒烟测试捕获并修复（见 AI_USAGE.md）。
- 前端无单元测试框架（以 build + 浏览器实测验收）；后续可补 Vitest。
