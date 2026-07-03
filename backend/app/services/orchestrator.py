"""End-to-End 오케스트레이션: 파싱 → RAG → 생성 → 주입.

기획서 6장 처리 흐름을 모듈 의존성 단방향(DAG)으로 연결한다.
각 모듈이 스텁이어도 이 경로는 처음부터 끝까지 동작한다 (최소 동작 산출물).
실제 구현이 들어오면 각 모듈만 교체하면 되고, 이 오케스트레이터는 그대로다.
"""
import uuid
from pathlib import Path

from app import db
from app.config import settings

_KN_EXTS = {".md", ".txt", ".pdf"}


def _extract_pdf_fitz(path: Path) -> str:
    """1차 추출기 — PyMuPDF(fitz). 대부분의 텍스트 PDF를 정상 처리."""
    try:
        import fitz

        doc = fitz.open(path)
        try:
            return "\n".join(page.get_text() for page in doc)
        finally:
            doc.close()
    except Exception:
        return ""


def _extract_pdf_pdfplumber(path: Path) -> str:
    """폴백 추출기 — pdfplumber. fitz가 텍스트를 못 뽑는 일부 PDF에 대비."""
    try:
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            return "\n".join((page.extract_text() or "") for page in pdf.pages)
    except Exception:
        return ""


def _extract_text(path: Path) -> str:
    """지식 파일 → 텍스트.

    md/txt는 그대로, PDF는 **PyMuPDF(fitz) 1차 → 비면 pdfplumber 폴백**.
    실제 KR 규정 PDF 등은 fitz만으로 정상 추출되지만, fitz가 텍스트를 못 뽑는
    PDF가 들어와도 폴백으로 안정적으로 처리한다(둘 다 실패 시 빈 문자열).
    """
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8", errors="ignore")
    text = _extract_pdf_fitz(path)
    if text.strip():
        return text
    text = _extract_pdf_pdfplumber(path)
    if text.strip():
        import logging

        logging.getLogger("uvicorn.error").info(
            "[extract] fitz 빈 결과 → pdfplumber 폴백 성공: %s", path.name)
    return text
from app.generation.generator import FieldGenerator
from app.injection.injector import PDFInjector
from app.parsing.parser import PDFParser
from app.rag.pipeline import RAGPipeline
from app.schemas.form import FormSchema
from app.schemas.generation import FilledField, GenerationResult
from app.services.store import FormRecord, store


class Orchestrator:
    def __init__(self) -> None:
        self.parser = PDFParser()
        self.rag = RAGPipeline()
        self.generator = FieldGenerator(self.rag)
        self.injector = PDFInjector()

    def upload(self, pdf_path: Path, user_email: str | None = None) -> FormSchema:
        """① 양식 업로드 → 파싱 → 저장."""
        form_id = uuid.uuid4().hex[:12]
        schema = self.parser.parse(pdf_path, form_id)
        store.put(FormRecord(form_id=form_id, src_path=pdf_path, schema=schema))
        db.save_form(schema, str(pdf_path), user_email)  # DB 영속화 (실패해도 무시)
        return schema

    def rename(self, form_id: str, new_name: str) -> str:
        """양식의 표시 이름 변경 — 인메모리 스키마 + DB(forms.filename) 동기화.

        물리 파일·src_path 는 건드리지 않는다(주입·다운로드 경로 보존).
        """
        record = store.get(form_id)
        if record is None:
            raise KeyError(form_id)
        record.schema.filename = new_name
        db.rename_form(form_id, new_name)
        return new_name

    def generate(
        self, form_id: str, concept: str, overrides: dict[str, str] | None = None,
        user_email: str | None = None, attachment_text: str | None = None,
    ) -> GenerationResult:
        """② 컨셉 → RAG 근거 → LLM 생성."""
        record = store.get(form_id)
        if record is None:
            raise KeyError(form_id)
        # owner 격리: 사내 공용(_global) + 로그인 사용자 본인의 개인 지식만 근거로 사용
        owner_ids = ["_global", user_email] if user_email else ["_global"]
        result = self.generator.generate(record.schema, concept, overrides, owner_ids,
                                         extra_evidence=attachment_text)
        db.save_document(form_id, concept, result.model, result.fields,
                         user_email=user_email)  # 이력 저장
        return result

    # --- 사용자 개인 지식 베이스 (RAG) ---
    def user_knowledge_dir(self, email: str) -> Path:
        """사용자별 지식 폴더 (폴더명 = 이메일, owner 키와 동일)."""
        d = settings.knowledge_user_dir / email
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _counts_path(self, email: str) -> Path:
        return settings.knowledge_user_dir / email / ".counts.json"

    def _load_counts(self, email: str) -> dict:
        import json

        p = self._counts_path(email)
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_counts(self, email: str, counts: dict) -> None:
        import json

        try:
            self._counts_path(email).write_text(
                json.dumps(counts, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def add_knowledge(self, email: str, filename: str, data: bytes,
                      category: str | None = None) -> dict:
        """지식 문서 업로드 → 저장 → 텍스트 추출 → 증분 인덱싱(owner=이메일).

        category 지정 시 하위폴더에 저장(재인덱싱에도 카테고리 보존) + 라우팅 분리.
        """
        safe = Path(filename).name.replace("/", "_").replace("\\", "_").strip() or "문서"
        if Path(safe).suffix.lower() not in _KN_EXTS:
            raise ValueError("md·txt·PDF 파일만 올릴 수 있어요.")
        root = self.user_knowledge_dir(email)
        sub = (root / category) if category else root
        sub.mkdir(parents=True, exist_ok=True)
        path = sub / safe
        path.write_bytes(data)
        text = _extract_text(path)
        if not text.strip():
            path.unlink(missing_ok=True)
            raise ValueError("문서에서 텍스트를 추출하지 못했습니다(스캔 PDF일 수 있어요).")
        cat = category or settings.rag_default_category
        self.rag.delete_source(email, safe)  # 같은 이름 재업로드 시 옛 청크 제거
        chunks = self.rag.add_documents([(text, safe, cat)], owner=email)
        counts = self._load_counts(email); counts[safe] = chunks; self._save_counts(email, counts)
        return {"name": safe, "chunks": chunks, "category": category or ""}

    def extract_text(self, filename: str, data: bytes) -> str:
        """첨부 자료 텍스트만 추출(저장 안 함). 임시 참고용이라 앞부분만 반환."""
        import tempfile

        safe = Path(filename).name
        if Path(safe).suffix.lower() not in _KN_EXTS:
            raise ValueError("md·txt·PDF 파일만 첨부할 수 있어요.")
        with tempfile.NamedTemporaryFile(suffix=Path(safe).suffix, delete=False) as tf:
            tf.write(data)
            tmp = Path(tf.name)
        try:
            text = _extract_text(tmp)
        finally:
            tmp.unlink(missing_ok=True)
        if not text.strip():
            raise ValueError("문서에서 텍스트를 추출하지 못했습니다(스캔 PDF일 수 있어요).")
        return text[:6000]

    def list_knowledge(self, email: str) -> dict:
        """사용자 지식 문서 목록 + 청크 수 (디스크 파일 + 청크 수 캐시 — 즉시).

        캐시(.counts.json)에 없는 파일이 있으면 1회만 스캔해 채운다(이후 즉시).
        """
        root = settings.knowledge_user_dir / email
        files = []
        if root.exists():
            files = [f for f in sorted(root.rglob("*"))
                     if f.is_file() and f.suffix.lower() in _KN_EXTS]
        counts = self._load_counts(email)
        if any(f.name not in counts for f in files):  # 캐시 미스 → 1회 백필
            src = self.rag.owner_sources(email)
            for f in files:
                counts[f.name] = src.get(f.name, counts.get(f.name, 0))
            self._save_counts(email, counts)
        items, total = [], 0
        for f in files:
            c = counts.get(f.name, 0); total += c
            cat = f.parent.name if f.parent != root else ""
            items.append({"name": f.name, "size": f.stat().st_size,
                          "chunks": c, "category": cat})
        return {"items": items, "total_chunks": total}

    def find_knowledge_file(self, email: str, name: str):
        """사용자 지식 폴더에서 파일명으로 실제 경로 찾기(미리보기·이름변경용)."""
        root = settings.knowledge_user_dir / email
        if root.exists():
            for f in root.rglob("*"):
                if f.is_file() and f.name == name:
                    return f
        return None

    def rename_knowledge(self, email: str, old: str, new: str) -> dict:
        """지식 문서 이름 변경 — 파일 + 청크 source + 캐시 갱신(확장자 유지)."""
        src = self.find_knowledge_file(email, old)
        if src is None:
            raise ValueError("문서를 찾을 수 없습니다.")
        new = Path(new).name.replace("/", "_").replace("\\", "_").strip()
        if not new:
            raise ValueError("이름을 입력하세요.")
        if Path(new).suffix.lower() != src.suffix.lower():
            new = new + src.suffix  # 확장자 자동 유지
        if new == old:
            return {"name": old}
        dst = src.with_name(new)
        if dst.exists():
            raise ValueError("같은 이름의 문서가 이미 있습니다.")
        src.rename(dst)
        self.rag.rename_source(email, old, new)
        counts = self._load_counts(email)
        if old in counts:
            counts[new] = counts.pop(old)
            self._save_counts(email, counts)
        return {"name": new}

    def delete_knowledge(self, email: str, name: str) -> None:
        """지식 문서 삭제 — 청크 제거 + 파일 삭제(어느 카테고리 폴더든)."""
        self.rag.delete_source(email, name)
        root = settings.knowledge_user_dir / email
        if root.exists():
            for f in root.rglob("*"):
                if f.is_file() and f.name == name:
                    f.unlink()
        counts = self._load_counts(email); counts.pop(name, None); self._save_counts(email, counts)

    def delete_knowledge_bulk(self, email: str, names: list) -> None:
        """여러 지식 문서 일괄 삭제 — 청크 + 파일 + 캐시."""
        names = list(names or [])
        if not names:
            return
        self.rag.delete_sources(email, names)
        nset = set(names)
        root = settings.knowledge_user_dir / email
        if root.exists():
            for f in root.rglob("*"):
                if f.is_file() and f.name in nset:
                    try:
                        f.unlink()
                    except Exception:
                        pass
        counts = self._load_counts(email)
        for n in names:
            counts.pop(n, None)
        self._save_counts(email, counts)

    def clear_knowledge(self, email: str) -> None:
        """사용자의 모든 개인 지식 삭제 — 청크 + 파일 + 캐시."""
        import shutil

        self.rag.delete_owner(email)
        root = settings.knowledge_user_dir / email
        if root.exists():
            for child in root.iterdir():
                if child.name == ".counts.json":
                    continue
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                elif child.is_file():
                    try:
                        child.unlink()
                    except Exception:
                        pass
        self._save_counts(email, {})

    def reindex_user_docs(self) -> int:
        """모든 사용자 폴더의 문서를 증분 재인덱싱(전역 재인덱싱 직후 호출).

        하위폴더명을 카테고리로 사용(루트 직속은 기본 카테고리).
        """
        root = settings.knowledge_user_dir
        if not root.exists():
            return 0
        total = 0
        for udir in sorted(root.iterdir()):
            if not udir.is_dir():
                continue
            owner = udir.name  # = 이메일
            docs = []
            for f in sorted(udir.rglob("*")):
                if f.is_file() and f.suffix.lower() in _KN_EXTS:
                    cat = f.parent.name if f.parent != udir else settings.rag_default_category
                    try:
                        t = _extract_text(f)
                        if t.strip():
                            docs.append((t, f.name, cat))
                    except Exception:
                        pass
            if docs:
                total += self.rag.add_documents(docs, owner=owner)
                # 청크 수 캐시 무효화(다음 목록 조회 시 1회 백필)
                cp = self._counts_path(owner)
                if cp.exists():
                    cp.unlink()
        return total

    def fill(self, form_id: str, fields: list[FilledField]) -> Path:
        """③ 확정값 → PDF 주입."""
        record = store.get(form_id)
        if record is None:
            raise KeyError(form_id)
        out = settings.output_dir / f"{form_id}_filled.pdf"
        return self.injector.fill(record.src_path, fields, out, schema=record.schema)


orchestrator = Orchestrator()
