// 评分主角卡（黑底影院风）：SVG 圆环进度 + 64px 大数字 + 等级徽章 + 一句话结论。
// 颜色按等级映射（绿/蓝/橙/红），圆环用 stroke-dashoffset 控制进度。
const GRADE_COLORS = {
  '接入就绪': '#34c759',
  '基本就绪': '#2997ff',
  '需要整改': '#ff9500',
  '高风险': '#ff453a',
}

export default function ScoreCard({ total, grade, status, verdict }) {
  const color = GRADE_COLORS[grade] || '#86868b'
  const r = 72
  const c = 2 * Math.PI * r
  const pct = Math.max(0, Math.min(100, total ?? 0)) / 100

  return (
    <div className="card score-card score-dark">
      <h3 className="card-title" style={{ fontSize: 19 }}>接入就绪度</h3>
      <div className="ring-wrap">
        <svg width="200" height="200" viewBox="0 0 200 200" aria-hidden="true">
          <circle cx="100" cy="100" r={r} stroke="rgba(255,255,255,.15)" strokeWidth="14" fill="none" />
          <circle
            cx="100" cy="100" r={r} stroke={color} strokeWidth="14" fill="none"
            strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - pct)}
            transform="rotate(-90 100 100)" style={{ transition: 'stroke-dashoffset .6s ease' }}
          />
        </svg>
        <div className="ring-center">
          <div className="ring-score" style={{ color }}>{total ?? '—'}</div>
          <div className="ring-max">/ 100</div>
        </div>
      </div>
      <span className="badge" style={{ background: `${color}26`, color, fontSize: 16, padding: '5px 18px' }}>{grade || '未评分'}</span>
      {verdict && <div className="verdict">{verdict}</div>}
      {status === 'partial' && <div className="small" style={{ color: 'rgba(255,255,255,.6)' }}>部分扫描，得分仅供参考</div>}
    </div>
  )
}
