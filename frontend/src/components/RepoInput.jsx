// 仓库地址输入框：用 URL 对象做第一道校验（协议/主机/路径段），后端再做权威防 SSRF 校验。
// 支持 Enter 提交；校验失败即时提示；加载中禁用防重复提交。
import { useState } from 'react'

function isValidRepoUrl(url) {
  try {
    const u = new URL(url)
    if (u.protocol !== 'https:') return false
    if (u.hostname !== 'github.com' && u.hostname !== 'www.github.com') return false
    if (u.username || u.password || u.port) return false
    const parts = u.pathname.split('/').filter(Boolean)
    return parts.length === 2
  } catch {
    return false
  }
}

export default function RepoInput({ onScan, loading }) {
  const [value, setValue] = useState('')
  const [error, setError] = useState('')

  function submit(e) {
    e.preventDefault()
    const url = value.trim()
    if (!url) {
      setError('请输入仓库地址')
      return
    }
    if (!isValidRepoUrl(url)) {
      setError('地址格式应为 https://github.com/owner/repository（仅支持公开 GitHub 仓库）')
      return
    }
    setError('')
    onScan(url)
  }

  return (
    <div>
      <form className="repo-form" onSubmit={submit}>
        <input
          className="repo-input"
          type="text"
          value={value}
          placeholder="请输入仓库地址，例如：https://github.com/owner/repository"
          onChange={(e) => setValue(e.target.value)}
          disabled={loading}
          aria-label="GitHub 仓库地址"
        />
        <button className="btn" type="submit" disabled={loading}>
          {loading && <span className="spinner" aria-hidden="true" />}
          {loading ? '体检中…' : '开始体检'}
        </button>
      </form>
      {error && <div className="field-error" role="alert">{error}</div>}
    </div>
  )
}
