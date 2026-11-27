// 四大检测维度卡片：完整度/Windows 脚本/硬编码路径/敏感信息的状态徽章与命中摘要。
// 状态映射集中定义（README_STATUS 等），保证全站语义色一致。
const README_STATUS = {
  good: { label: '要素齐全', cls: 'badge-ok' },
  partial: { label: '要素不全', cls: 'badge-warn' },
  missing: { label: '缺失', cls: 'badge-danger' },
  unknown: { label: '未验证', cls: 'badge-muted' },
}
const DEP_STATUS = {
  present: { label: '已识别', cls: 'badge-ok' },
  missing: { label: '缺失', cls: 'badge-danger' },
  unknown: { label: '无法判断', cls: 'badge-muted' },
}
const STARTUP_STATUS = {
  present: { label: '已识别', cls: 'badge-ok' },
  unknown: { label: '无法判断', cls: 'badge-muted' },
}

function Badge({ meta }) {
  const m = meta || { label: '未知', cls: 'badge-muted' }
  return <span className={`badge ${m.cls}`}>{m.label}</span>
}

function Row({ k, children }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
      <span className="muted">{k}</span>
      {children}
    </div>
  )
}

export default function CheckResults({ checks, risks }) {
  if (!checks) return null
  const count = (cat) => risks.filter((r) => r.category === cat).length
  const pathHits = risks.filter((r) => r.category === 'path').slice(0, 5)
  const { completeness: c, windows: w, path: p, secret: s } = checks

  return (
    <div className="section">
      <h2 className="section-title">四大检测维度</h2>
      <div className="grid-2">
        <div className="card">
          <h3 className="card-title">项目完整度</h3>
          <Row k="README"><Badge meta={README_STATUS[c.readme_status]} /></Row>
          <Row k="依赖清单"><Badge meta={DEP_STATUS[c.dependency_status]} /></Row>
          <Row k="启动配置"><Badge meta={STARTUP_STATUS[c.startup_status]} /></Row>
          <Row k="发现问题"><span className="mono">{count('completeness')} 项</span></Row>
          {c.dependency_files.length > 0 && (
            <div className="small muted">依赖文件：{c.dependency_files.join('、')}</div>
          )}
        </div>

        <div className="card">
          <h3 className="card-title">Windows 脚本兼容性</h3>
          <Row k="Windows 专用脚本">
            <span className={`badge ${w.count > 0 ? 'badge-warn' : 'badge-ok'}`}>{w.count > 0 ? `${w.count} 个` : '未发现'}</span>
          </Row>
          {w.scripts.length > 0 && (
            <ul className="list-plain mono">
              {w.scripts.slice(0, 6).map((sc) => <li key={sc.path}>{sc.path}（{sc.type}）</li>)}
              {w.scripts.length > 6 && <li>… 共 {w.scripts.length} 个</li>}
            </ul>
          )}
          <div className="small muted" style={{ marginTop: 8 }}>
            存在 Windows 脚本不代表项目不兼容；需结合跨平台启动方式判断。
          </div>
        </div>

        <div className="card">
          <h3 className="card-title">硬编码路径检测</h3>
          <Row k="命中数量"><span className={`badge ${p.hit_count > 0 ? 'badge-warn' : 'badge-ok'}`}>{p.hit_count} 处</span></Row>
          {pathHits.length > 0 && (
            <ul className="list-plain mono">
              {pathHits.map((r, i) => <li key={i}>{r.file}{r.line ? `:${r.line}` : ''}（{r.rule}）</li>)}
            </ul>
          )}
          <div className="small muted" style={{ marginTop: 8 }}>
            建议改用相对路径、pathlib 或环境变量拼接。
          </div>
        </div>

        <div className="card">
          <h3 className="card-title">敏感信息安全</h3>
          <Row k="疑似密钥"><span className={`badge ${s.suspected_count > 0 ? 'badge-warn' : 'badge-ok'}`}>{s.suspected_count} 处</span></Row>
          <Row k="高危问题"><span className={`badge ${s.high_count > 0 ? 'badge-danger' : 'badge-ok'}`}>{s.high_count} 项</span></Row>
          {s.env_example_files.length > 0 && (
            <div className="small muted">示例文件（不判泄露）：{s.env_example_files.join('、')}</div>
          )}
          <div className="small muted" style={{ marginTop: 8 }}>
            命中内容已脱敏展示，请人工确认；工具不会验证或调用任何密钥。
          </div>
        </div>
      </div>
    </div>
  )
}
