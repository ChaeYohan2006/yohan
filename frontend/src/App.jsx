import { useState, useEffect } from 'react'
import {
  uploadForm, generateFields, downloadFilled, fileUrl, sourceUrl, renameForm, deleteForm,
  fetchRecent, fetchIndexStats, fetchSettings,
  fetchKnowledge, uploadKnowledge, deleteKnowledge, deleteKnowledgeBulk, extractKnowledge,
  knowledgeFileUrl, renameKnowledge,
  login, signup, changeName, changePassword, deleteAccount, getUser, setUser, clearUser,
} from './api'

const STEPS = ['양식 업로드', '컨셉 입력', '미리보기·다운로드']

export default function App() {
  // [임시 테스트] ?boom 으로 접속하면 강제 에러 → 에러 바운더리 화면 확인용 (테스트 후 제거)
  if (typeof window !== 'undefined' && new URLSearchParams(window.location.search).has('boom')) {
    throw new Error('테스트용 강제 오류 (?boom)')
  }
  const [user, setUserState] = useState(getUser())
  const [view, setView] = useState('dashboard') // dashboard | create | manage
  const [docCount, setDocCount] = useState(null)
  const [step, setStep] = useState(0)
  const [form, setForm] = useState(null)
  const [concept, setConcept] = useState('')
  const [rows, setRows] = useState([])
  const [model, setModel] = useState('')
  const [downloaded, setDownloaded] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [preview, setPreview] = useState(null) // { url, title, downloadUrl }
  const [menu, setMenu] = useState(null) // { x, y, item:{form_id,name} }
  const [refreshKey, setRefreshKey] = useState(0) // 목록 새로고침 트리거

  const openPreview = (url, title, downloadUrl) => setPreview({ url, title, downloadUrl })
  const closePreview = () => setPreview(null)
  const openMenu = (e, item) => { e.preventDefault(); setMenu({ x: e.clientX, y: e.clientY, item }) }
  const closeMenu = () => setMenu(null)
  const refreshLists = () => setRefreshKey((k) => k + 1)

  const labelOf = (name) => form?.fields.find((f) => f.name === name)?.label || name

  async function handleRename(name) {
    const next = (name || '').trim()
    if (!next || !form || next === form.filename) return
    try {
      const saved = await renameForm(form.form_id, next)
      setForm((f) => ({ ...f, filename: saved }))
    } catch (e) { setError(e.message) }
  }

  // 목록(대시보드·문서관리)에서의 이름 변경 / 삭제
  async function handleListRename(item) {
    const next = window.prompt('새 파일 이름', item.name)
    if (next == null) return
    const name = next.trim()
    if (!name || name === item.name) return
    try { await renameForm(item.form_id, name); refreshLists() }
    catch (e) { setError(e.message) }
  }
  async function handleListDelete(item) {
    if (!window.confirm(`'${item.name}'와(과) 관련 생성 이력을 모두 삭제할까요?\n되돌릴 수 없습니다.`)) return
    try { await deleteForm(item.form_id); refreshLists() }
    catch (e) { setError(e.message) }
  }

  async function handleUpload(file) {
    if (!file) return
    setError(''); setLoading(true)
    try {
      const f = await uploadForm(file)
      setForm(f); setStep(1)
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }

  async function handleGenerate(attachmentText) {
    setError(''); setLoading(true)
    try {
      const result = await generateFields(form.form_id, concept, attachmentText)
      setModel(result.model)
      setRows(result.fields.map((f) => ({
        name: f.name, label: labelOf(f.name), value: f.value, grounded: f.grounded,
      })))
      setDownloaded(false); setStep(2)
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }

  function editValue(i, v) {
    setRows((rs) => rs.map((r, idx) => (idx === i ? { ...r, value: v } : r)))
  }

  async function handleDownload() {
    setError(''); setLoading(true)
    try {
      await downloadFilled(form.form_id,
        rows.map((r) => ({ name: r.name, value: r.value, grounded: r.grounded })))
      setDownloaded(true)
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }

  function reset() {
    setStep(0); setForm(null); setConcept(''); setRows([])
    setDownloaded(false); setError('')
  }

  function goCreate() { if (!user) { return } reset(); setView('create') }
  function goDashboard() { reset(); setView('dashboard') }
  function goManage() { if (!user) { return } reset(); setView('manage') }
  function goKnowledge() { if (!user) { return } reset(); setView('knowledge') }
  function goSettings() { if (!user) { return } reset(); setView('settings') }
  function goMyPage() { if (!user) { return } reset(); setView('mypage') }

  useEffect(() => {
    fetchRecent(1).then((r) => setDocCount(r.count ?? null))
  }, [view]) // 화면 전환 시 배지 갱신

  const groundedCount = rows.filter((r) => r.grounded).length
  const [authMode, setAuthMode] = useState(null) // null | login | signup

  // 비회원: 메인페이지 없이 로그인 화면만 전체로 띄움 (가입은 화면 내 토글, 닫기 없음 = 로그인 필수)
  if (!user) return (
    <Login initialMode={authMode === 'signup' ? 'signup' : 'login'} fullscreen
      onLogin={(u) => { setUserState(u); setAuthMode(null) }} />
  )

  if (authMode) return (
    <Login initialMode={authMode} onClose={() => setAuthMode(null)}
      onLogin={(u) => { setUserState(u); setAuthMode(null) }} />
  )

  return (
    <div className="layout">
      <Sidebar view={view} user={user} onDashboard={goDashboard} onCreate={goCreate}
        onManage={goManage} onKnowledge={goKnowledge} onSettings={goSettings}
        onMyPage={goMyPage} docCount={docCount} />

      <div className="main-col">
        <Topbar user={user} onLogin={(m) => setAuthMode(m)} onLogout={() => { clearUser(); setUserState(null) }} />

        <div className="content">
          {error && (
            <div className="alert alert-banner">
              <span>⚠ {error}</span>
              <button className="alert-x" title="닫기" onClick={() => setError('')}>✕</button>
            </div>
          )}

          {view === 'dashboard' && <Dashboard user={user} onCreate={goCreate} onManage={goManage}
            onPreview={openPreview} onMenu={openMenu} refreshKey={refreshKey} />}

          {view === 'manage' && <DocManage onCreate={goCreate}
            onPreview={openPreview} onMenu={openMenu} onDelete={handleListDelete} refreshKey={refreshKey} />}

          {view === 'knowledge' && <KnowledgeBase onPreview={openPreview} />}
          {view === 'settings' && <Settings />}
          {view === 'mypage' && <MyPage user={user} onUpdate={(u) => { setUser(u); setUserState(u) }} />}

          {view === 'create' && (
            <div className="card-wrap">
              <Stepper step={step} />
              <main className="card">
                {step === 0 && <UploadStep onUpload={handleUpload} loading={loading} />}
                {step === 1 && (
                  <ConceptStep form={form} concept={concept} setConcept={setConcept}
                    onGenerate={handleGenerate} onBack={goDashboard} onPrev={() => setStep(0)}
                    loading={loading} onPreview={openPreview} onRename={handleRename} />
                )}
                {step === 2 && (
                  <PreviewStep rows={rows} model={model} groundedCount={groundedCount}
                    editValue={editValue} onDownload={handleDownload} downloaded={downloaded}
                    fileHref={fileUrl(form.form_id)} filename={form.filename}
                    onRestart={goCreate} loading={loading} onPreview={openPreview} />
                )}
              </main>
            </div>
          )}
        </div>
      </div>

      {preview && (
        <PdfModal url={preview.url} title={preview.title}
          downloadUrl={preview.downloadUrl} onClose={closePreview} />
      )}

      {menu && (
        <ContextMenu x={menu.x} y={menu.y} onClose={closeMenu} items={[
          { label: '👁 미리보기', onClick: () => openPreview(fileUrl(menu.item.form_id), menu.item.name) },
          { label: '✎ 이름 변경', onClick: () => handleListRename(menu.item) },
          { label: '🗑 삭제', danger: true, onClick: () => handleListDelete(menu.item) },
        ]} />
      )}
    </div>
  )
}

/* ---------- 우클릭 컨텍스트 메뉴 ---------- */
function ContextMenu({ x, y, items, onClose }) {
  useEffect(() => {
    const close = () => onClose()
    document.addEventListener('click', close)
    document.addEventListener('scroll', close, true)
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('click', close)
      document.removeEventListener('scroll', close, true)
      document.removeEventListener('keydown', onKey)
    }
  }, [onClose])
  // 화면 밖으로 넘치지 않게 살짝 보정
  const style = { left: Math.min(x, window.innerWidth - 180), top: Math.min(y, window.innerHeight - 140) }
  return (
    <div className="ctx-menu" style={style} onClick={(e) => e.stopPropagation()}>
      {items.map((it) => (
        <button key={it.label} className={`ctx-item ${it.danger ? 'danger' : ''}`}
          onClick={() => { onClose(); it.onClick() }}>{it.label}</button>
      ))}
    </div>
  )
}

/* ---------- PDF 미리보기 모달 ---------- */
function PdfModal({ url, title, downloadUrl, onClose }) {
  const [state, setState] = useState({ status: 'loading' }) // loading | ok | error
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
  useEffect(() => {
    let blobUrl = null
    let alive = true
    setState({ status: 'loading' })
    fetch(url)
      .then(async (r) => {
        if (!r.ok) {
          let msg = '미리보기할 파일이 없습니다.'
          try { const b = await r.json(); msg = b.detail || msg } catch { /* noop */ }
          throw new Error(msg)
        }
        return r.blob()
      })
      .then((blob) => {
        if (!alive) return
        blobUrl = URL.createObjectURL(blob)
        setState({ status: 'ok', src: blobUrl })
      })
      .catch((e) => { if (alive) setState({ status: 'error', msg: e.message }) })
    return () => { alive = false; if (blobUrl) URL.revokeObjectURL(blobUrl) }
  }, [url])
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <b className="modal-title" title={title}>📄 {title}</b>
          <div className="modal-actions">
            <a className="btn ghost sm" href={downloadUrl || url} target="_blank" rel="noreferrer">
              새 탭
            </a>
            <button className="modal-close" onClick={onClose} aria-label="닫기">✕</button>
          </div>
        </div>
        {state.status === 'loading' && <div className="modal-msg">불러오는 중…</div>}
        {state.status === 'error' && (
          <div className="modal-msg">
            <p className="modal-msg-big">🗎 미리보기할 수 없어요</p>
            <p className="hint">{state.msg}</p>
            <p className="hint">이 문서는 서버에 원본·완성 PDF가 없을 수 있어요(다른 PC에서 업로드된 옛 기록 등).</p>
          </div>
        )}
        {state.status === 'ok' && <iframe className="modal-frame" src={state.src} title={title} />}
      </div>
    </div>
  )
}

/* ---------- 레이아웃 ---------- */
function Brand({ onHome }) {
  const [logoOk, setLogoOk] = useState(true)
  return (
    <button type="button" className="brand" onClick={onHome}
      title="홈으로" aria-label="홈으로">
      {logoOk ? (
        <img src="/logo.png" alt="TOOKTAK" className="brand-logo"
          onError={() => setLogoOk(false)} />
      ) : (
        <>
          <span className="brand-mark">🧰</span>
          <span className="brand-name">TOOKTAK</span>
        </>
      )}
    </button>
  )
}

function Sidebar({ view, user, onDashboard, onCreate, onManage, onKnowledge, onSettings, onMyPage, docCount }) {
  return (
    <aside className="sidebar">
      <Brand onHome={onDashboard} />
      <nav className="nav">
        <div className="nav-group">메인</div>
        <button className={`nav-item ${view === 'dashboard' ? 'on' : ''}`} onClick={onDashboard}>
          <span className="nav-ico">📊</span> 대시보드
        </button>
        <button className={`nav-item ${view === 'create' ? 'on' : ''} ${!user ? 'locked' : ''}`} onClick={onCreate}
          title={!user ? '로그인이 필요한 기능입니다' : undefined}>
          <span className="nav-ico">📝</span> 새 문서 작성
          {!user && <span className="nav-lock" style={{ marginLeft: 'auto' }}>🔒</span>}
        </button>
        <div className="nav-group">관리</div>
        <button className={`nav-item ${view === 'manage' ? 'on' : ''} ${!user ? 'locked' : ''}`} onClick={onManage}
          title={!user ? '로그인이 필요한 기능입니다' : undefined}>
          <span className="nav-ico">📂</span> 문서 관리
          {!user && <span className="nav-lock" style={{ marginLeft: 'auto' }}>🔒</span>}
          {user && docCount != null && docCount > 0 && <span className="nav-badge">{docCount}</span>}
        </button>
        <button className={`nav-item ${view === 'knowledge' ? 'on' : ''} ${!user ? 'locked' : ''}`} onClick={onKnowledge}
          title={!user ? '로그인이 필요한 기능입니다' : undefined}>
          <span className="nav-ico">📚</span> 지식 베이스
          {!user && <span className="nav-lock" style={{ marginLeft: 'auto' }}>🔒</span>}
        </button>
        <div className="nav-group">내 계정</div>
        <button className={`nav-item ${view === 'mypage' ? 'on' : ''} ${!user ? 'locked' : ''}`} onClick={onMyPage}
          title={!user ? '로그인이 필요한 기능입니다' : undefined}>
          <span className="nav-ico">👤</span> 마이페이지
          {!user && <span className="nav-lock" style={{ marginLeft: 'auto' }}>🔒</span>}
        </button>
        <div className="nav-group">시스템</div>
        <button className={`nav-item ${view === 'settings' ? 'on' : ''} ${!user ? 'locked' : ''}`} onClick={onSettings}
          title={!user ? '로그인이 필요한 기능입니다' : undefined}>
          <span className="nav-ico">⚙️</span> 설정
          {!user && <span className="nav-lock" style={{ marginLeft: 'auto' }}>🔒</span>}
        </button>
      </nav>
    </aside>
  )
}

function Topbar({ user, onLogin, onLogout }) {
  return (
    <header className="topbar">
      <span className="secure">● 🛡 Secure Local</span>
      <div className="topbar-right">
        {user ? (
          <>
            <span className="user">👤 {user.name || '사용자'} 님</span>
            <button className="logout" onClick={onLogout}>⎋ 로그아웃</button>
          </>
        ) : (
          <>
            <button className="logout" onClick={() => onLogin('login')}>로그인</button>
            <button className="btn" style={{ padding: '6px 14px' }} onClick={() => onLogin('signup')}>회원가입</button>
          </>
        )}
      </div>
    </header>
  )
}

/* ---------- 눈 아이콘 (뜬 눈 / 감은 눈) ---------- */
function EyeOpen() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  )
}
function EyeClosed() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M2 12s4 6 10 6 10-6 10-6" />
      <line x1="4" y1="15" x2="3" y2="17.5" />
      <line x1="8.5" y1="17.2" x2="8" y2="19.7" />
      <line x1="15.5" y1="17.2" x2="16" y2="19.7" />
      <line x1="20" y1="15" x2="21" y2="17.5" />
    </svg>
  )
}

/* ---------- 비밀번호 입력(보기/숨기기 토글) ---------- */
function PasswordInput({ value, onChange, placeholder, required, minLength, autoFocus, show: showProp, onToggleShow }) {
  const [localShow, setLocalShow] = useState(false)
  const show = showProp !== undefined ? showProp : localShow
  const toggle = onToggleShow || (() => setLocalShow((v) => !v))
  return (
    <div style={{ position: 'relative', marginBottom: '12px' }}>
      <input className="login-input" type={show ? 'text' : 'password'}
        value={value} onChange={onChange} placeholder={placeholder}
        required={required} minLength={minLength} autoFocus={autoFocus}
        style={{ marginBottom: 0, paddingRight: '42px' }} />
      <button type="button" tabIndex={-1} onClick={toggle}
        aria-label={show ? '비밀번호 숨기기' : '비밀번호 표시'}
        style={{ position: 'absolute', right: '6px', top: 0, bottom: 0, display: 'flex',
          alignItems: 'center', background: 'none', border: 'none', cursor: 'pointer',
          fontSize: '16px', padding: '0 6px', color: '#64748b' }}>
        {show ? <EyeOpen /> : <EyeClosed />}
      </button>
    </div>
  )
}

/* ---------- 로그인 / 회원가입 (비밀번호 + 가입코드) ---------- */
function Login({ onLogin, initialMode, onClose, fullscreen }) {
  const [mode, setMode] = useState(initialMode || 'login') // login | signup
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [agree, setAgree] = useState(false)
  const [showTerms, setShowTerms] = useState(false)
  const isSignup = mode === 'signup'
  async function submit(e) {
    e.preventDefault()
    setErr('')
    if (isSignup && !agree) { setErr('이용약관에 동의해주세요.'); return }
    setBusy(true)
    try {
      const u = isSignup
        ? await signup(email.trim(), password, name.trim(), code.trim())
        : await login(email.trim(), password)
      onLogin(u)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className={'login-wrap' + (fullscreen ? ' login-wrap-full' : '')} onClick={onClose}>
      <form className={'login-card' + (fullscreen ? ' login-card-lg' : '')} onSubmit={submit} onClick={(e) => e.stopPropagation()}>
        <img src="/logo.png" alt="TOOKTAK" className="login-logo"
          onError={(e) => { e.target.style.display = 'none' }} />
        <h1 className="login-title">{isSignup ? '뚝딱 회원가입' : '뚝딱 로그인'}</h1>
        <p className="login-sub">{isSignup ? '가입 코드가 있어야 등록됩니다' : '이메일과 비밀번호로 입장합니다'}</p>
        {err && <div className="alert">⚠ {err}</div>}
        <label className="field-label">이메일</label>
        <input className="login-input" type="email" required placeholder="name@aeokorea.com"
          value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
        <label className="field-label">비밀번호{isSignup ? ' (8자 이상)' : ''}</label>
        <PasswordInput required minLength={isSignup ? 8 : undefined}
          value={password} onChange={(e) => setPassword(e.target.value)} />
        {isSignup && (
          <>
            <label className="field-label">이름 (선택)</label>
            <input className="login-input" placeholder="표시할 이름"
              value={name} onChange={(e) => setName(e.target.value)} />
            <label className="field-label">가입 코드</label>
            <input className="login-input" required placeholder="가입 코드"
              value={code} onChange={(e) => setCode(e.target.value)} />
            <label className="terms-row">
              <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
              <span><b>이용약관</b> 및 <b>개인정보 처리방침</b>에 동의합니다
                <a className="terms-link" onClick={(e) => { e.preventDefault(); setShowTerms((v) => !v) }}> · 약관 보기</a>
              </span>
            </label>
            {showTerms && (
              <div className="terms-box">{'제1조(목적) 본 약관은 뚝딱(TookTak) 서비스 이용 조건을 정합니다.\n제2조(개인정보) 이메일·이름은 서비스 제공 및 이력 관리에만 사용하며, 사내(온프레미스)에서 처리되고 외부로 전송되지 않습니다.\n제3조(귀속) 업로드한 양식·생성 문서는 본인 계정에 귀속되며, 계정 삭제 시 영구 삭제됩니다.\n제4조(책임) 생성 결과의 최종 검토·활용 책임은 이용자에게 있습니다.'}</div>
            )}
          </>
        )}
        <button className="btn login-btn" disabled={busy || !email.trim() || !password || (isSignup && !agree)}>
          {busy ? '처리 중…' : (isSignup ? '회원가입' : '입장하기')}
        </button>
        <p className="login-toggle" style={{ marginTop: '14px', textAlign: 'center', cursor: 'pointer', color: '#6d28d9' }}
          onClick={() => { setErr(''); setMode(isSignup ? 'login' : 'signup') }}>
          {isSignup ? '← 로그인으로' : '회원가입 하기 →'}
        </p>
        <p className="login-foot">🔒 외부 전송 0건 · 모든 처리는 사내에서만</p>
        {onClose && (
          <p className="login-toggle" style={{ textAlign: 'center', cursor: 'pointer', color: '#94a3b8', marginTop: '6px' }}
            onClick={onClose}>닫기</p>
        )}
      </form>
    </div>
  )
}

/* ---------- 대시보드 ---------- */
// 지식 베이스 허용 파일: 확장자(.md/.txt/.pdf) 또는 MIME(application/pdf, text/*).
// 파일명 앞뒤 공백·대소문자에 강건하게 — 정상 PDF가 파일선택에서 거부되지 않도록.
function isAllowedKbFile(f) {
  if (!f) return false
  const name = (f.name || '').trim()
  if (/\.(md|markdown|txt|text|pdf)$/i.test(name)) return true
  const t = (f.type || '').toLowerCase()
  return t === 'application/pdf' || t.startsWith('text/')
}

// 한글 초성 검색: "뚝딱" → "ㄸㄸ". 파일 검색에서 초성만 쳐도 찾게 한다.
const _CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'
function chosungOf(s) {
  let out = ''
  for (const ch of (s || '')) {
    const code = ch.charCodeAt(0)
    if (code >= 0xAC00 && code <= 0xD7A3) out += _CHO[Math.floor((code - 0xAC00) / 588)]
    else out += ch
  }
  return out
}

function fmtTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const today = new Date()
  const sameDay = d.toDateString() === today.toDateString()
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  return sameDay ? `오늘 ${hh}:${mm}` : `${d.getMonth() + 1}월 ${d.getDate()}일 ${hh}:${mm}`
}

function Dashboard({ user, onCreate, onManage, onPreview, onMenu, refreshKey }) {
  const [items, setItems] = useState(null) // null=불러오는 중, []=이력 없음
  useEffect(() => {
    if (!user) { setItems([]); return }  // 비회원은 이력 조회 안 함
    fetchRecent().then((r) => {
      setItems((r.items || []).map((it) => ({
        name: it.name,
        form_id: it.form_id,
        meta: `${fmtTime(it.created_at)} · 필드 ${it.fields}개${it.model ? ` · ${it.model}` : ''}`,
        status: it.status === '완료' || it.status === 'done' ? 'done' : 'progress',
      })))
    })
  }, [refreshKey, user])
  return (
    <div className="dash">
      <h1 className="dash-title">LLM·RAG 기반 지능형 문서처리(IDP) 에이전트</h1>
      <p className="dash-sub">빈 PDF 양식과 키워드만으로 완성된 문서를 뚝딱 만들어 드립니다.</p>

      <div className="dash-cards">
        <button className="dash-card" onClick={onCreate}>
          <span className="dash-card-ico blue">📝</span>
          <div>
            <b>새 문서 작성</b>
            <p>AI가 PDF를 자동으로 작성합니다.</p>
          </div>
        </button>
        <button className="dash-card" onClick={onManage}>
          <span className="dash-card-ico gray">📂</span>
          <div>
            <b>문서 관리</b>
            <p>RAG 인덱스 및 히스토리 관리.</p>
          </div>
        </button>
      </div>

      <section className="recent">
        <div className="row-between">
          <h2>최근 작업</h2>
          <a className="link" onClick={onManage}>전체 보기 ›</a>
        </div>
        <ul className="recent-list">
          {!user ? (
            <li className="hint">로그인하면 최근 작업이 표시됩니다.</li>
          ) : items === null ? (
            <li className="hint">불러오는 중…</li>
          ) : items.length === 0 ? (
            <li className="hint">아직 생성한 문서가 없습니다. ‘새 문서 작성’으로 시작하세요.</li>
          ) : items.map((r, i) => (
            <li key={r.name + i} className="recent-item">
              <span className="file-ico">📄</span>
              <div className="recent-meta">
                {r.form_id ? (
                  <b className="file-link" title="클릭: 미리보기 · 우클릭: 메뉴"
                    onClick={() => onPreview(fileUrl(r.form_id), r.name)}
                    onContextMenu={(e) => onMenu(e, { form_id: r.form_id, name: r.name })}>{r.name}</b>
                ) : <b>{r.name}</b>}
                <span>{r.meta}</span>
              </div>
              <span className={`status ${r.status}`}>
                {r.status === 'done' ? '완료' : '처리 중'}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="about">
        <div className="about-head">
          <h2 className="about-title">뚝딱 <span className="about-en">TookTak</span></h2>
          <span className="about-tag">지능형 문서처리 · IDP</span>
        </div>
        <p className="about-lead">
          빈 양식(PDF)에 핵심 키워드만 입력하면, 사내 AI가 양식을 이해해 항목을 자동으로 채워
          <b> 완성 문서</b>를 만들어 드립니다.
        </p>
        <div className="dash-cards" style={{ marginBottom: 0 }}>
          <div className="dash-card" style={{ cursor: 'default' }}>
            <span className="dash-card-ico blue">📤</span>
            <div><b>양식 업로드</b><p>빈 PDF 양식을 올립니다</p></div>
          </div>
          <div className="dash-card" style={{ cursor: 'default' }}>
            <span className="dash-card-ico violet">💡</span>
            <div><b>컨셉 입력</b><p>핵심 키워드를 입력합니다</p></div>
          </div>
          <div className="dash-card" style={{ cursor: 'default' }}>
            <span className="dash-card-ico gray">📥</span>
            <div><b>미리보기·다운로드</b><p>완성 문서를 받습니다</p></div>
          </div>
        </div>
        <div className="about-chips">
          <span className="chip">🔒 온프레미스 처리</span>
          <span className="chip">외부 전송 0건</span>
          <span className="chip">RAG 근거 기반</span>
        </div>
      </section>
    </div>
  )
}

/* ---------- 문서 관리 ---------- */
function DocManage({ onCreate, onPreview, onMenu, onDelete, refreshKey }) {
  const [docs, setDocs] = useState([])
  const [loaded, setLoaded] = useState(false)
  const [page, setPage] = useState(1)
  useEffect(() => {
    fetchRecent(100).then((r) => { setDocs(r.items || []); setLoaded(true); setPage(1) })
  }, [refreshKey])
  const PER = 10
  const totalPages = Math.max(1, Math.ceil(docs.length / PER))
  const safePage = Math.min(page, totalPages)
  const pageItems = docs.slice((safePage - 1) * PER, safePage * PER)
  return (
    <div className="dash">
      <h1 className="dash-title">문서 관리</h1>
      <p className="dash-sub">생성한 문서를 미리보고 다운로드할 수 있어요.</p>

      <section className="recent">
        <div className="row-between">
          <h2>문서 이력 ({docs.length})</h2>
          <a className="link" style={{ cursor: 'pointer' }} onClick={onCreate}>+ 새 문서 작성</a>
        </div>
        {loaded && docs.length === 0 ? (
          <p className="hint" style={{ padding: '24px 0', textAlign: 'center' }}>
            아직 생성한 문서가 없어요. <b>새 문서 작성</b>으로 시작하세요.
          </p>
        ) : (
          <>
          <div className="doc-table-wrap">
            <table className="doc-table">
              <thead>
                <tr><th>문서</th><th>필드</th><th>근거율</th><th>모델</th><th>상태</th><th>생성</th><th>받기</th><th>삭제</th></tr>
              </thead>
              <tbody>
                {pageItems.map((d, i) => (
                  <tr key={d.form_id || i}>
                    <td className="doc-name">
                      📄 {d.form_id ? (
                        <span className="file-link" title="클릭: 미리보기 · 우클릭: 메뉴"
                          onClick={() => onPreview(fileUrl(d.form_id), d.name)}
                          onContextMenu={(e) => onMenu(e, { form_id: d.form_id, name: d.name })}>{d.name}</span>
                      ) : d.name}
                    </td>
                    <td>{d.fields}개</td>
                    <td>{Math.round((d.grounded || 0) * 100)}%</td>
                    <td className="doc-model">{d.model}</td>
                    <td>
                      <span className={`status ${d.status === '완료' || d.status === 'done' ? 'done' : 'progress'}`}>
                        {d.status}
                      </span>
                    </td>
                    <td className="doc-date">{fmtTime(d.created_at)}</td>
                    <td>
                      {d.form_id ? (
                        <a className="dl-link" href={`${fileUrl(d.form_id)}?dl=1`} download={d.name}
                          title="다운로드">⬇ 받기</a>
                      ) : '—'}
                    </td>
                    <td>
                      {d.form_id ? (
                        <button className="del-btn" title="삭제"
                          onClick={() => onDelete({ form_id: d.form_id, name: d.name })}>🗑</button>
                      ) : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {totalPages > 1 && (
            <div className="pager">
              <button className="pg" disabled={safePage === 1}
                onClick={() => setPage(safePage - 1)}>‹</button>
              {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
                <button key={p} className={`pg ${p === safePage ? 'on' : ''}`}
                  onClick={() => setPage(p)}>{p}</button>
              ))}
              <button className="pg" disabled={safePage === totalPages}
                onClick={() => setPage(safePage + 1)}>›</button>
            </div>
          )}
          </>
        )}
      </section>
    </div>
  )
}

/* ---------- 설정 ---------- */
/* ---------- 지식 베이스(RAG) — 사용자별 개인 지식 ---------- */
function fmtSize(n) {
  if (n == null) return ''
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

function KnowledgeBase({ onPreview }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [page, setPage] = useState(1)
  const [menu, setMenu] = useState(null) // { x, y, name }
  const [query, setQuery] = useState('')
  const [cat, setCat] = useState('') // 보기 필터 + 업로드 대상(통합)
  const [selected, setSelected] = useState(() => new Set())
  const [drag, setDrag] = useState(false)

  async function load() {
    try { setData(await fetchKnowledge()); setSelected(new Set()) } catch (e) { setErr(e.message) }
  }
  useEffect(() => { load() }, [])

  async function uploadFiles(fileList) {
    const arr = [...(fileList || [])].filter(isAllowedKbFile)
    if (!arr.length) { setErr('md·txt·PDF 파일만 올릴 수 있어요.'); return }
    const c = cat.trim()
    const upCat = (c === '' || c === '전체' || c === '기본') ? '' : c
    setErr(''); setMsg(''); setBusy(true)
    let ok = 0
    for (let i = 0; i < arr.length; i++) {
      setMsg(`업로드 중… (${i + 1}/${arr.length}) ${arr[i].name}`)
      try { await uploadKnowledge(arr[i], upCat); ok++ } catch (e) { setErr(`${arr[i].name}: ${e.message}`) }
    }
    setMsg(`${ok}/${arr.length}개 추가 완료${ok < arr.length ? ` (실패 ${arr.length - ok})` : ''}`)
    await load(); setBusy(false)
  }
  function onPick(e) { const fs = [...e.target.files]; e.target.value = ''; uploadFiles(fs) }

  // 폴더 드롭 지원: 디렉터리 엔트리를 재귀로 순회해 파일을 모은다
  function entriesToFiles(entries) {
    const files = []
    const walk = (entry) => new Promise((resolve) => {
      if (!entry) return resolve()
      if (entry.isFile) { entry.file((f) => { files.push(f); resolve() }, () => resolve()); return }
      const reader = entry.createReader()
      const readBatch = () => reader.readEntries(async (ents) => {
        if (!ents.length) return resolve()
        for (const e of ents) await walk(e)
        readBatch()
      }, () => resolve())
      readBatch()
    })
    return (async () => { for (const en of entries) await walk(en); return files })()
  }
  function onDrop(e) {
    e.preventDefault(); setDrag(false)
    if (busy) return
    const dt = e.dataTransfer
    const entries = []
    if (dt.items && dt.items.length && dt.items[0].webkitGetAsEntry) {
      for (const it of dt.items) { const en = it.webkitGetAsEntry(); if (en) entries.push(en) }
    }
    if (entries.length) entriesToFiles(entries).then(uploadFiles)
    else uploadFiles(dt.files)
  }

  async function onDelete(name) {
    if (!window.confirm(`'${name}'을(를) 지식에서 삭제할까요?\n되돌릴 수 없습니다.`)) return
    setErr(''); setMsg(''); setBusy(true)
    try { await deleteKnowledge(name); await load() } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  function onPreviewDoc(name) {
    setMenu(null)
    const url = knowledgeFileUrl(name)
    if (name.toLowerCase().endsWith('.pdf')) onPreview(url, name, url)
    else window.open(url, '_blank')
  }
  async function onRename(name) {
    setMenu(null)
    const next = window.prompt('새 문서 이름', name)
    if (next == null) return
    const nn = next.trim()
    if (!nn || nn === name) return
    setErr(''); setMsg(''); setBusy(true)
    try { const r = await renameKnowledge(name, nn); setMsg(`이름 변경됨 → ${r.name}`); await load() }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  async function onBulkDelete() {
    const names = [...selected]
    if (!names.length) return
    if (!window.confirm(`선택한 ${names.length}개 문서를 삭제할까요?\n되돌릴 수 없습니다.`)) return
    setErr(''); setMsg(''); setBusy(true)
    try { await deleteKnowledgeBulk({ names }); setMsg(`${names.length}개 삭제됨`); await load() }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  async function onClearAll() {
    if (!window.confirm(`내 지식 문서를 전부 삭제할까요?\n되돌릴 수 없습니다.`)) return
    setErr(''); setMsg(''); setBusy(true)
    try { await deleteKnowledgeBulk({ all: true }); setMsg('전체 삭제됨'); await load() }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const items = data?.items || []
  const catOf = (it) => it.category || '기본'
  const knownCats = Array.from(new Set([...(data?.categories || []), ...items.map(catOf)]))
  const cw = cat.trim()
  const upCatLabel = (cw === '' || cw === '전체' || cw === '기본') ? '기본' : cw
  const qraw = query.trim()
  const q = qraw.toLowerCase()
  const qCho = qraw.length > 0 && /^[ㄱ-ㅎ]+$/.test(qraw)  // 순수 초성만 입력했나
  const filtered = items.filter((it) =>
    (cw === '' || cw === '전체' || catOf(it) === cw) &&
    (!q || it.name.toLowerCase().includes(q) || (qCho && chosungOf(it.name).includes(qraw))))

  const PER = 10
  const totalPages = Math.max(1, Math.ceil(filtered.length / PER))
  const safePage = Math.min(page, totalPages)
  const pageItems = filtered.slice((safePage - 1) * PER, safePage * PER)
  const allFilteredSelected = filtered.length > 0 && filtered.every((it) => selected.has(it.name))

  function toggle(name) {
    setSelected((s) => { const n = new Set(s); n.has(name) ? n.delete(name) : n.add(name); return n })
  }
  function toggleAllFiltered() {
    setSelected((s) => {
      const n = new Set(s)
      if (allFilteredSelected) filtered.forEach((it) => n.delete(it.name))
      else filtered.forEach((it) => n.add(it.name))
      return n
    })
  }

  return (
    <div className="dash">
      <h1 className="dash-title">📚 지식 베이스 (RAG)</h1>
      <p className="dash-sub">
        내 문서를 올리면 RAG 근거로 쓰입니다. <b>나만</b> 볼 수 있고(개인 격리), 모든 처리는 사내에서만 — 외부 전송 0건.
      </p>

      {err && <div className="alert">⚠ {err}</div>}
      {msg && (
        <div className={`alert ${busy ? 'alert-busy' : 'alert-ok'}`}>
          {busy ? <span className="spin-sm" /> : '✓ '}{msg}
        </div>
      )}

      <section className="kb-stats">
        <div className="kb-stat"><b>{items.length}</b><span>내 문서</span></div>
        <div className="kb-stat"><b>{data?.total_chunks ?? 0}</b><span>인덱싱 청크</span></div>
        <div className="kb-stat"><b className="kb-sm">{data?.embed_model || '—'}</b><span>임베딩 모델</span></div>
        <div className="kb-stat"><b className="kb-sm">{data?.vector_db || '—'}</b><span>벡터 DB</span></div>
      </section>

      <section className="recent">
        <div className="kb-toolbar">
          <input className="kb-search" placeholder="🔍 파일 검색…"
            value={query} onChange={(e) => { setQuery(e.target.value); setPage(1) }} />
          <select className="kb-cat" value={knownCats.includes(cat) || cat === '' ? cat : '__custom__'}
            onChange={(e) => {
              const v = e.target.value
              if (v === '__new__') {
                const nn = (window.prompt('새 카테고리 이름을 입력하세요') || '').trim()
                if (nn) { setCat(nn); setPage(1) }
              } else if (v !== '__custom__') { setCat(v); setPage(1) }
            }}>
            <option value="">📂 전체 카테고리</option>
            {knownCats.map((c) => <option key={c} value={c}>{c}</option>)}
            {cat && !knownCats.includes(cat) && <option value="__custom__">{cat} (현재)</option>}
            <option value="__new__">+ 새 카테고리…</option>
          </select>
          <span className="kb-toolbar-sp" />
          {selected.size > 0 && (
            <button className="btn ghost" style={{ padding: '8px 14px' }} disabled={busy}
              onClick={onBulkDelete}>🗑 선택 삭제 ({selected.size})</button>
          )}
          <button className="btn ghost danger" style={{ padding: '8px 14px' }}
            disabled={busy || items.length === 0} onClick={onClearAll}>전체 삭제</button>
        </div>
        <div className={`kb-drop ${drag ? 'on' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
          onDragLeave={() => setDrag(false)} onDrop={onDrop}>
          📥 <b className="cat-badge">{upCatLabel}</b> 카테고리로 — 파일이나 <b>폴더</b>를 <b>끌어다 놓거나</b>
          <label className="kb-drop-link">{busy ? '처리 중…' : '＋ 파일 선택'}
            <input type="file" accept=".md,.txt,.pdf" multiple hidden disabled={busy} onChange={onPick} />
          </label>
          <label className="kb-drop-link">＋ 폴더 선택
            <input type="file" webkitdirectory="" directory="" multiple hidden disabled={busy} onChange={onPick} />
          </label>
          <span className="hint">md·txt·PDF · 폴더째도 OK · 한꺼번에 인덱싱 (상단 카테고리로 분류·필터)</span>
        </div>
        <h2 style={{ marginTop: 14 }}>내 지식 문서 ({filtered.length}{filtered.length !== items.length ? `/${items.length}` : ''})</h2>
        {!data ? (
          <p className="hint" style={{ padding: '24px 0', textAlign: 'center' }}>불러오는 중…</p>
        ) : items.length === 0 ? (
          <p className="hint" style={{ padding: '24px 0', textAlign: 'center' }}>
            아직 올린 지식 문서가 없어요. <b>+ 문서 추가</b>로 md·txt·PDF를 올려보세요.
          </p>
        ) : filtered.length === 0 ? (
          <p className="hint" style={{ padding: '24px 0', textAlign: 'center' }}>검색/필터 결과가 없어요.</p>
        ) : (
          <>
          <div className="doc-table-wrap">
            <table className="doc-table">
              <thead><tr>
                <th style={{ width: 36 }}><input type="checkbox" checked={allFilteredSelected}
                  onChange={toggleAllFiltered} title="필터된 전체 선택" /></th>
                <th>문서</th><th>카테고리</th><th>크기</th><th>청크</th><th>삭제</th>
              </tr></thead>
              <tbody>
                {pageItems.map((it) => (
                  <tr key={it.name} className={selected.has(it.name) ? 'row-sel' : ''}
                    onContextMenu={(e) => { e.preventDefault(); setMenu({ x: e.clientX, y: e.clientY, name: it.name }) }}>
                    <td><input type="checkbox" checked={selected.has(it.name)}
                      onChange={() => toggle(it.name)} /></td>
                    <td><span className="file-link" title="클릭: 미리보기 · 우클릭: 메뉴"
                      onClick={() => onPreviewDoc(it.name)}>📄 {it.name}</span></td>
                    <td>{it.category
                      ? <span className="cat-badge">{it.category}</span>
                      : <span className="hint">기본</span>}</td>
                    <td>{fmtSize(it.size)}</td>
                    <td>{it.chunks}</td>
                    <td>
                      <button title="삭제" disabled={busy} onClick={() => onDelete(it.name)}
                        style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '15px' }}>🗑</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {totalPages > 1 && (
            <div className="pager">
              <button className="pg" disabled={safePage === 1}
                onClick={() => setPage(safePage - 1)}>‹</button>
              {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
                <button key={p} className={`pg ${p === safePage ? 'on' : ''}`}
                  onClick={() => setPage(p)}>{p}</button>
              ))}
              <button className="pg" disabled={safePage === totalPages}
                onClick={() => setPage(safePage + 1)}>›</button>
            </div>
          )}
          </>
        )}
        <p className="hint" style={{ marginTop: 12 }}>
          ※ 지원 형식: md · txt · PDF(텍스트). 올린 즉시 인덱싱되어 다음 문서 생성부터 근거로 쓰입니다. · 한 페이지에 {PER}개씩 표시
        </p>
      </section>
      {menu && (
        <ContextMenu x={menu.x} y={menu.y} onClose={() => setMenu(null)}
          items={[
            { label: '👁 미리보기', onClick: () => onPreviewDoc(menu.name) },
            { label: '✎ 이름 수정', onClick: () => onRename(menu.name) },
          ]} />
      )}
    </div>
  )
}

function Settings() {
  const [cfg, setCfg] = useState(null)
  useEffect(() => { fetchSettings().then(setCfg) }, [])
  const row = (label, val) => (
    <div className="set-row"><span>{label}</span><b>{val ?? '—'}</b></div>
  )
  return (
    <div className="dash">
      <h1 className="dash-title">설정</h1>
      <p className="dash-sub">시스템 구성과 연결 상태 — 온프레미스 · 읽기 전용</p>

      <section className="recent" style={{ marginBottom: 18 }}>
        <h2>연결 상태</h2>
        <ul className="conn-list">
          {cfg ? Object.entries(cfg.connections).map(([k, v]) => (
            <li key={k} className="conn-row">
              <span className={`conn-dot ${v ? 'on' : 'off'}`} />
              <span className="conn-name">{k}</span>
              <span className={`status ${v ? 'done' : 'progress'}`}>{v ? '연결됨' : '끊김'}</span>
            </li>
          )) : <li className="hint">확인 중…</li>}
        </ul>
      </section>

      <section className="recent" style={{ marginBottom: 18 }}>
        <h2>AI 모델 &amp; 검색</h2>
        <div className="set-grid">
          {row('생성 LLM', cfg?.llm_model)}
          {row('임베딩 모델', cfg?.embed_model)}
          {row('벡터 DB', cfg?.vector_db)}
          {row('검색 방식', cfg?.retrieval)}
          {row('top-k', cfg?.top_k)}
          {row('청크 크기 / 오버랩', cfg ? `${cfg.chunk_size} / ${cfg.chunk_overlap}` : null)}
          {row('인덱싱된 청크', cfg?.chunks)}
          {row('외부 호출', cfg ? `${cfg.external_calls}건` : null)}
          {row('Ollama', cfg?.ollama_url)}
          {row('담당자', cfg?.user)}
        </div>
      </section>
    </div>
  )
}

/* ---------- 비밀번호 변경 ---------- */
function NameChange({ user, onUpdate }) {
  const [name, setName] = useState(user?.name || '')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  async function submit(e) {
    e.preventDefault()
    setMsg(null)
    const nm = name.trim()
    if (!nm) { setMsg({ ok: false, text: '이름을 입력하세요.' }); return }
    if (nm === (user?.name || '')) { setMsg({ ok: false, text: '기존 이름과 동일합니다.' }); return }
    setBusy(true)
    try {
      const r = await changeName(nm)
      onUpdate({ ...user, name: r.name })
      setMsg({ ok: true, text: '이름이 변경되었습니다.' })
    } catch (e) { setMsg({ ok: false, text: e.message }) } finally { setBusy(false) }
  }
  return (
    <section className="recent" style={{ marginTop: 18, background: '#f7f9fc', borderColor: '#e5e9f2' }}>
      <h2>이름 변경</h2>
      <form onSubmit={submit} style={{ maxWidth: 360 }}>
        <label className="field-label">표시 이름</label>
        <input className="login-input" value={name} maxLength={50} placeholder="표시할 이름"
          onChange={(e) => setName(e.target.value)} />
        {msg && <div className={msg.ok ? 'hint' : 'alert'} style={{ marginTop: 8 }}>{msg.ok ? '✓ ' : '⚠ '}{msg.text}</div>}
        <button className="btn" style={{ marginTop: 10 }} disabled={busy || !name.trim()}>{busy ? '변경 중…' : '이름 변경'}</button>
      </form>
    </section>
  )
}

function PasswordChange() {
  const [cur, setCur] = useState('')
  const [nw, setNw] = useState('')
  const [nw2, setNw2] = useState('')
  const [msg, setMsg] = useState(null)
  const [curErr, setCurErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [showAll, setShowAll] = useState(false)
  const eyeProps = { show: showAll, onToggleShow: () => setShowAll((v) => !v) }
  // 실시간 검증(입력하는 동안)
  const nwShort = nw.length > 0 && nw.length < 8
  const nwSame = nw.length > 0 && nw === cur  // 현재 비밀번호와 동일
  const nw2Match = nw.length >= 8 && !nwSame && nw2.length > 0 && nw === nw2
  const nw2Mismatch = nw2.length > 0 && nw !== nw2
  const valid = cur.length > 0 && nw.length >= 8 && !nwSame && nw === nw2
  async function submit(e) {
    e.preventDefault()
    setMsg(null); setCurErr('')
    if (!valid) return  // 인라인 메시지가 이미 안내(버튼도 비활성)
    setBusy(true)
    try {
      await changePassword(cur, nw)
      setMsg({ ok: true, text: '비밀번호가 변경되었습니다.' })
      setCur(''); setNw(''); setNw2('')
    } catch (e) {
      // 현재 비밀번호 불일치 → 해당 칸 아래 인라인 빨간 글씨
      if (/현재 비밀번호|올바르지|일치하지/.test(e.message)) setCurErr('비밀번호가 일치하지 않습니다')
      else setMsg({ ok: false, text: e.message })
    } finally { setBusy(false) }
  }
  return (
    <section className="recent" style={{ marginTop: 18, background: '#f7f9fc', borderColor: '#e5e9f2' }}>
      <h2>비밀번호 변경</h2>
      <form onSubmit={submit} style={{ maxWidth: 360 }}>
        <label className="field-label">현재 비밀번호</label>
        <PasswordInput {...eyeProps} required value={cur}
          onChange={(e) => { setCur(e.target.value); setCurErr('') }} />
        {curErr && <div className="field-err">{curErr}</div>}
        <label className="field-label">새 비밀번호 (8자 이상)</label>
        <PasswordInput {...eyeProps} required minLength={8} value={nw} onChange={(e) => setNw(e.target.value)} />
        {nwShort && <div className="field-err">8자 이상이어야 합니다</div>}
        {!nwShort && nwSame && <div className="field-err">이전 비밀번호는 사용할 수 없습니다</div>}
        <label className="field-label">새 비밀번호 확인</label>
        <PasswordInput {...eyeProps} required value={nw2} onChange={(e) => setNw2(e.target.value)} />
        {nw2Match && <div className="field-ok">맞는 비번입니다</div>}
        {nw2Mismatch && <div className="field-err">새 비밀번호가 일치하지 않습니다</div>}
        {msg && <div className={msg.ok ? 'hint' : 'alert'} style={{ marginTop: 8 }}>{msg.ok ? '✓ ' : '⚠ '}{msg.text}</div>}
        <button className="btn" style={{ marginTop: 10 }} disabled={busy || !valid}>{busy ? '변경 중…' : '비밀번호 변경'}</button>
      </form>
    </section>
  )
}

/* ---------- 계정 삭제 (위험 구역) ---------- */
function AccountDelete() {
  const [pw, setPw] = useState('')
  const [err, setErr] = useState('')
  const [pwErr, setPwErr] = useState('')
  const [busy, setBusy] = useState(false)
  async function onDelete(e) {
    e.preventDefault()
    setErr(''); setPwErr('')
    if (!pw) return
    if (!window.confirm('정말로 계정을 영구 삭제하시겠습니까?\n작성한 양식·문서가 모두 삭제되며 되돌릴 수 없습니다.')) return
    setBusy(true)
    try {
      await deleteAccount(pw)
      alert('계정이 영구 삭제되었습니다.')
      clearUser()
      window.location.reload()
    } catch (e) {
      // 비밀번호 불일치 → 해당 칸 아래 인라인 빨간 글씨(위 비밀번호 변경과 동일)
      if (/비밀번호|올바르지|일치하지/.test(e.message)) setPwErr('비밀번호가 일치하지 않습니다')
      else setErr(e.message)
    } finally { setBusy(false) }
  }
  return (
    <section className="recent set-secure" style={{ marginTop: 18, borderColor: '#fca5a5', background: '#fef2f2' }}>
      <form onSubmit={onDelete} style={{ width: '100%', maxWidth: 360 }}>
        <h2 style={{ color: '#dc2626', marginBottom: 6 }}>위험 구역 · 계정 삭제</h2>
        <p className="hint" style={{ marginBottom: 10 }}>계정과 내가 만든 모든 양식·문서가 영구 삭제됩니다. 되돌릴 수 없습니다.</p>
        <label className="field-label">비밀번호 확인</label>
        <PasswordInput value={pw} onChange={(e) => { setPw(e.target.value); setPwErr('') }} />
        {pwErr && <div className="field-err">{pwErr}</div>}
        {err && <div className="alert" style={{ marginTop: 8 }}>⚠ {err}</div>}
        <button className="btn" style={{ marginTop: 10, background: '#dc2626' }} disabled={busy || !pw}>{busy ? '삭제 중…' : '계정 영구 삭제'}</button>
      </form>
    </section>
  )
}

/* ---------- 마이페이지 ---------- */
function MyPage({ user, onUpdate }) {
  return (
    <div className="dash">
      <h1 className="dash-title">마이페이지</h1>
      <p className="dash-sub">계정 정보 관리 — 이름·비밀번호 변경 및 회원 탈퇴</p>
      <NameChange user={user} onUpdate={onUpdate} />
      <PasswordChange />
      <AccountDelete />
    </div>
  )
}

/* ---------- 작성 마법사 (기존 스텝) ---------- */
function Stepper({ step }) {
  return (
    <ol className="stepper">
      {STEPS.map((label, i) => (
        <li key={i} className={i === step ? 'active' : i < step ? 'done' : ''}>
          <span className="dot">{i < step ? '✓' : i + 1}</span>
          {label}
        </li>
      ))}
    </ol>
  )
}

function UploadStep({ onUpload, loading }) {
  const [dragging, setDragging] = useState(false)
  return (
    <div
      className={`dropzone ${dragging ? 'drag' : ''}`}
      onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => { e.preventDefault(); setDragging(false); onUpload(e.dataTransfer.files[0]) }}
    >
      <p className="big">📄 빈 PDF 양식을 끌어다 놓거나 선택하세요</p>
      <p className="hint">AcroForm 입력 필드가 있는 견적서·신청서 등</p>
      <label className="btn">
        {loading ? '분석 중…' : '파일 선택'}
        <input type="file" accept="application/pdf" hidden disabled={loading}
          onChange={(e) => onUpload(e.target.files[0])} />
      </label>
    </div>
  )
}

const GEN_STEPS = [
  { ico: '🔍', text: '사내 문서에서 근거를 찾는 중', sub: '하이브리드 검색 · BM25 + Granite 임베딩' },
  { ico: '🎯', text: '가장 정확한 근거를 고르는 중', sub: '2단계 정밀 검색 · cross-encoder 리랭킹' },
  { ico: '✍️', text: '근거를 바탕으로 항목을 채우는 중', sub: '로컬 LLM · Qwen3 8B (환각 제어)' },
  { ico: '🔒', text: '모든 처리를 기기 안에서 끝내는 중', sub: '외부 전송 0건 · 완전 로컬' },
]

function GeneratingOverlay({ filename, fields }) {
  const [i, setI] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setI((x) => (x + 1) % GEN_STEPS.length), 2800)
    return () => clearInterval(t)
  }, [])
  const s = GEN_STEPS[i]
  return (
    <div className="gen-overlay">
      <div className="gen-spinner" />
      <div className="gen-step" key={i}>
        <div className="gen-ico">{s.ico}</div>
        <b>{s.text}</b>
        <p>{s.sub}</p>
      </div>
      <ol className="gen-track">
        {GEN_STEPS.map((g, idx) => (
          <li key={idx} className={idx === i ? 'on' : idx < i ? 'done' : ''} />
        ))}
      </ol>
      <p className="gen-foot">{filename} · 필드 {fields}개 채우는 중 — 로컬 LLM, 보통 20~30초</p>
    </div>
  )
}

function ConceptStep({ form, concept, setConcept, onGenerate, onBack, onPrev, loading, onPreview, onRename }) {
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState(form.filename)
  // 참고 자료 첨부 (여러 개 + 드래그앤드롭)
  const [saveToKb, setSaveToKb] = useState(false)
  const [attachList, setAttachList] = useState([]) // [{ name, text?, saved }]
  const [attaching, setAttaching] = useState(false)
  const [attachErr, setAttachErr] = useState('')
  const [adrag, setAdrag] = useState(false)

  async function addFiles(fileList) {
    const arr = [...(fileList || [])].filter(isAllowedKbFile)
    if (!arr.length) { setAttachErr('md·txt·PDF 파일만 첨부할 수 있어요.'); return }
    setAttachErr(''); setAttaching(true)
    for (const file of arr) {
      try {
        if (saveToKb) {
          const r = await uploadKnowledge(file)
          setAttachList((l) => (l.some((a) => a.name === r.name && a.saved) ? l : [...l, { name: r.name, saved: true }]))
        } else {
          const r = await extractKnowledge(file)
          setAttachList((l) => (l.some((a) => a.name === r.name && !a.saved) ? l : [...l, { name: r.name, text: r.text, saved: false, file }]))
        }
      } catch (e) { setAttachErr(`${file.name}: ${e.message}`) }
    }
    setAttaching(false)
  }
  function onAttachPick(e) { const fs = [...e.target.files]; e.target.value = ''; addFiles(fs) }
  function onAttachDrop(e) { e.preventDefault(); setAdrag(false); if (!attaching) addFiles(e.dataTransfer.files) }
  function removeAttach(i) { setAttachList((l) => l.filter((_, idx) => idx !== i)) }
  // 체크박스를 켜면 이미 첨부된 '이번 문서만 참고' 자료들을 실제로 지식베이스에 저장 + 태그 갱신
  async function onToggleSaveKb(checked) {
    setSaveToKb(checked)
    if (!checked) return  // 해제: 이미 저장된 건 그대로 두고, 이후 첨부만 임시 처리
    const temps = attachList.filter((a) => !a.saved && a.file)
    if (!temps.length) return
    setAttachErr(''); setAttaching(true)
    for (const t of temps) {
      try {
        const r = await uploadKnowledge(t.file)
        setAttachList((l) => l.map((a) => (a.name === t.name && !a.saved ? { name: r.name, saved: true } : a)))
      } catch (e) { setAttachErr(`${t.name}: ${e.message}`) }
    }
    setAttaching(false)
  }
  const ephemeralText = attachList.filter((a) => !a.saved && a.text).map((a) => `[${a.name}]\n${a.text}`).join('\n\n')
  if (loading) return <GeneratingOverlay filename={form.filename} fields={form.fields.length} />
  function saveName() {
    setEditing(false)
    onRename(name)
  }
  return (
    <div>
      <div className="row-between">
        {editing ? (
          <input className="title-input" value={name} autoFocus
            onChange={(e) => setName(e.target.value)}
            onBlur={saveName}
            onKeyDown={(e) => {
              if (e.key === 'Enter') saveName()
              if (e.key === 'Escape') { setName(form.filename); setEditing(false) }
            }} />
        ) : (
          <h2 className="concept-title">
            <span className="file-link" title="원본 미리보기"
              onClick={() => onPreview(sourceUrl(form.form_id), form.filename)}>
              {form.filename}
            </span>
            <button className="rename-btn" title="이름 변경"
              onClick={() => { setName(form.filename); setEditing(true) }}>✎</button>
          </h2>
        )}
        <span className="badge">필드 {form.fields.length}개 추출됨</span>
      </div>
      <div className="chips">
        {form.fields.map((f) => (
          <span key={f.name} className="chip">{f.label || f.name}</span>
        ))}
      </div>
      <label className="field-label">어떤 문서를 작성할까요? (컨셉·지시)</label>
      <textarea className="textarea" rows={3}
        placeholder="예: 스마트인재개발원이 발행하는 클라우드 서버 구축 견적. 단가 300만원, 수량 2대."
        value={concept} onChange={(e) => setConcept(e.target.value)} />

      <div className="attach-box">
        <div className="row-between">
          <label className="field-label" style={{ margin: 0 }}>📎 참고 자료 첨부 <span className="hint">(선택 · 여러 개 · md·txt·PDF)</span></label>
          <label className="attach-save">
            <input type="checkbox" checked={saveToKb} onChange={(e) => onToggleSaveKb(e.target.checked)} />
            내 지식 베이스에 저장
          </label>
        </div>
        {attachErr && <div className="alert" style={{ marginTop: 8 }}>⚠ {attachErr}</div>}
        <div className={`kb-drop ${adrag ? 'on' : ''}`} style={{ marginTop: 8 }}
          onDragOver={(e) => { e.preventDefault(); setAdrag(true) }}
          onDragLeave={() => setAdrag(false)} onDrop={onAttachDrop}>
          📥 파일을 <b>끌어다 놓거나</b>
          <label className="kb-drop-link">{attaching ? '읽는 중…' : '＋ 파일 선택'}
            <input type="file" accept=".md,.txt,.pdf" multiple hidden disabled={attaching} onChange={onAttachPick} />
          </label>
          <span className="hint">{saveToKb ? '지식 베이스에 저장' : '이번 문서에만 참고'} · 여러 개 가능</span>
        </div>
        {attachList.length > 0 && (
          <div className="attach-list">
            {attachList.map((a, i) => (
              <div className="attach-chip" key={a.name + i}>
                <span>📄 {a.name}</span>
                <span className={`tag ${a.saved ? 'tag-save' : 'tag-temp'}`}>
                  {a.saved ? '지식 베이스 저장됨' : '이번 문서에만 참고'}
                </span>
                <button className="attach-x" title="제거" onClick={() => removeAttach(i)}>✕</button>
              </div>
            ))}
          </div>
        )}
        <p className="hint" style={{ marginTop: 6 }}>
          체크하면 영구 저장(이후 생성에도 사용), 해제하면 이번 문서 생성에만 참고합니다.
        </p>
      </div>

      <div className="actions">
        <button className="btn ghost" onClick={onPrev} disabled={loading}>← 이전</button>
        <button className="btn ghost" onClick={onBack} disabled={loading}>대시보드</button>
        <button className="btn" style={{ marginLeft: 'auto' }}
          onClick={() => onGenerate(ephemeralText || null)}
          disabled={loading || !concept.trim()}>
          {loading ? '생성 중… (로컬 LLM)' : '문서 생성'}
        </button>
      </div>
    </div>
  )
}

function PreviewStep({
  rows, model, groundedCount, editValue, onDownload, downloaded, fileHref, filename,
  onRestart, loading, onPreview,
}) {
  return (
    <div>
      <div className="row-between">
        <h2>
          미리보기
          {downloaded && (
            <span className="file-link sub" title="완성 PDF 미리보기"
              onClick={() => onPreview(fileHref, filename || '완성 PDF')}> · {filename}</span>
          )}
        </h2>
        <span className="badge">{model} · 근거 기반 {groundedCount}/{rows.length}</span>
      </div>
      <p className="hint">
        값을 직접 수정할 수 있습니다. <b className="g-on">근거</b>는 사내 문서에서 찾은 값,
        <b className="g-off"> 추론</b>은 모델이 계산·추정한 값입니다.
      </p>
      <table className="preview">
        <thead><tr><th>항목</th><th>값</th><th>출처</th></tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.name}>
              <td className="label-cell">{r.label}</td>
              <td>
                <input className="cell-input" value={r.value}
                  onChange={(e) => editValue(i, e.target.value)} />
              </td>
              <td>
                <span className={r.grounded ? 'g-on' : 'g-off'}>
                  {r.grounded ? '근거' : '추론'}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="actions">
        <button className="btn ghost" onClick={onRestart} disabled={loading}>새 문서</button>
        <button className="btn" onClick={onDownload} disabled={loading}>
          {loading ? '주입 중…' : 'PDF 생성'}
        </button>
        {downloaded && (
          <button className="btn primary" onClick={() => onPreview(fileHref, filename || '완성 PDF')}>
            👁 완성 PDF 미리보기
          </button>
        )}
      </div>
    </div>
  )
}
