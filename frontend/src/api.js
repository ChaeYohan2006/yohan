// 백엔드 REST 호출 래퍼. vite proxy 가 /api → :8000 으로 전달.
const BASE = '/api'

async function parseError(r, fallback) {
  try {
    const body = await r.json()
    return body.detail || fallback
  } catch {
    return fallback
  }
}

/* ---------- 데모 로그인(비밀번호 없음) — 사용자 식별만 ---------- */
const USER_KEY = 'tooktak_user'
export function getUser() {
  try { return JSON.parse(localStorage.getItem(USER_KEY) || 'null') } catch { return null }
}
export function setUser(u) { localStorage.setItem(USER_KEY, JSON.stringify(u)) }
export function clearUser() { localStorage.removeItem(USER_KEY) }
function authHeaders() {
  const u = getUser()
  return u && u.email ? { 'X-User-Email': u.email } : {}
}

export async function login(email, password) {
  const r = await fetch(`${BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  if (!r.ok) throw new Error(await parseError(r, '로그인 실패'))
  const u = await r.json()
  setUser(u)
  return u
}

export async function signup(email, password, name, code) {
  const r = await fetch(`${BASE}/auth/signup`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, name, code }),
  })
  if (!r.ok) throw new Error(await parseError(r, '회원가입 실패'))
  const u = await r.json()
  setUser(u)
  return u
}

export async function changePassword(current_password, new_password) {
  const r = await fetch(`${BASE}/auth/change-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ current_password, new_password }),
  })
  if (!r.ok) throw new Error(await parseError(r, '비밀번호 변경 실패'))
  return await r.json()
}

export async function deleteAccount(password) {
  const r = await fetch(`${BASE}/auth/delete-account`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ password }),
  })
  if (!r.ok) throw new Error(await parseError(r, '계정 삭제 실패'))
  return await r.json()
}

export async function uploadForm(file) {
  const fd = new FormData()
  fd.append('file', file)
  const r = await fetch(`${BASE}/forms/upload`, { method: 'POST', body: fd, headers: authHeaders() })
  if (!r.ok) throw new Error(await parseError(r, '업로드 실패'))
  return (await r.json()).form
}

export async function generateFields(formId, concept, attachmentText = null) {
  const r = await fetch(`${BASE}/forms/${formId}/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ concept, overrides: {}, attachment_text: attachmentText || null }),
  })
  if (!r.ok) throw new Error(await parseError(r, '생성 실패'))
  return (await r.json()).result
}

export async function downloadFilled(formId, fields) {
  const r = await fetch(`${BASE}/forms/${formId}/download`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ fields }),
  })
  if (!r.ok) throw new Error(await parseError(r, '다운로드 준비 실패'))
  return await r.json()
}

export function fileUrl(formId) {
  return `${BASE}/forms/${formId}/file`
}

export function sourceUrl(formId) {
  return `${BASE}/forms/${formId}/source`
}

export async function renameForm(formId, name) {
  const r = await fetch(`${BASE}/forms/${formId}/name`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
  if (!r.ok) throw new Error(await parseError(r, '이름 변경 실패'))
  return (await r.json()).filename
}

export async function deleteForm(formId) {
  const r = await fetch(`${BASE}/forms/${formId}`, {
    method: 'DELETE',
    headers: { ...authHeaders() },
  })
  if (!r.ok) throw new Error(await parseError(r, '삭제 실패'))
  return await r.json()
}

export async function fetchRecent(limit = 8) {
  try {
    const r = await fetch(`${BASE}/documents/recent?limit=${limit}`, { headers: authHeaders() })
    if (!r.ok) return { items: [], count: 0, db: false }
    return await r.json()
  } catch {
    return { items: [], count: 0, db: false }
  }
}

export async function fetchIndexStats() {
  try {
    const r = await fetch(`${BASE}/index/stats`)
    if (!r.ok) return null
    return await r.json()
  } catch {
    return null
  }
}

export async function fetchSettings() {
  try {
    const r = await fetch(`${BASE}/settings`)
    if (!r.ok) return null
    return await r.json()
  } catch {
    return null
  }
}

/* ---------- 지식 베이스(RAG) — 사용자별 개인 지식 ---------- */
export async function fetchKnowledge() {
  const r = await fetch(`${BASE}/knowledge`, { headers: authHeaders() })
  if (!r.ok) throw new Error(await parseError(r, '지식 목록을 불러오지 못했습니다'))
  return await r.json()
}

export async function uploadKnowledge(file, category = '') {
  const fd = new FormData()
  fd.append('file', file)
  if (category) fd.append('category', category)
  const r = await fetch(`${BASE}/knowledge/upload`, { method: 'POST', body: fd, headers: authHeaders() })
  if (!r.ok) throw new Error(await parseError(r, '지식 업로드 실패'))
  return await r.json()
}

export function knowledgeFileUrl(name) {
  const u = getUser()
  const e = u && u.email ? `?u=${encodeURIComponent(u.email)}` : ''
  return `${BASE}/knowledge/file/${encodeURIComponent(name)}${e}`
}

export async function renameKnowledge(name, newName) {
  const r = await fetch(`${BASE}/knowledge/${encodeURIComponent(name)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ new_name: newName }),
  })
  if (!r.ok) throw new Error(await parseError(r, '이름 변경 실패'))
  return await r.json()
}

export async function extractKnowledge(file) {
  const fd = new FormData()
  fd.append('file', file)
  const r = await fetch(`${BASE}/knowledge/extract`, { method: 'POST', body: fd, headers: authHeaders() })
  if (!r.ok) throw new Error(await parseError(r, '첨부 자료 읽기 실패'))
  return await r.json() // { name, text, chars }
}

export async function deleteKnowledge(name) {
  const r = await fetch(`${BASE}/knowledge/${encodeURIComponent(name)}`, {
    method: 'DELETE', headers: authHeaders(),
  })
  if (!r.ok) throw new Error(await parseError(r, '삭제 실패'))
  return await r.json()
}

export async function deleteKnowledgeBulk({ names = [], all = false }) {
  const r = await fetch(`${BASE}/knowledge/delete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ names, all }),
  })
  if (!r.ok) throw new Error(await parseError(r, '삭제 실패'))
  return await r.json()
}
