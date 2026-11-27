// 报告页（结果优先布局）：评分+结论置顶 → 警告横幅 → 仓库信息 → 图表 → 四维卡片 → 风险 → 建议。
// 高危密钥独立红色警告；部分扫描橙色提示+异常明细；导出 JSON 含完整报告（含 scan_id）。
import RepoInfo from '../components/RepoInfo.jsx'
import ScoreCard from '../components/ScoreCard.jsx'
import ScoreBreakdown from '../components/ScoreBreakdown.jsx'
import ReportChart from '../components/ReportChart.jsx'
import CheckResults from '../components/CheckResults.jsx'
import RiskList from '../components/RiskList.jsx'
import RecommendationPanel from '../components/RecommendationPanel.jsx'

const VERDICTS = {
  '接入就绪': '仓库状态良好，可以直接接入使用。',
  '基本就绪': '可以接入，建议先处理下方提示的问题。',
  '需要整改': '存在明显问题，建议整改后再接入。',
  '高风险': '问题较多，暂不建议接入。',
}

function exportJson(report) {
  const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `githealth-report-${report.scan_id}.json`
  a.click()
  URL.revokeObjectURL(url)
}

export default function Report({ report, onHome, onRescan, rescanning }) {
  const risks = report.risks || []
  const verdict = report.critical_key_warning
    ? '检测到疑似真实密钥！请立即人工确认，禁用并轮换相关凭据。'
    : (VERDICTS[report.grade] || '')

  return (
    <main className="container">
      <div className="report-top">
        <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap' }}>
          <button className="btn btn-secondary" onClick={onHome}>← 重新体检</button>
          <h2 style={{ margin: 0, fontSize: 22, fontWeight: 700 }} className="mono">{report.repo?.full_name || report.repo_url}</h2>
          {report.status === 'completed'
            ? <span className="badge badge-ok" style={{ fontSize: 14 }}>扫描完成</span>
            : <span className="badge badge-warn" style={{ fontSize: 14 }}>部分扫描</span>}
        </div>
        <div style={{ display: 'flex', gap: 12 }}>
          <button className="btn btn-outline" onClick={() => exportJson(report)}>导出 JSON</button>
          <button className="btn" onClick={onRescan} disabled={rescanning}>
            {rescanning && <span className="spinner" aria-hidden="true" />}
            {rescanning ? '扫描中…' : '重新扫描'}
          </button>
        </div>
      </div>

      {report.critical_key_warning && (
        <div className="banner banner-danger" role="alert">
          <strong>高危敏感信息警告：</strong>检测到疑似真实密钥 / 私钥 / 被跟踪的 .env。
          无论总分高低，请立即人工确认，禁用并轮换相关凭据，从仓库与历史中移除。
        </div>
      )}

      {report.status === 'partial' && (
        <div className="banner banner-warn">
          <strong>部分扫描：</strong>存在文件读取失败、SHA 获取失败或文件列表不完整，得分仅供参考，未扫描部分不代表没有风险。
          {report.errors && report.errors.length > 0 && (
            <details style={{ marginTop: 6 }}>
              <summary className="small">查看异常明细（{report.errors.length} 条）</summary>
              <ul className="list-plain">
                {report.errors.slice(0, 20).map((e, i) => <li key={i}>[{e.stage}] {e.message}</li>)}
              </ul>
            </details>
          )}
        </div>
      )}

      <div className="section score-layout" style={{ marginTop: 22 }}>
        <ScoreCard total={report.total_score} grade={report.grade} status={report.status} verdict={verdict} />
        <ScoreBreakdown dimensions={report.dimensions} />
      </div>

      <div className="section">
        <RepoInfo repo={report.repo} commitSha={report.commit_sha} />
      </div>

      <ReportChart report={report} />
      <CheckResults checks={report.checks} risks={risks} />

      <div className="section">
        <h2 className="section-title">风险详情</h2>
        <div className="card">
          <RiskList risks={risks} />
        </div>
      </div>

      <div className="section">
        <RecommendationPanel recommendations={report.recommendations} scanId={report.scan_id} />
      </div>

      <div className="small muted" style={{ margin: '24px 0 40px' }}>
        扫描时间：{new Date(report.scanned_at).toLocaleString('zh-CN', { hour12: false })}
      </div>
    </main>
  )
}
