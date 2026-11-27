// 仓库基本信息卡：名称/描述/语言/分支/更新时间/链接 + Commit SHA 一键复制（含降级方案）。
import { useState } from 'react'

function fmtTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString('zh-CN', { hour12: false })
}

export default function RepoInfo({ repo, commitSha }) {
  const [copied, setCopied] = useState(false)

  async function copySha() {
    if (!commitSha) return
    try {
      await navigator.clipboard.writeText(commitSha)
    } catch {
      const ta = document.createElement('textarea')
      ta.value = commitSha
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      document.body.removeChild(ta)
    }
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  if (!repo) return null
  return (
    <div className="card">
      <h3 className="card-title">仓库基本信息</h3>
      <div className="info-grid">
        <div className="info-item"><div className="k">仓库名称</div><div className="v">{repo.name}</div></div>
        <div className="info-item"><div className="k">完整名称</div><div className="v mono">{repo.full_name}</div></div>
        <div className="info-item"><div className="k">描述</div><div className="v">{repo.description || '—'}</div></div>
        <div className="info-item"><div className="k">主要语言</div><div className="v">{repo.language || '未知'}</div></div>
        <div className="info-item"><div className="k">默认分支</div><div className="v mono">{repo.default_branch}</div></div>
        <div className="info-item"><div className="k">最后更新</div><div className="v">{fmtTime(repo.pushed_at || repo.updated_at)}</div></div>
        <div className="info-item">
          <div className="k">最新 Commit SHA</div>
          <div className="v mono">
            {commitSha || '获取失败'}
            {commitSha && (
              <button className="copy-btn" onClick={copySha}>{copied ? '已复制 ✓' : '复制'}</button>
            )}
          </div>
        </div>
        <div className="info-item">
          <div className="k">仓库链接</div>
          <div className="v"><a href={repo.html_url} target="_blank" rel="noopener noreferrer">{repo.html_url}</a></div>
        </div>
      </div>
    </div>
  )
}
