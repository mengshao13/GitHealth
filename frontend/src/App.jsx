// 应用总状态中枢：视图切换（首页/报告）、扫描请求与错误处理、从历史记录打开报告。
// 无路由库——用状态机管理两个视图，降低复杂度（48 小时 MVP 决策）。
import { useState } from 'react'
import Navbar from './components/Navbar.jsx'
import Home from './pages/Home.jsx'
import Report from './pages/Report.jsx'
import { scanRepo } from './services/api.js'

export default function App() {
  const [view, setView] = useState('home')
  const [report, setReport] = useState(null)
  const [scanning, setScanning] = useState(false)
  const [error, setError] = useState(null)
  const [lastUrl, setLastUrl] = useState('')

  async function handleScan(url) {
    setScanning(true)
    setError(null)
    setLastUrl(url)
    try {
      const data = await scanRepo(url)
      setReport(data)
      setView('report')
      window.scrollTo(0, 0)
    } catch (e) {
      setError(e.message || '扫描失败，请稍后重试')
      setView('home')
    } finally {
      setScanning(false)
    }
  }

  function handleOpenReport(data) {
    setReport(data)
    setView('report')
    setError(null)
    window.scrollTo(0, 0)
  }

  function goHome() {
    setView('home')
    window.scrollTo(0, 0)
  }

  return (
    <>
      <Navbar onHome={goHome} view={view} onOpenReport={handleOpenReport} />
      {view === 'home' && (
        <Home onScan={handleScan} scanning={scanning} error={error} />
      )}
      {view === 'report' && report && (
        <Report
          report={report}
          onHome={goHome}
          onRescan={() => handleScan(report.repo_url || lastUrl)}
          rescanning={scanning}
        />
      )}
    </>
  )
}
