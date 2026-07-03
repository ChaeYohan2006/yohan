import { Component } from 'react'

// 전역 에러 바운더리 — 렌더 중 예외로 흰 화면이 되는 대신 친화적 안내를 보여준다.
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, msg: '' }
  }

  static getDerivedStateFromError(err) {
    return { hasError: true, msg: (err && err.message) || '' }
  }

  componentDidCatch(err, info) {
    // 콘솔에는 상세를 남겨 디버깅 가능하게
    console.error('[TookTak] UI 오류:', err, info)
  }

  render() {
    if (!this.state.hasError) return this.props.children
    return (
      <div className="errpage">
        <div className="errpage-card">
          <div className="errpage-emoji">😢</div>
          <h1>문제가 발생했어요</h1>
          <p>화면을 표시하는 중 오류가 났어요. 새로고침하면 대부분 해결됩니다.</p>
          <div className="errpage-actions">
            <button className="btn" onClick={() => window.location.reload()}>새로고침</button>
            <button className="btn ghost" onClick={() => { this.setState({ hasError: false, msg: '' }) }}>다시 시도</button>
          </div>
          {this.state.msg && <p className="errpage-detail">상세: {this.state.msg}</p>}
          <p className="errpage-foot">계속 발생하면 잠시 후 다시 접속해주세요 · 🔒 모든 처리는 사내에서만</p>
        </div>
      </div>
    )
  }
}
