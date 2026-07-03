"""PostgreSQL 영속화 (선택) — settings.db_url 설정 시 폼·문서 이력 저장.

[원칙] DB 미설정/원격 장애 시에도 앱은 메모리로 정상 동작해야 한다.
모든 작업을 try/except 로 감싸 DB 실패가 업로드·생성 흐름을 막지 않게 한다.
(스키마는 DBeaver 로 사전 생성된 9개 테이블을 사용 — 본 모듈은 INSERT/SELECT만)
"""
import logging
import re

from app.config import settings

_PREFIX = re.compile(r"^[0-9a-f]{8}_")  # 업로드 시 붙는 8hex 접두사 제거용


def _clean_name(fn: str) -> str:
    return _PREFIX.sub("", fn or "")

log = logging.getLogger("tooktak.db")
_engine = None
_user_cache: dict[str, int] = {}  # email → user_id (데모 로그인: 이메일별 사용자)


def enabled() -> bool:
    return bool(settings.db_url)


def _eng():
    global _engine
    if _engine is None:
        from sqlalchemy import create_engine

        _engine = create_engine(
            settings.db_url, pool_pre_ping=True, pool_recycle=300,
            connect_args={"connect_timeout": 8},
        )
    return _engine


def ping() -> bool:
    if not enabled():
        return False
    try:
        from sqlalchemy import text

        with _eng().connect() as c:
            c.execute(text("SELECT 1"))
        return True
    except Exception as e:
        log.warning("DB ping 실패: %s", e)
        return False


def ensure_user(email: str | None = None, name: str | None = None):
    """이메일로 사용자를 찾거나 만들어 user_id 반환. 데모 로그인용(비밀번호 없음).

    email 미지정 시 기본 사용자(settings)로 동작 — 로그인 안 한 옛 흐름과 호환.
    """
    if not enabled():
        return None
    email = (email or settings.default_user_email).strip().lower()
    name = (name or settings.default_user_name).strip()
    if email in _user_cache:
        return _user_cache[email]
    from sqlalchemy import text

    try:
        with _eng().begin() as c:
            row = c.execute(
                text("SELECT user_id FROM users WHERE email=:e"), {"e": email},
            ).first()
            uid = row[0] if row else c.execute(
                text("INSERT INTO users(email,name) VALUES(:e,:n) RETURNING user_id"),
                {"e": email, "n": name},
            ).scalar()
        _user_cache[email] = uid
        return uid
    except Exception as e:
        log.warning("ensure_user 실패: %s", e)
        return None


def save_form(schema, src_path: str = "", user_email: str | None = None) -> None:
    if not enabled():
        return
    from sqlalchemy import text

    try:
        uid = ensure_user(user_email)
        with _eng().begin() as c:
            c.execute(text(
                "INSERT INTO forms(form_id,user_id,filename,page_count,is_form,src_path) "
                "VALUES(:fid,:uid,:fn,:pc,:isf,:sp) ON CONFLICT(form_id) DO NOTHING"),
                {"fid": schema.form_id, "uid": uid, "fn": _clean_name(schema.filename),
                 "pc": schema.page_count,
                 "isf": 1 if schema.metadata.get("is_form") else 0, "sp": str(src_path)})
            c.execute(text("DELETE FROM form_fields WHERE form_id=:fid"),
                      {"fid": schema.form_id})
            for f in schema.fields:
                b = f.bbox
                ft = getattr(f.field_type, "value", str(f.field_type))
                c.execute(text(
                    "INSERT INTO form_fields(form_id,name,label,field_type,page,"
                    "bbox_x0,bbox_y0,bbox_x1,bbox_y1,required,max_length) VALUES "
                    "(:fid,:n,:l,:t,:p,:x0,:y0,:x1,:y1,:rq,:ml)"),
                    {"fid": schema.form_id, "n": f.name, "l": (f.label or "")[:255],
                     "t": str(ft)[:50], "p": f.page,
                     # bbox·max_length 는 NOT NULL → 없으면 0
                     "x0": round(b.x0, 2) if b else 0, "y0": round(b.y0, 2) if b else 0,
                     "x1": round(b.x1, 2) if b else 0, "y1": round(b.y1, 2) if b else 0,
                     "rq": 0, "ml": 0})
    except Exception as e:
        log.warning("save_form 실패: %s", e)


def save_document(form_id: str, concept: str, model: str, fields: list,
                  status: str = "완료", user_email: str | None = None) -> None:
    """생성 결과(필드)와 함께 documents + filled_fields 저장. fields: FilledField 목록."""
    if not enabled():
        return
    from sqlalchemy import text

    try:
        uid = ensure_user(user_email)
        gr = (sum(1 for f in fields if f.grounded) / len(fields)) if fields else 0.0
        with _eng().begin() as c:
            doc_id = c.execute(text(
                "INSERT INTO documents(form_id,user_id,concept,model,grounded_ratio,"
                "status,output_path) VALUES(:fid,:uid,:con,:mod,:gr,:st,:op) "
                "RETURNING document_id"),
                {"fid": form_id, "uid": uid, "con": concept, "mod": model[:50],
                 "gr": round(gr, 3), "st": status[:20],
                 "op": f"{form_id}_filled.pdf"}).scalar()
            for f in fields:
                c.execute(text(
                    "INSERT INTO filled_fields(document_id,field_name,value,grounded,"
                    "confidence) VALUES(:d,:n,:v,:g,:cf)"),
                    {"d": doc_id, "n": f.name[:100], "v": f.value or "",
                     "g": 1 if f.grounded else 0,
                     "cf": round(float(getattr(f, "confidence", 0) or 0), 3)})
    except Exception as e:
        log.warning("save_document 실패: %s", e)


def rename_form(form_id: str, new_name: str) -> None:
    """업로드 양식의 '표시 이름'만 변경. 물리 파일·src_path·form_id 는 그대로 둔다.

    documents 목록은 forms 를 JOIN 으로 읽으므로 이 한 줄로 모든 화면에 반영된다.
    """
    if not enabled():
        return
    from sqlalchemy import text

    try:
        with _eng().begin() as c:
            c.execute(text("UPDATE forms SET filename=:fn WHERE form_id=:fid"),
                      {"fn": _clean_name(new_name), "fid": form_id})
    except Exception as e:
        log.warning("rename_form 실패: %s", e)


def delete_form(form_id: str) -> bool:
    """양식과 그에 딸린 모든 이력을 삭제 — FK가 전부 RESTRICT 라 의존 순서대로 지운다.

    순서: document_evidence → filled_fields → documents → form_fields → forms.
    """
    if not enabled():
        return False
    from sqlalchemy import text

    try:
        with _eng().begin() as c:
            c.execute(text(
                "DELETE FROM document_evidence WHERE filled_id IN ("
                " SELECT ff.filled_id FROM filled_fields ff"
                " JOIN documents d ON d.document_id=ff.document_id"
                " WHERE d.form_id=:fid)"), {"fid": form_id})
            c.execute(text(
                "DELETE FROM filled_fields WHERE document_id IN ("
                " SELECT document_id FROM documents WHERE form_id=:fid)"), {"fid": form_id})
            c.execute(text("DELETE FROM documents WHERE form_id=:fid"), {"fid": form_id})
            c.execute(text("DELETE FROM form_fields WHERE form_id=:fid"), {"fid": form_id})
            c.execute(text("DELETE FROM forms WHERE form_id=:fid"), {"fid": form_id})
        return True
    except Exception as e:
        log.warning("delete_form 실패: %s", e)
        return False


def form_source(form_id: str) -> dict | None:
    """폼의 원본 파일 경로·표시 이름 조회 — 인메모리 store 미스 시 폴백용."""
    if not enabled():
        return None
    from sqlalchemy import text

    try:
        with _eng().connect() as c:
            row = c.execute(text(
                "SELECT src_path, filename FROM forms WHERE form_id=:fid"),
                {"fid": form_id}).first()
        if not row or not row[0]:
            return None
        return {"src_path": row[0], "filename": row[1]}
    except Exception as e:
        log.warning("form_source 실패: %s", e)
        return None


def recent_documents(limit: int = 8, user_email: str | None = None) -> list[dict]:
    if not enabled() or not user_email:  # 비회원(이메일 없음)은 이력 비공개
        return []
    from sqlalchemy import text

    params: dict = {"lim": limit, "em": user_email.strip().lower()}
    where = "WHERE d.user_id = (SELECT user_id FROM users WHERE email=:em) "
    try:
        with _eng().connect() as c:
            rows = c.execute(text(
                "SELECT f.filename, d.status, d.created_at, "
                "(SELECT count(*) FROM filled_fields ff WHERE ff.document_id=d.document_id) n, "
                "d.model, d.grounded_ratio, d.form_id "
                "FROM documents d JOIN forms f ON f.form_id=d.form_id "
                + where +
                "ORDER BY d.created_at DESC LIMIT :lim"), params).all()
        return [{"name": r[0], "status": r[1],
                 "created_at": r[2].isoformat() if r[2] else "", "fields": r[3],
                 "model": r[4] or "", "grounded": float(r[5]) if r[5] is not None else 0.0,
                 "form_id": r[6]}
                for r in rows]
    except Exception as e:
        log.warning("recent_documents 실패: %s", e)
        return []


def doc_count(user_email: str | None = None) -> int:
    if not enabled() or not user_email:  # 비회원은 0
        return 0
    from sqlalchemy import text

    try:
        with _eng().connect() as c:
            return c.execute(text(
                "SELECT count(*) FROM documents "
                "WHERE user_id=(SELECT user_id FROM users WHERE email=:em)"),
                {"em": user_email.strip().lower()}).scalar() or 0
    except Exception:
        return 0


def create_user(email, name, password_hash):
    """회원가입: 이메일 중복이면 "DUP", 성공 시 user_id 반환(DB 미설정/오류 시 None)."""
    if not enabled():
        return None
    email = (email or "").strip().lower()
    name = (name or email.split("@")[0]).strip()
    from sqlalchemy import text
    try:
        with _eng().begin() as c:
            if c.execute(text("SELECT 1 FROM users WHERE email=:e"), {"e": email}).first():
                return "DUP"
            uid = c.execute(
                text("INSERT INTO users(email,name,password_hash) VALUES(:e,:n,:p) RETURNING user_id"),
                {"e": email, "n": name, "p": password_hash},
            ).scalar()
        _user_cache[email] = uid
        return uid
    except Exception as e:
        log.warning("create_user 실패: %s", e)
        return None


def get_auth(email):
    """(user_id, name, password_hash) 또는 None."""
    if not enabled():
        return None
    email = (email or "").strip().lower()
    from sqlalchemy import text
    try:
        with _eng().connect() as c:
            r = c.execute(
                text("SELECT user_id, name, password_hash FROM users WHERE email=:e"),
                {"e": email},
            ).first()
        return tuple(r) if r else None
    except Exception as e:
        log.warning("get_auth 실패: %s", e)
        return None


def update_password(email, password_hash):
    """비밀번호 변경. 성공 True."""
    if not enabled():
        return False
    email = (email or "").strip().lower()
    from sqlalchemy import text
    try:
        with _eng().begin() as c:
            res = c.execute(
                text("UPDATE users SET password_hash=:p WHERE email=:e"),
                {"p": password_hash, "e": email},
            )
        return (res.rowcount or 0) > 0
    except Exception as e:
        log.warning("update_password 실패: %s", e)
        return False


def update_name(email, name):
    """표시 이름 변경. 성공 True. (_user_cache는 user_id만 저장 → 갱신 불필요)"""
    if not enabled():
        return False
    email = (email or "").strip().lower()
    name = (name or "").strip()
    from sqlalchemy import text
    try:
        with _eng().begin() as c:
            res = c.execute(
                text("UPDATE users SET name=:n WHERE email=:e"),
                {"n": name, "e": email},
            )
        return (res.rowcount or 0) > 0
    except Exception as e:
        log.warning("update_name 실패: %s", e)
        return False


def delete_account(email):
    """사용자와 종속 데이터(양식·문서·필드 등)를 FK 순서대로 영구 삭제. 성공 True."""
    if not enabled():
        return False
    email = (email or "").strip().lower()
    from sqlalchemy import text
    try:
        with _eng().begin() as c:
            row = c.execute(text("SELECT user_id FROM users WHERE email=:e"), {"e": email}).first()
            if not row:
                return False
            u = {"u": row[0]}
            c.execute(text("DELETE FROM document_evidence WHERE filled_id IN (SELECT filled_id FROM filled_fields WHERE document_id IN (SELECT document_id FROM documents WHERE user_id=:u))"), u)
            c.execute(text("DELETE FROM filled_fields WHERE document_id IN (SELECT document_id FROM documents WHERE user_id=:u)"), u)
            c.execute(text("DELETE FROM documents WHERE user_id=:u"), u)
            c.execute(text("DELETE FROM form_fields WHERE form_id IN (SELECT form_id FROM forms WHERE user_id=:u)"), u)
            c.execute(text("DELETE FROM forms WHERE user_id=:u"), u)
            c.execute(text("DELETE FROM users WHERE user_id=:u"), u)
        _user_cache.pop(email, None)
        return True
    except Exception as e:
        log.warning("delete_account 실패: %s", e)
        return False
