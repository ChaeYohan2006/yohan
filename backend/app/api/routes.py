"""REST 엔드포인트 — UI 흐름: 업로드 → 컨셉 입력 → 생성 → 미리보기 → 다운로드."""
import uuid
import os
import hmac
import hashlib
from pathlib import Path

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import db
from app.config import settings
from pydantic import BaseModel

from app.schemas.api import (DownloadResponse, FillRequest, GenerateRequest,
                             GenerateResponse, UploadResponse)
from app.services.store import store
from app.services.orchestrator import orchestrator

router = APIRouter(prefix="/api", tags=["tooktak"])

# --- 회원가입/로그인 (비밀번호 + 가입코드) ---
SIGNUP_CODE = os.environ.get("TOOKTAK_SIGNUP_CODE", "tooktak")

def _hash_pw(pw: str) -> str:
    salt = os.urandom(16); iters = 200000
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, iters)
    return f"pbkdf2${iters}${salt.hex()}${dk.hex()}"

def _verify_pw(pw: str, stored: str) -> bool:
    try:
        algo, iters, salt, dk = stored.split("$")
        if algo != "pbkdf2":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(calc.hex(), dk)
    except Exception:
        return False

# 발표 자료 다운로드 (화이트리스트만 — 외부에 노출되므로 지정 파일만 허용)
_DOCS_DIR = settings.knowledge_dir.parent.parent / "docs"  # www/docs
_DOWNLOADS = {
    "화면설계서.pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "발표_이해가이드.pdf": "application/pdf",
    "발표_이해가이드.md": "text/markdown; charset=utf-8",
    "개발내용_학습가이드.pdf": "application/pdf",
    "개발내용_학습가이드.md": "text/markdown; charset=utf-8",
    "최종기획서_뚝딱.pdf": "application/pdf",
    "선급유지증명서_발급신청서.pdf": "application/pdf",
    "프로젝트_최종기획서_뚝딱.pdf": "application/pdf",
    "프로젝트_최종기획서_뚝딱.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "개발과정_기술스택_뚝딱.pdf": "application/pdf",
    "요구사항정의서_추가항목_뚝딱.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "요구사항정의서_추가항목_뚝딱.pdf": "application/pdf",
    "견적서_데모.pdf": "application/pdf",
    "발표_완전정복_뚝딱.pdf": "application/pdf",
    "메뉴구조도_뚝딱.png": "image/png",
    "한국선급_검사신청서_데모.pdf": "application/pdf",
    "한국선급_기자재검사신청서_데모.pdf": "application/pdf",
    "한국선급_기술지침적용확인서_데모.pdf": "application/pdf",
    "견적서_RAG데모.pdf": "application/pdf",
    "공급자정보확인서_RAG데모.pdf": "application/pdf",
    "미래솔루션_회사정보.pdf": "application/pdf",
    "뚝딱컴퍼니_회사정보.pdf": "application/pdf",
    "거래명세서_RAG데모.pdf": "application/pdf",
    "개발과정_트러블슈팅_뚝딱.pdf": "application/pdf",
    "개발과정_트러블슈팅_뚝딱.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "트러블슈팅_쉬운설명_뚝딱.pdf": "application/pdf",
    "트러블슈팅_쉬운설명_뚝딱.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "뚝딱_인수인계_CLAUDE.md": "text/markdown; charset=utf-8",
    "뚝딱_소스코드.zip": "application/zip",
    "트러블슈팅_임베딩_beforeafter.png": "image/png",
    "트러블슈팅_검색품질_beforeafter.png": "image/png",
    "트러블슈팅_NaN_beforeafter.png": "image/png",
    "vscode_임베딩_diff.png": "image/png",
    "vscode_NaN_diff.png": "image/png",
    "vscode_검색품질_diff.png": "image/png",
    "vscode_글씨맞춤_diff.png": "image/png",
    "vscode_검색품질_원인.png": "image/png",
    "vscode_임베딩_원인.png": "image/png",
    "vscode_임베딩_원인_에러로그.png": "image/png",
    "발표대본_트러블슈팅_뚝딱.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "팀원별_역할기술_뚝딱.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "팀원별_코드딥다이브_뚝딱.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "팀원별_코드딥다이브_뚝딱.pdf": "application/pdf",
    "뚝딱_마스터_인수인계.md": "text/markdown; charset=utf-8",
    "뚝딱_마스터_인수인계.pdf": "application/pdf",
    "시연_거래명세서_빈양식.png": "image/png",
    "시연_거래명세서_완성본.png": "image/png",
    "시연_UI_1_업로드.png": "image/png",
    "시연_UI_2_컨셉.png": "image/png",
    "시연_UI_3_미리보기.png": "image/png",
}


@router.get("/files")
async def list_files() -> dict:
    """다운로드 가능한 발표 자료 목록."""
    return {"files": [n for n in _DOWNLOADS if (_DOCS_DIR / n).is_file()]}


@router.get("/files/{name}")
async def download_file(name: str):
    """화이트리스트된 발표 자료 다운로드."""
    mime = _DOWNLOADS.get(name)
    path = _DOCS_DIR / name
    if mime is None or not path.is_file():
        raise HTTPException(status_code=404, detail="파일 없음")
    return FileResponse(path, media_type=mime, filename=name)


def _email(x_user_email: str | None) -> str | None:
    """요청 헤더의 로그인 사용자 이메일(데모 로그인). 없으면 None(기본 사용자)."""
    return (x_user_email or "").strip().lower() or None


class LoginRequest(BaseModel):
    email: str
    password: str | None = None
    name: str | None = None


class SignupRequest(BaseModel):
    email: str
    password: str
    name: str | None = None
    code: str | None = None


@router.post("/auth/signup")
async def signup(req: SignupRequest) -> dict:
    """정식 회원가입 — 가입코드 + 이메일 + 비밀번호."""
    email = (req.email or "").strip().lower()
    if "@" not in email:
        raise HTTPException(400, "올바른 이메일을 입력하세요.")
    if not hmac.compare_digest(req.code or "", SIGNUP_CODE):
        raise HTTPException(403, "가입 코드가 올바르지 않습니다.")
    if len(req.password or "") < 8:
        raise HTTPException(400, "비밀번호는 8자 이상이어야 합니다.")
    name = (req.name or email.split("@")[0]).strip()
    uid = db.create_user(email, name, _hash_pw(req.password))
    if uid == "DUP":
        raise HTTPException(409, "이미 가입된 이메일입니다.")
    if not uid:
        raise HTTPException(500, "가입 처리에 실패했습니다(DB).")
    return {"user_id": uid, "email": email, "name": name, "db": db.enabled()}


@router.post("/auth/login")
async def login(req: LoginRequest) -> dict:
    """로그인 — 이메일 + 비밀번호 검증."""
    email = (req.email or "").strip().lower()
    if "@" not in email:
        raise HTTPException(400, "올바른 이메일을 입력하세요.")
    auth = db.get_auth(email)
    if not auth or not auth[2]:
        raise HTTPException(401, "등록되지 않은 계정입니다. 회원가입을 먼저 해주세요.")
    if not _verify_pw(req.password or "", auth[2]):
        raise HTTPException(401, "비밀번호가 올바르지 않습니다.")
    return {"user_id": auth[0], "email": email, "name": auth[1], "db": db.enabled()}


class ChangeNameRequest(BaseModel):
    name: str


@router.post("/auth/change-name")
async def change_name(req: ChangeNameRequest,
                      x_user_email: str | None = Header(default=None)) -> dict:
    """로그인 사용자의 표시 이름 변경."""
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    nm = (req.name or "").strip()
    if not nm:
        raise HTTPException(400, "이름을 입력하세요.")
    if len(nm) > 50:
        raise HTTPException(400, "이름은 50자 이하여야 합니다.")
    if not db.update_name(email, nm):
        raise HTTPException(500, "이름 변경에 실패했습니다.")
    return {"ok": True, "name": nm}


class ChangePwRequest(BaseModel):
    current_password: str
    new_password: str


@router.post("/auth/change-password")
async def change_password(req: ChangePwRequest,
                          x_user_email: str | None = Header(default=None)) -> dict:
    """로그인 사용자의 비밀번호 변경 — 현재 비밀번호 확인 후 교체."""
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    auth = db.get_auth(email)
    if not auth or not auth[2]:
        raise HTTPException(401, "계정 정보를 찾을 수 없습니다.")
    if not _verify_pw(req.current_password or "", auth[2]):
        raise HTTPException(403, "현재 비밀번호가 올바르지 않습니다.")
    if len(req.new_password or "") < 8:
        raise HTTPException(400, "새 비밀번호는 8자 이상이어야 합니다.")
    if not db.update_password(email, _hash_pw(req.new_password)):
        raise HTTPException(500, "비밀번호 변경에 실패했습니다.")
    return {"ok": True}


class DeleteAccountRequest(BaseModel):
    password: str | None = None


@router.post("/auth/delete-account")
async def delete_account(req: DeleteAccountRequest,
                         x_user_email: str | None = Header(default=None)) -> dict:
    """계정 영구 삭제 — 비밀번호 확인 후 사용자/종속 데이터 삭제."""
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    auth = db.get_auth(email)
    if not auth or not auth[2]:
        raise HTTPException(401, "계정 정보를 찾을 수 없습니다.")
    if not _verify_pw(req.password or "", auth[2]):
        raise HTTPException(403, "비밀번호가 올바르지 않습니다.")
    if not db.delete_account(email):
        raise HTTPException(500, "계정 삭제에 실패했습니다.")
    return {"ok": True}


@router.get("/documents/recent")
async def recent_documents(limit: int = 8,
                           x_user_email: str | None = Header(default=None)) -> dict:
    """대시보드 최근 작업 / 문서 관리 목록 — DB 영속화 시 실데이터(로그인 사용자 기준)."""
    email = _email(x_user_email)
    return {
        "items": db.recent_documents(limit, email),
        "count": db.doc_count(email),
        "db": db.enabled(),
    }


@router.get("/settings")
async def get_settings() -> dict:
    """설정 페이지 — 시스템 구성·연결 상태(읽기 전용, 온프레미스)."""
    from app.services.orchestrator import orchestrator

    chunks = 0
    try:
        rag = orchestrator.rag
        if rag.client.collection_exists(rag.collection_name):
            chunks = rag.client.count(rag.collection_name).count
    except Exception:
        pass
    ollama_ok = False
    try:
        import urllib.request

        with urllib.request.urlopen(settings.ollama_base_url + "/api/tags", timeout=3) as r:
            ollama_ok = r.status == 200
    except Exception:
        pass
    return {
        "llm_model": settings.llm_model,
        "embed_model": settings.embed_model,
        "vector_db": "Qdrant (임베디드 로컬)",
        "retrieval": "BM25 + dense 임베딩 하이브리드(RRF) → cross-encoder 리랭킹",
        "top_k": settings.top_k,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "ollama_url": settings.ollama_base_url,
        "user": settings.default_user_name,
        "chunks": chunks,
        "external_calls": 0,  # 완전 로컬 — 외부 AI API 호출 0건
        "connections": {
            "Ollama (LLM·임베딩)": ollama_ok,
            "Qdrant (벡터DB)": chunks > 0,
            "PostgreSQL (이력)": db.ping(),
        },
    }


@router.get("/index/stats")
async def index_stats() -> dict:
    """RAG 인덱스 현황 — 청크 수·지식 문서 수·임베딩/벡터DB."""
    from app.services.orchestrator import orchestrator

    chunks = 0
    try:
        rag = orchestrator.rag
        if rag.client.collection_exists(rag.collection_name):
            chunks = rag.client.count(rag.collection_name).count
    except Exception:
        pass
    kdir = settings.knowledge_dir
    kfiles = (len(list(kdir.rglob("*.md"))) + len(list(kdir.rglob("*.txt")))
              if kdir.exists() else 0)
    return {
        "chunks": chunks,
        "knowledge_files": kfiles,
        "embed_model": settings.embed_model,
        "vector_db": "Qdrant",
        "retrieval": "하이브리드(BM25+dense) → cross-encoder 리랭킹",
    }


@router.get("/knowledge")
async def list_knowledge(x_user_email: str | None = Header(default=None)) -> dict:
    """내 지식 베이스 문서 목록 + 통계 (로그인 사용자 본인 것만)."""
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    data = orchestrator.list_knowledge(email)
    return {**data, "embed_model": settings.embed_model,
            "vector_db": "Qdrant (임베디드 로컬)",
            "retrieval": "하이브리드(BM25+dense) → cross-encoder 리랭킹",
            "categories": list(settings.rag_categories.keys())}


@router.post("/knowledge/upload")
async def upload_knowledge(file: UploadFile = File(...),
                           category: str | None = Form(default=None),
                           x_user_email: str | None = Header(default=None)) -> dict:
    """지식 문서 업로드(md·txt·PDF) → 내 RAG에 인덱싱(owner=이메일).

    category 지정 시 해당 카테고리로 분리(라우팅 격리). 미지정 시 기본 카테고리.
    """
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    if not file.filename:
        raise HTTPException(400, "파일이 없습니다.")
    data = await file.read()
    if len(data) > 500 * 1024 * 1024:
        raise HTTPException(413, "파일은 500MB 이하만 가능합니다.")
    cat = (category or "").strip() or None
    if cat:  # 커스텀 카테고리 허용 — 하위폴더로 쓰이므로 안전 문자만
        import re as _re
        cat = _re.sub(r"[/\\]", "_", cat)[:40]
    try:
        return orchestrator.add_knowledge(email, file.filename, data, cat)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/knowledge/file/{name}")
async def knowledge_file(name: str, u: str | None = None,
                         x_user_email: str | None = Header(default=None)):
    """내 지식 문서 미리보기 — 파일 inline 서빙(이메일은 헤더 또는 ?u= 쿼리)."""
    email = _email(x_user_email) or _email(u)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    target = orchestrator.find_knowledge_file(email, name)
    if target is None:
        raise HTTPException(404, "파일 없음")
    mime = ("application/pdf" if name.lower().endswith(".pdf")
            else "text/plain; charset=utf-8")
    return FileResponse(target, media_type=mime)


class RenameKnowledgeRequest(BaseModel):
    new_name: str


@router.patch("/knowledge/{name}")
async def rename_knowledge(name: str, req: RenameKnowledgeRequest,
                           x_user_email: str | None = Header(default=None)) -> dict:
    """내 지식 문서 이름 변경."""
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    try:
        return orchestrator.rename_knowledge(email, name, req.new_name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/knowledge/extract")
async def extract_knowledge(file: UploadFile = File(...),
                            x_user_email: str | None = Header(default=None)) -> dict:
    """첨부 자료 텍스트 추출(저장 안 함) — '이번 문서에만 참고'용."""
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    if not file.filename:
        raise HTTPException(400, "파일이 없습니다.")
    data = await file.read()
    if len(data) > 500 * 1024 * 1024:
        raise HTTPException(413, "파일은 500MB 이하만 가능합니다.")
    try:
        text = orchestrator.extract_text(file.filename, data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"name": Path(file.filename).name, "text": text, "chars": len(text)}


@router.delete("/knowledge/{name}")
async def delete_knowledge(name: str,
                           x_user_email: str | None = Header(default=None)) -> dict:
    """내 지식 문서 삭제 — 청크 + 파일 제거."""
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    orchestrator.delete_knowledge(email, name)
    return {"ok": True}


class BulkDeleteRequest(BaseModel):
    names: list[str] = []
    all: bool = False


@router.post("/knowledge/delete")
async def bulk_delete_knowledge(req: BulkDeleteRequest,
                                x_user_email: str | None = Header(default=None)) -> dict:
    """지식 문서 일괄 삭제 — 선택 목록(names) 또는 전체(all)."""
    email = _email(x_user_email)
    if not email:
        raise HTTPException(401, "로그인이 필요합니다.")
    if req.all:
        orchestrator.clear_knowledge(email)
    elif req.names:
        orchestrator.delete_knowledge_bulk(email, req.names)
    return {"ok": True}


@router.post("/forms/upload", response_model=UploadResponse)
async def upload_form(file: UploadFile = File(...),
                      x_user_email: str | None = Header(default=None)) -> UploadResponse:
    """① 빈 양식 PDF 업로드 → 필드 스키마 추출."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "PDF 파일만 업로드할 수 있습니다.")
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    dest = settings.upload_dir / f"{uuid.uuid4().hex[:8]}_{file.filename}"
    dest.write_bytes(await file.read())
    schema = orchestrator.upload(dest, _email(x_user_email))
    return UploadResponse(form=schema)


@router.post("/forms/{form_id}/generate", response_model=GenerateResponse)
async def generate(form_id: str, req: GenerateRequest,
                   x_user_email: str | None = Header(default=None)) -> GenerateResponse:
    """② 컨셉 입력 → 필드별 값 생성 (미리보기용)."""
    try:
        result = orchestrator.generate(form_id, req.concept, req.overrides,
                                       _email(x_user_email), req.attachment_text)
    except KeyError:
        raise HTTPException(404, f"form_id 없음: {form_id}")
    return GenerateResponse(result=result)


@router.post("/forms/{form_id}/download", response_model=DownloadResponse)
async def download(form_id: str, req: FillRequest) -> DownloadResponse:
    """③ 확정값으로 PDF 주입 후 경로 반환."""
    try:
        out = orchestrator.fill(form_id, req.fields)
    except KeyError:
        raise HTTPException(404, f"form_id 없음: {form_id}")
    return DownloadResponse(form_id=form_id, download_path=str(out))


def _source_response(form_id: str) -> FileResponse | None:
    """업로드 원본 PDF 응답 — 인메모리 store 우선, 미스 시 DB src_path 폴백."""
    record = store.get(form_id)
    if record is not None and record.src_path and record.src_path.exists():
        return FileResponse(record.src_path, media_type="application/pdf",
                            filename=record.schema.filename,
                            content_disposition_type="inline")
    src = db.form_source(form_id)
    if src:
        path = Path(src["src_path"])
        if path.exists():
            return FileResponse(path, media_type="application/pdf",
                                filename=src["filename"] or path.name,
                                content_disposition_type="inline")
    return None


def _display_name(form_id: str) -> str:
    """문서의 표시 이름(.pdf 보장) — 다운로드 파일명용. store 우선, DB 폴백."""
    record = store.get(form_id)
    name = None
    if record is not None and record.schema and record.schema.filename:
        name = record.schema.filename
    else:
        src = db.form_source(form_id)
        if src:
            name = src.get("filename")
    name = (name or form_id).strip()
    return name if name.lower().endswith(".pdf") else f"{name}.pdf"


@router.get("/forms/{form_id}/file")
async def get_file(form_id: str, dl: bool = False) -> FileResponse:
    """문서 미리보기/내려받기 — 완성(주입) PDF 우선, 없으면 원본 양식으로 폴백.

    목록의 문서는 생성만 하고 다운로드(주입)는 안 했을 수 있어, 그땐 원본을 보여준다.
    dl=1 이면 표시 이름으로 첨부 다운로드(미리보기 기본은 inline).
    """
    disp = "attachment" if dl else "inline"
    out = settings.output_dir / f"{form_id}_filled.pdf"
    path = out if out.exists() else None
    if path is None:  # 폴백: 업로드 원본 양식
        record = store.get(form_id)
        if record is not None and record.src_path and record.src_path.exists():
            path = record.src_path
        else:
            src = db.form_source(form_id)
            if src and Path(src["src_path"]).exists():
                path = Path(src["src_path"])
    if path is None:
        raise HTTPException(404, "표시할 파일이 없습니다.")
    # 미리보기(inline)·받기(attachment) 모두 표시 이름 사용 → 새 탭에서도 이름이 맞음
    name = _display_name(form_id)
    return FileResponse(path, media_type="application/pdf", filename=name,
                        content_disposition_type=disp)


@router.get("/forms/{form_id}/source")
async def get_source(form_id: str) -> FileResponse:
    """업로드한 원본 양식 PDF — 컨셉 입력 단계 미리보기용.

    인메모리 store 우선, 미스(서버 재시작 등) 시 DB 의 src_path 로 폴백한다.
    """
    resp = _source_response(form_id)
    if resp is not None:
        return resp
    raise HTTPException(404, "원본 파일을 찾을 수 없습니다.")


@router.delete("/forms/{form_id}")
async def delete_form(form_id: str) -> dict:
    """양식·생성 이력 삭제 (DB 행 + 디스크 파일). 인메모리 store 에서도 제거."""
    ok = db.delete_form(form_id)
    # 디스크 파일 정리 (완성본 + 원본). 없으면 무시.
    out = settings.output_dir / f"{form_id}_filled.pdf"
    try:
        out.unlink(missing_ok=True)
    except OSError:
        pass
    record = store.get(form_id)
    if record is not None and record.src_path:
        try:
            Path(record.src_path).unlink(missing_ok=True)
        except OSError:
            pass
    store.delete(form_id)
    return {"form_id": form_id, "deleted": ok}


class RenameRequest(BaseModel):
    name: str


@router.patch("/forms/{form_id}/name")
async def rename_form(form_id: str, req: RenameRequest) -> dict:
    """양식 표시 이름 변경 — 물리 파일은 그대로, 이름만 갱신."""
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(400, "이름이 비어 있습니다.")
    try:
        new_name = orchestrator.rename(form_id, name)
    except KeyError:
        raise HTTPException(404, f"form_id 없음: {form_id}")
    return {"form_id": form_id, "filename": new_name}
