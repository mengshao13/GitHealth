// 最近检测记录弹层（毛玻璃）：列表/单条删除/点击打开报告。
// 点击时先查后端缓存，缓存过期（404）自动按 repo_url 重新扫描，用户无感。
import { useEffect, useRef, useState } from 'react'
import { fetchScans, deleteScan, fetchScan, scanRepo } from '../services/api.js'

const GRADE_COLORS = {
  '接入就绪': '#34c759',
  '基本就绪': '#2997ff',
  '需要整改': '#ff9500',
  '高风险': '#ff453a',
}

function fmtTime(iso) {
  const d = new Date(iso)
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
}

export default function ScanHistory({ onClose, onOpenReport }) {
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const ref = useRef(null)

  useEffect(() => {
    fetchScans()
      .then((d) => setItems(d.items))
      .catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    function onDoc(e) {
      if (ref.current && !ref.current.contains(e.target)) onClose()
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [onClose])

  async function open(item) {
    setBusy(item.scan_id)
    setError('')
    try {
      const report = await fetchScan(item.scan_id)
      onOpenReport(report)
    } catch {
      try {
        const report = await scanRepo(item.repo_url)
        onOpenReport(report)
      } catch (e2) {
        setError(e2.message)
      }
    } finally {
      setBusy('')
    }
  }

  async function del(e, item) {
    e.stopPropagation()
    try {
      await deleteScan(item.scan_id)
      setItems((prev) => prev.filter((i) => i.scan_id !== item.scan_id))
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div className="history-pop" ref={ref}>
      <div className="history-head">
        <span>最近检测记录</span>
        <button className="history-del" onClick={onClose} aria-label="关闭">✕</button>
      </div>
      {error && <div className="small" style={{ color: '#ffb4ab', marginBottom: 8 }}>{error}</div>}
      {items === null && !error && <div className="history-empty">加载中…</div>}
      {items && items.length === 0 && <div className="history-empty">暂无检测记录，先去首页体检一个仓库吧</div>}
      {items && items.map((it) => (
        <div className="history-item" key={it.scan_id} onClick={() => open(it)}>
          <div className="history-main">
            <div className="history-name">{it.full_name}</div>
            <div className="history-meta">{fmtTime(it.scanned_at)}{it.status === 'partial' ? ' · 部分扫描' : ''}</div>
          </div>
          <span className="history-score" style={{ color: GRADE_COLORS[it.grade] || '#86868b' }}>
            {busy === it.scan_id ? '…' : (it.total_score ?? '—')}
          </span>
          <button className="history-del" onClick={(e) => del(e, it)} aria-label="删除记录" title="删除">🗑</button>
        </div>
      ))}
    </div>
  )
}
