// 백엔드 REST 호출 래퍼. vite proxy 가 /api → :8000 으로 전달.
const BASE = '/api'

// 상태코드 → 사용자 친화 메시지
async function errMessage(r, fallback) {
  let detail = ''
  try { detail = (await r.json()).detail || '' } catch { /* noop */ }
  const s = r.status
  if (s === 401) return '로그인이 만료됐어요. 다시 로그인해주세요.'
  if (s === 403) return detail || '권한이 없어요.'
  if (s === 413) return detail || '파일이 너무 커요. 크기를 줄여 다시 시도해주세요.'
  if (s === 404) return detail || '요청한 데이터를 찾을 수 없어요.'
  if (s === 502 || s === 503 || s === 504) return '서버가 잠시 응답하지 않아요. 잠시 후 다시 시도해주세요. (서버 준비 중일 수 있어요)'
  if (s >= 500) return detail ? `서버 오류: ${detail}` : '서버에서 오류가 발생했어요. 잠시 후 다시 시도해주세요.'
  return detail || fallback
}

// fetch + 네트워크 오류·상태코드 처리(친화 메시지로 throw)
async function req(url, opts, fallback) {
  let r
  try {
    r = await fetch(url, opts)
  } catch {
    throw new Error('서버에 연결할 수 없어요. 네트워크 연결을 확인하고 잠시 후 다시 시도해주세요.')
  }
  if (!r.ok) throw new Error(await errMessage(r, fallback))
  return r
}

/* ---------- 로그인 사용자 식별 ---------- */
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
const JH = (extra) => ({ 'Content-Type': 'application/json', ...(extra || {}) })

export async function login(email, password) {
  const r = await req(`${BASE}/auth/login`, { method: 'POST', headers: JH(), body: JSON.stringify({ email, password }) }, '로그인에 실패했어요. 이메일·비밀번호를 확인해주세요.')
  const u = await r.json(); setUser(u); return u
}

export async function signup(email, password, name, code) {
  const r = await req(`${BASE}/auth/signup`, { method: 'POST', headers: JH(), body: JSON.stringify({ email, password, name, code }) }, '회원가입에 실패했어요.')
  const u = await r.json(); setUser(u); return u
}

export async function changeName(name) {
  const r = await req(`${BASE}/auth/change-name`, { method: 'POST', headers: JH(authHeaders()), body: JSON.stringify({ name }) }, '이름 변경에 실패했어요.')
  return await r.json()
}

export async function changePassword(current_password, new_password) {
  const r = await req(`${BASE}/auth/change-password`, { method: 'POST', headers: JH(authHeaders()), body: JSON.stringify({ current_password, new_password }) }, '비밀번호 변경에 실패했어요.')
  return await r.json()
}

export async function deleteAccount(password) {
  const r = await req(`${BASE}/auth/delete-account`, { method: 'POST', headers: JH(authHeaders()), body: JSON.stringify({ password }) }, '계정 삭제에 실패했어요.')
  return await r.json()
}

export async function uploadForm(file) {
  const fd = new FormData(); fd.append('file', file)
  const r = await req(`${BASE}/forms/upload`, { method: 'POST', body: fd, headers: authHeaders() }, '양식 업로드에 실패했어요. PDF 파일인지 확인해주세요.')
  return (await r.json()).form
}

export async function generateFields(formId, concept, attachmentText = null) {
  const r = await req(`${BASE}/forms/${formId}/generate`, { method: 'POST', headers: JH(authHeaders()), body: JSON.stringify({ concept, overrides: {}, attachment_text: attachmentText || null }) }, '문서 생성에 실패했어요. 잠시 후 다시 시도해주세요.')
  return (await r.json()).result
}

export async function downloadFilled(formId, fields) {
  const r = await req(`${BASE}/forms/${formId}/download`, { method: 'POST', headers: JH(authHeaders()), body: JSON.stringify({ fields }) }, '다운로드 준비에 실패했어요.')
  return await r.json()
}

export function fileUrl(formId) { return `${BASE}/forms/${formId}/file` }
export function sourceUrl(formId) { return `${BASE}/forms/${formId}/source` }

export async function renameForm(formId, name) {
  const r = await req(`${BASE}/forms/${formId}/name`, { method: 'PATCH', headers: JH(), body: JSON.stringify({ name }) }, '이름 변경에 실패했어요.')
  return (await r.json()).filename
}

export async function deleteForm(formId) {
  const r = await req(`${BASE}/forms/${formId}`, { method: 'DELETE', headers: authHeaders() }, '삭제에 실패했어요.')
  return await r.json()
}

// 백그라운드 로드 — 실패해도 기본값 반환(화면 깨지지 않게)
export async function fetchRecent(limit = 8) {
  try {
    const r = await fetch(`${BASE}/documents/recent?limit=${limit}`, { headers: authHeaders() })
    if (!r.ok) return { items: [], count: 0, db: false }
    return await r.json()
  } catch { return { items: [], count: 0, db: false } }
}

export async function fetchIndexStats() {
  try { const r = await fetch(`${BASE}/index/stats`); return r.ok ? await r.json() : null } catch { return null }
}

export async function fetchSettings() {
  try { const r = await fetch(`${BASE}/settings`); return r.ok ? await r.json() : null } catch { return null }
}

/* ---------- 지식 베이스(RAG) ---------- */
export async function fetchKnowledge() {
  const r = await req(`${BASE}/knowledge`, { headers: authHeaders() }, '지식 목록을 불러오지 못했어요.')
  return await r.json()
}

export async function uploadKnowledge(file, category = '') {
  const fd = new FormData(); fd.append('file', file)
  if (category) fd.append('category', category)
  const r = await req(`${BASE}/knowledge/upload`, { method: 'POST', body: fd, headers: authHeaders() }, '지식 업로드에 실패했어요.')
  return await r.json()
}

export function knowledgeFileUrl(name) {
  const u = getUser()
  const e = u && u.email ? `?u=${encodeURIComponent(u.email)}` : ''
  return `${BASE}/knowledge/file/${encodeURIComponent(name)}${e}`
}

export async function renameKnowledge(name, newName) {
  const r = await req(`${BASE}/knowledge/${encodeURIComponent(name)}`, { method: 'PATCH', headers: JH(authHeaders()), body: JSON.stringify({ new_name: newName }) }, '이름 변경에 실패했어요.')
  return await r.json()
}

export async function extractKnowledge(file) {
  const fd = new FormData(); fd.append('file', file)
  const r = await req(`${BASE}/knowledge/extract`, { method: 'POST', body: fd, headers: authHeaders() }, '첨부 자료를 읽지 못했어요.')
  return await r.json()
}

export async function deleteKnowledge(name) {
  const r = await req(`${BASE}/knowledge/${encodeURIComponent(name)}`, { method: 'DELETE', headers: authHeaders() }, '삭제에 실패했어요.')
  return await r.json()
}

export async function deleteKnowledgeBulk({ names = [], all = false }) {
  const r = await req(`${BASE}/knowledge/delete`, { method: 'POST', headers: JH(authHeaders()), body: JSON.stringify({ names, all }) }, '삭제에 실패했어요.')
  return await r.json()
}
