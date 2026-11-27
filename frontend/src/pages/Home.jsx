// 首页：黑色影院 Hero（渐变科技大标题）+ 功能介绍 + 检测规则与评分 + 页脚。
// IntersectionObserver 滚动进场动画，1.5s 兜底强制可见（任何环境不卡内容）。
import { useEffect } from 'react'
import RepoInput from '../components/RepoInput.jsx'

const FEATURES = [
  { title: '项目完整度', desc: 'README 四要素、依赖清单与启动配置识别，按语言与项目类型判断，避免误判库项目。' },
  { title: 'Windows 兼容性', desc: '识别 .bat / .cmd / .ps1 / .vbs 专用脚本，结合跨平台启动证据给出兼容性提醒。' },
  { title: '路径规范性', desc: '正则检测硬编码绝对路径（Windows / Linux / macOS），输出文件与行号，防误判正常拼接。' },
  { title: '敏感信息安全', desc: '疑似密钥、私钥、连接凭据与被跟踪的 .env 检测；命中一律脱敏，不验证不调用。' },
]

const WEIGHTS = [
  ['项目完整度（README）', '20'],
  ['依赖与启动配置', '25'],
  ['Windows 兼容性', '15'],
  ['路径规范性', '10'],
  ['敏感信息安全', '30'],
]

export default function Home({ onScan, scanning, error }) {
  useEffect(() => {
    const els = document.querySelectorAll('.reveal')
    const showAll = () => els.forEach((el) => el.classList.add('reveal-visible'))
    if (!('IntersectionObserver' in window)) {
      showAll()
      return
    }
    let fired = false
    const io = new IntersectionObserver((entries) => {
      fired = true
      entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add('reveal-visible')
          io.unobserve(e.target)
        }
      })
    }, { threshold: 0.12 })
    els.forEach((el) => io.observe(el))
    const failsafe = setTimeout(() => { if (!fired) showAll() }, 1500)
    return () => { io.disconnect(); clearTimeout(failsafe) }
  }, [])

  return (
    <>
      <section className="hero-dark">
        <h1>Git 仓库接入体检</h1>
        <p className="subtitle">快速发现仓库中的完整性、兼容性和安全风险。</p>
        <RepoInput onScan={onScan} loading={scanning} />
        {scanning && (
          <div className="scan-panel" role="status">
            <span className="spinner spinner-lg" aria-hidden="true" />
            <div style={{ fontWeight: 600, fontSize: 17 }}>正在扫描仓库…</div>
            <div className="scan-phases">
              获取仓库信息 → 分析文件结构 → 完整度检测 → Windows 脚本与路径 → 敏感信息 → 生成报告
              <br />
              小仓库几秒出结果，大仓库文件多可能需要几分钟，请耐心等待；若长时间无响应，请返回重新扫描。
            </div>
          </div>
        )}
        {error && !scanning && (
          <div className="banner banner-on-dark" role="alert">
            <strong>扫描失败：</strong>{error}
          </div>
        )}
      </section>

      <main className="container">
        <section className="section reveal" id="features">
          <h2 className="section-title">功能介绍</h2>
          <div className="grid-4">
            {FEATURES.map((f) => (
              <div className="card feature-card" key={f.title}>
                <h3 className="card-title">{f.title}</h3>
                <div style={{ fontSize: 15, lineHeight: 1.6, color: "rgba(29,29,31,.8)" }}>{f.desc}</div>
              </div>
            ))}
          </div>
        </section>

        <section className="section reveal" id="rules">
          <h2 className="section-title">检测规则与评分</h2>
          <div className="card">
            <div className="grid-2">
              <div>
                <h3 className="card-title">评分权重（满分 100）</h3>
                {WEIGHTS.map(([name, w]) => (
                  <div className="dim-head" key={name} style={{ marginBottom: 8 }}>
                    <span>{name}</span>
                    <span className="mono">{w} 分</span>
                  </div>
                ))}
              </div>
              <div>
                <h3 className="card-title">等级划分</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <span><span className="badge badge-ok">90–100</span> 接入就绪</span>
                  <span><span className="badge badge-info">75–89</span> 基本就绪</span>
                  <span><span className="badge badge-warn">60–74</span> 需要整改</span>
                  <span><span className="badge badge-danger">0–59</span> 高风险</span>
                </div>
                <div className="small muted" style={{ marginTop: 12, fontSize: 14, lineHeight: 1.6 }}>
                  温馨提示：分数高 ≠ 绝对安全。发现疑似真实密钥时，会单独红色警告，并把等级限制在「需要整改」；扫描未完成时，没检查到的部分不代表没有风险。
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="footer reveal" id="about">
        <div className="container footer-grid">
          <div>
            <strong style={{ color: 'var(--text)' }}>GitHealth</strong>
            <p>Git 仓库接入体检工具：输入公开 GitHub 仓库地址，静态检测完整度、跨平台兼容性、路径规范与敏感信息，生成可视化体检报告与接入就绪度评分。</p>
            <p>技术栈：React + Vite + Recharts · Python FastAPI · GitHub REST API · Pytest</p>
          </div>
          <div>
            <strong style={{ color: 'var(--text)' }}>检测规则</strong>
            <p>README / 依赖 / 启动配置<br />Windows 专用脚本<br />硬编码绝对路径<br />疑似密钥与 .env</p>
          </div>
          <div>
            <strong style={{ color: 'var(--text)' }}>项目</strong>
            <p><a href="https://github.com/mengshao13/GitHealth" target="_blank" rel="noopener noreferrer">GitHub 仓库</a></p>
            <p>免责声明：静态检测结果仅供参考，不构成安全保证；请仅扫描你有权访问的公开仓库。</p>
          </div>
        </div>
      </footer>
    </>
  )
}
