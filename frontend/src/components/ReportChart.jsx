// Recharts 可视化：五维评分柱状图（得分 vs 满分）+ 风险等级环形图 + 概览统计。
// 数据全部来自真实扫描报告；无风险时显示空状态，绝不渲染假数据。
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend, CartesianGrid,
} from 'recharts'

const SHORT_LABEL = {
  completeness: '完整度',
  deps_startup: '依赖启动',
  windows: 'Windows',
  path: '路径',
  secret: '敏感信息',
}

const SEV_META = [
  { key: 'high', name: '高危', color: '#ff3b30' },
  { key: 'medium', name: '中危', color: '#ff9500' },
  { key: 'low', name: '低危', color: '#0071e3' },
]

export default function ReportChart({ report }) {
  const dims = (report.dimensions || []).map((d) => ({
    name: SHORT_LABEL[d.key] || d.label,
    得分: d.score,
    满分: d.max_score,
  }))

  const risks = report.risks || []
  const sevData = SEV_META
    .map((s) => ({ ...s, value: risks.filter((r) => r.severity === s.key).length }))
    .filter((s) => s.value > 0)

  const highCount = risks.filter((r) => r.severity === 'high').length
  const stats = [
    { label: '读取文件数', value: report.stats?.files_read ?? 0 },
    { label: '风险总数', value: risks.length },
    { label: '高危问题', value: highCount },
    { label: '疑似密钥', value: report.checks?.secret?.suspected_count ?? 0 },
  ]

  return (
    <div className="section">
      <h2 className="section-title">可视化概览</h2>
      <div className="grid-4" style={{ marginBottom: 18 }}>
        {stats.map((s) => (
          <div className="card stat-tile" key={s.label}>
            <div className="stat-num" style={s.label === '高危问题' && s.value > 0 ? { color: '#d70015' } : undefined}>{s.value}</div>
            <div className="stat-label">{s.label}</div>
          </div>
        ))}
      </div>
      <div className="grid-2">
        <div className="card">
          <h3 className="card-title">五维评分</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={dims} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f2" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 13, fill: '#6e6e73' }} interval={0} />
              <YAxis tick={{ fontSize: 13, fill: '#6e6e73' }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 13 }} />
              <Bar dataKey="满分" fill="#e8e8ed" radius={[4, 4, 0, 0]} />
              <Bar dataKey="得分" fill="#0071e3" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="card">
          <h3 className="card-title">风险等级分布</h3>
          {sevData.length === 0 ? (
            <div className="empty">未检出风险</div>
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie data={sevData} dataKey="value" nameKey="name" innerRadius={55} outerRadius={85} paddingAngle={2}>
                  {sevData.map((s) => <Cell key={s.key} fill={s.color} />)}
                </Pie>
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 13 }} />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  )
}
