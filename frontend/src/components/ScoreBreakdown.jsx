// 评分构成卡：五维横向进度条，每维展示得分/满分与 basis 计分依据（可解释评分）。
export default function ScoreBreakdown({ dimensions }) {
  if (!dimensions || dimensions.length === 0) return null
  return (
    <div className="card">
      <h3 className="card-title">评分构成（满分 100）</h3>
      {dimensions.map((d) => (
        <div className="dim-row" key={d.key}>
          <div className="dim-head">
            <span>{d.label}</span>
            <span className="mono">{d.score} / {d.max_score}</span>
          </div>
          <div className="dim-bar">
            <div className="dim-fill" style={{ width: `${(d.score / d.max_score) * 100}%` }} />
          </div>
          <div className="dim-basis">{d.basis}</div>
        </div>
      ))}
      <div className="small muted">
        等级：≥90 接入就绪 · 75–89 基本就绪 · 60–74 需要整改 · &lt;60 高风险。存在高危密钥时等级最高评"需要整改"。
      </div>
    </div>
  )
}
