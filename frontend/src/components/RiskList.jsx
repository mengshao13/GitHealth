// 风险详情列表：等级/类别双筛选 + 分页（每页 10 条）。
// 每条含等级徽章、类别、规则编号、文件:行号、问题说明、整改建议。
import { useMemo, useState } from 'react'

const SEV_META = {
  high: { label: '高危', cls: 'badge-high' },
  medium: { label: '中危', cls: 'badge-medium' },
  low: { label: '低危', cls: 'badge-low' },
}
const CAT_LABEL = {
  completeness: '项目完整度',
  windows: 'Windows 脚本',
  path: '硬编码路径',
  secret: '敏感信息',
}
const PAGE_SIZE = 10

export default function RiskList({ risks }) {
  const [sev, setSev] = useState('all')
  const [cat, setCat] = useState('all')
  const [page, setPage] = useState(0)

  const filtered = useMemo(
    () => risks.filter((r) => (sev === 'all' || r.severity === sev) && (cat === 'all' || r.category === cat)),
    [risks, sev, cat],
  )
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const cur = Math.min(page, pages - 1)
  const slice = filtered.slice(cur * PAGE_SIZE, (cur + 1) * PAGE_SIZE)

  return (
    <div>
      <div className="filter-bar">
        <select className="select" value={sev} onChange={(e) => { setSev(e.target.value); setPage(0) }} aria-label="按风险等级筛选">
          <option value="all">全部等级</option>
          <option value="high">高危</option>
          <option value="medium">中危</option>
          <option value="low">低危</option>
        </select>
        <select className="select" value={cat} onChange={(e) => { setCat(e.target.value); setPage(0) }} aria-label="按风险类别筛选">
          <option value="all">全部类别</option>
          {Object.entries(CAT_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <span className="small muted">共 {filtered.length} 条</span>
      </div>

      {slice.length === 0 && <div className="empty">无匹配风险记录</div>}

      {slice.map((r, i) => (
        <div className="risk-item" key={`${r.rule}-${r.file}-${r.line}-${i}`}>
          <div className="risk-head">
            <span className={`badge ${SEV_META[r.severity].cls}`}>{SEV_META[r.severity].label}</span>
            <span className="badge badge-muted">{CAT_LABEL[r.category] || r.category}</span>
            <span className="mono small muted">{r.rule}</span>
            <span className="risk-loc mono">{r.file || '—'}{r.line ? ` : 第 ${r.line} 行` : ''}</span>
          </div>
          <div className="risk-msg">{r.message}</div>
          <div className="risk-sug">整改建议：{r.suggestion}</div>
        </div>
      ))}

      {pages > 1 && (
        <div className="pager">
          <button className="btn btn-secondary btn-sm" disabled={cur === 0} onClick={() => setPage(cur - 1)}>上一页</button>
          <span>{cur + 1} / {pages}</span>
          <button className="btn btn-secondary btn-sm" disabled={cur >= pages - 1} onClick={() => setPage(cur + 1)}>下一页</button>
        </div>
      )}
    </div>
  )
}
