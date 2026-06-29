"""뚝딱(TookTak) 백엔드 진입점.

완전 로컬 구조: 외부 네트워크 호출 0건. LLM·임베딩 모두 로컬 Ollama 사용.
실행:  uv run uvicorn app.main:app --reload
문서:  http://localhost:8000/docs
"""
import os

# fastembed 리랭커(jina) 모델 다운로드/로드 시 HF xet 백엔드가 권한오류로 실패 → 비활성화.
# (이게 없으면 cross-encoder 리랭킹이 조용히 실패해 RRF로 폴백됨)
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import BACKEND_DIR, settings


def _knowledge_sig() -> str:
    """지식 코퍼스(파일 경로·크기·수정시각)의 서명 — 변경 감지용."""
    import hashlib

    kdir = settings.knowledge_dir
    parts = []
    for p in sorted(kdir.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt"):
            st = p.stat()
            parts.append(f"{p.relative_to(kdir)}:{st.st_size}:{int(st.st_mtime)}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def _reindex_if_needed() -> None:
    """임베딩 차원 변경 또는 지식 코퍼스 변경 시 인덱스를 자동 재구축한다.

    임베디드 Qdrant 는 단일 프로세스 락이라 외부 스크립트로 재인덱싱할 수 없다.
    Qdrant 락을 쥔 백엔드 자신이 시작 시 점검·복구하는 것이 가장 안전하다.
    - dense 차원 != 현재 임베더 차원(모델 교체), 또는
    - 지식 파일 추가/수정/삭제(서명 변경) 시 재인덱싱.
    """
    import logging

    log = logging.getLogger("uvicorn.error")
    try:
        from app.services.orchestrator import orchestrator

        rag = orchestrator.rag
        probe = rag.embedder.embed(["차원확인"])
        dim = len(probe[0]) if probe and probe[0] else 0
        if not dim:
            return
        current = None
        if rag.client.collection_exists(rag.collection_name):
            vectors = rag.client.get_collection(rag.collection_name).config.params.vectors
            params = vectors.get("dense") if isinstance(vectors, dict) else vectors
            current = getattr(params, "size", None)
        sig_path = settings.qdrant_dir / ".knowledge_sig"
        old_sig = sig_path.read_text().strip() if sig_path.exists() else ""
        new_sig = _knowledge_sig()
        dim_changed = current != dim
        kb_changed = old_sig != new_sig
        if dim_changed or kb_changed:
            reason = "임베딩 차원 변경" if dim_changed else "지식 코퍼스 변경"
            log.warning("[startup] %s 감지 → 재인덱싱 (dim=%s)", reason, dim)
            n = rag.index()
            # 전역 재생성으로 지워진 사용자 개인 지식을 다시 인덱싱(증분)
            un = orchestrator.reindex_user_docs()
            sig_path.parent.mkdir(parents=True, exist_ok=True)
            sig_path.write_text(new_sig)
            log.warning("[startup] 재인덱싱 완료: 공용 %s + 사용자 %s chunks", n, un)
    except Exception as e:  # 점검 실패해도 서비스 기동은 막지 않는다
        log.error("[startup] 재인덱싱 점검 실패: %s", e)


def _migrate_owner_once() -> None:
    """1회성: 이전 잘못 지정된 owner(the@aeokorea.com·rhddyd@naver.com) 청크를
    test@naver.com 으로 재지정(재임베딩 없이). ID 배치로 처리해 안정적."""
    import logging

    log = logging.getLogger("uvicorn.error")
    marker = settings.qdrant_dir / ".owner_migrated_test"
    if marker.exists():
        return
    try:
        from qdrant_client import models

        from app.services.orchestrator import orchestrator
        rag = orchestrator.rag
        if not rag.client.collection_exists(rag.collection_name):
            return
        olds, new = ["the@aeokorea.com", "rhddyd@naver.com"], "test@naver.com"
        flt = models.Filter(must=[models.FieldCondition(
            key="owner", match=models.MatchAny(any=olds))])
        ids, offset = [], None
        while True:  # 매칭 ID 전부 수집(페이로드 X → 빠름)
            pts, offset = rag.client.scroll(
                rag.collection_name, scroll_filter=flt,
                with_payload=False, with_vectors=False, limit=2000, offset=offset)
            ids += [p.id for p in pts]
            if offset is None:
                break
        for i in range(0, len(ids), 1000):  # 1000개씩 owner 재지정
            rag.client.set_payload(
                rag.collection_name, payload={"owner": new}, points=ids[i:i + 1000])
        log.warning("[startup] owner 재지정 → %s: %s chunks", new, len(ids))
        marker.write_text("done")
    except Exception as e:
        log.error("[startup] owner 재지정 실패: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 데이터 디렉터리 보장
    for d in (settings.upload_dir, settings.output_dir,
              settings.forms_dir, settings.knowledge_dir, settings.knowledge_user_dir):
        d.mkdir(parents=True, exist_ok=True)
    _reindex_if_needed()
    _migrate_owner_once()
    yield


app = FastAPI(
    title="TookTak — PDF 양식 자동 작성",
    description="오픈소스 LLM·RAG 기반. 빈 양식 + 컨셉 입력 → 완성 문서.",
    version="0.1.0",
    lifespan=lifespan,
)

# React 개발 서버 연동 (Vite 5173 / CRA 3000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "llm": settings.llm_model, "external_calls": 0}


# --- 프론트엔드(SPA) 직접 서빙 ---
# nginx 가 '/' 를 이 백엔드로 프록시하면, tooktak 권한으로 빌드한 dist 를 그대로 서빙한다.
# (웹루트가 nabi 소유라 복사에 root 가 필요하던 문제를 제거 — 빌드 후 백엔드 재시작만으로 반영)
# 반드시 API(/api/*)·/health 라우트 등록 뒤(맨 마지막)에 마운트해야 그 경로들이 우선된다.
_FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"
if (_FRONTEND_DIST / "index.html").is_file():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="spa")
