// 后端 API 封装层：所有请求走真实 FastAPI（开发期由 Vite 代理 /api → 8000）。
// parseError 统一提取后端中文 detail，前端直接展示，不做二次翻译。
// 后端 API 封装：只连接真实 FastAPI，无静态假数据
const BASE = '/api'

async function parseError(resp) {
  let detail = `请求失败（HTTP ${resp.status}）`
  try {
    const data = await resp.json()
    if (data && data.detail) {
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    }
  } catch {
    /* 响应体非 JSON 时保留默认信息 */
  }
  const err = new Error(detail)
  err.status = resp.status
  return err
}

export async function scanRepo(repoUrl) {
  const resp = await fetch(`${BASE}/scan`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ repo_url: repoUrl }),
  })
  if (!resp.ok) throw await parseError(resp)
  return resp.json()
}

export async function fetchScan(scanId) {
  const resp = await fetch(`${BASE}/scan/${encodeURIComponent(scanId)}`)
  if (!resp.ok) throw await parseError(resp)
  return resp.json()
}

export async function fetchAdvice(scanId) {
  const resp = await fetch(`${BASE}/advice`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scan_id: scanId }),
  })
  if (!resp.ok) throw await parseError(resp)
  return resp.json()
}

export async function fetchScans() {
  const resp = await fetch(`${BASE}/scans`)
  if (!resp.ok) throw await parseError(resp)
  return resp.json()
}

export async function deleteScan(scanId) {
  const resp = await fetch(`${BASE}/scan/${encodeURIComponent(scanId)}`, { method: 'DELETE' })
  if (!resp.ok) throw await parseError(resp)
  return resp.json()
}
