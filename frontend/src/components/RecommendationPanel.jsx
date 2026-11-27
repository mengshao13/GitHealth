// 整改建议面板：规则引擎建议（有序列表）+ AI 建议区。
// AI 区按 source 明确区分「AI 模型」与「Mock 示例」，未接模型不伪造输出。
import { useState } from 'react'
import { fetchAdvice } from '../services/api.js'

export default function RecommendationPanel({ recommendations, scanId }) {
  const [advice, setAdvice] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function generate() {
    setLoading(true)
    setError('')
    try {
      const data = await fetchAdvice(scanId)
      setAdvice(data)
    } catch (e) {
      setError(e.message || 'AI 建议生成失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="card">
      <h3 className="card-title">
        整改建议
        <span className="chip">规则引擎生成</span>
      </h3>
      {recommendations && recommendations.length > 0 ? (
        <ol className="list-plain" style={{ color: 'var(--text)', fontSize: 14 }}>
          {recommendations.map((r, i) => <li key={i} style={{ marginBottom: 6 }}>{r}</li>)}
        </ol>
      ) : (
        <div className="empty">暂无建议</div>
      )}

      <div className="ai-box">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <strong>AI 深度建议</strong>
          <button className="btn btn-secondary btn-sm" onClick={generate} disabled={loading || !scanId}>
            {loading && <span className="spinner spinner-blue" aria-hidden="true" />}
            {loading ? '生成中…' : '生成 AI 建议'}
          </button>
        </div>

        {error && <div className="field-error" style={{ maxWidth: 'none' }} role="alert">{error}</div>}

        {advice && (
          <div style={{ marginTop: 10 }}>
            <span className={`badge ${advice.source === 'model' ? 'badge-info' : 'badge-warn'}`}>
              {advice.source === 'model' ? `AI 模型 · ${advice.model}` : 'Mock 示例（未接入真实模型）'}
            </span>
            {advice.note && <div className="small muted" style={{ marginTop: 6 }}>{advice.note}</div>}
            <ol className="list-plain" style={{ color: 'var(--text)', fontSize: 13, marginTop: 8 }}>
              {advice.items.map((it) => (
                <li key={it.priority} style={{ marginBottom: 8 }}>
                  <div>
                    <strong>P{it.priority}</strong>
                    {it.risk_ref && <span className="mono small muted"> [{it.risk_ref}]</span>}
                    {' '}{it.explanation}
                  </div>
                  <div className="small muted">修改方向：{it.direction}</div>
                  <div className="small muted">验证方法：{it.verification}</div>
                </li>
              ))}
            </ol>
          </div>
        )}

        {!advice && !error && (
          <div className="small muted" style={{ marginTop: 6 }}>
            点击按钮基于当前报告生成（只读已脱敏数据）。未配置模型 API 时返回明确标注的示例，不伪造 AI 输出；AI 建议与上方规则建议始终区分展示。
          </div>
        )}
      </div>
    </div>
  )
}
