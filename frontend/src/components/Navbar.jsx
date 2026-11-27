// 顶部毛玻璃导航（Apple 风）：品牌/锚点链接/检测记录弹层入口。
// 锚点跳转三层保障：scroll-margin 避遮挡 + 平滑滚动兜底精确落位 + 跨页等元素渲染。
import { useState } from 'react'
import ScanHistory from './ScanHistory.jsx'

export default function Navbar({ onHome, view, onOpenReport }) {
  const [showHistory, setShowHistory] = useState(false)

  function scrollToId(id) {
    const el = document.getElementById(id)
    if (!el) return
    const targetY = Math.max(0, el.getBoundingClientRect().top + window.scrollY - 64)
    const before = window.scrollY
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    setTimeout(() => {
      if (Math.abs(window.scrollY - before) < 2 && Math.abs(targetY - before) > 2) {
        window.scrollTo(0, targetY)
      }
    }, 250)
  }

  function goAnchor(id) {
    if (view !== 'home') {
      onHome()
      let tries = 0
      const timer = setInterval(() => {
        tries += 1
        const el = document.getElementById(id)
        if (el || tries > 20) {
          clearInterval(timer)
          if (el) scrollToId(id)
        }
      }, 50)
    } else {
      scrollToId(id)
    }
  }

  return (
    <header className="navbar">
      <div className="container navbar-inner">
        <button className="brand" onClick={onHome} aria-label="GitHealth 首页">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M12 2L4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3z" fill="#2997ff" opacity="0.25" />
            <path d="M12 2L4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3z" stroke="#2997ff" strokeWidth="1.6" />
            <path d="M7.5 12h2l1.5-3 2 6 1.5-3h2" stroke="#fff" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          GitHealth
        </button>
        <nav className="nav-links">
          <button className="nav-link" onClick={onHome}>首页</button>
          <button className="nav-link" onClick={() => goAnchor('features')}>功能介绍</button>
          <button className="nav-link" onClick={() => goAnchor('rules')}>检测规则</button>
        </nav>
        <div className="nav-right">
          <button className="nav-link" onClick={() => setShowHistory((v) => !v)}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" style={{ marginRight: 5, verticalAlign: -2 }} aria-hidden="true">
              <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2" />
              <path d="M12 7v5l3 3" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
            检测记录
          </button>
          <a href="https://github.com/mengshao13/GitHealth" target="_blank" rel="noopener noreferrer">GitHub</a>
          <button className="nav-link" onClick={() => goAnchor('about')}>关于项目</button>
          {showHistory && (
            <ScanHistory
              onClose={() => setShowHistory(false)}
              onOpenReport={(r) => { setShowHistory(false); onOpenReport(r) }}
            />
          )}
        </div>
      </div>
    </header>
  )
}
