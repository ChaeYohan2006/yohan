"""전역 설정. 모든 경로·모델명을 한곳에서 관리한다.

기획서 원칙: 외부 API 호출 0건 — LLM·임베딩 모두 로컬 Ollama 사용.
환경변수 TOOKTAK_* 또는 backend/.env 로 덮어쓸 수 있다.
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_prefix="TOOKTAK_", extra="ignore"
    )

    # --- Ollama (완전 로컬) ---
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:8b"
    embed_model: str = "bge-m3"  # 다국어 임베딩(1024d) — 한국어 강함

    # --- RAG ---
    top_k: int = 4
    chunk_size: int = 800
    chunk_overlap: int = 120
    # 2단계 리랭킹: 하이브리드로 rerank_fetch개 후보 → cross-encoder로 top_k 선별
    rerank_model: str = "jinaai/jina-reranker-v2-base-multilingual"  # onnx, 다국어
    rerank_fetch: int = 20
    # 관련도 임계값(0~1, 리랭킹 점수 기준): 미만 근거는 '무관'으로 보고 제외.
    # 도메인 밖 양식(예: 선박규칙 코퍼스 + 견적서)에서 헛근거 주입을 막아 정확도를 보호.
    # 0 이면 비활성. 리랭킹이 실제 동작할 때만 적용(점수가 정규화되므로).
    # 보수적 0.1: 약하게라도 관련된 근거(0.14~0.27)는 살리고, 진짜 무관(≈0.03~0.05)만 제외.
    rerank_min_score: float = 0.1
    # --- 멀티 코퍼스 라우팅 ---
    # 단일 컬렉션을 category로 논리 분할 + 임베딩 라우터가 질의를 카테고리로 보냄.
    # 폴더→카테고리: 지정 폴더는 해당 카테고리, 그 외(루트 파일)는 기본 카테고리.
    rag_categories: dict[str, str] = {
        "회사정보": "회사 발행정보, 공급자 상호·사업자등록번호·대표자·주소·연락처, 견적 단가, 거래조건, 부가세·결제·유효기간",
        "교육과정": "AI 개발자 교육 커리큘럼, 실습 가이드, 바이브코딩, n8n 자동화, RAG 구축, 데이터분석·머신러닝 강의자료",
        "한국선급": "한국선급(KR) 선급기술규칙·강선규칙, 선급부호, 선박·해양구조물 검사·승인 기준, 자율운항·연료전지·배터리·빙해운항 등 기술지침, 선급 검사신청·증명서 발급 양식",
    }
    rag_category_dirs: dict[str, str] = {"대한조선강의자료": "교육과정"}
    rag_default_category: str = "회사정보"
    rag_route_min: float = 0.45     # 라우팅 최저 코사인 — 미만이면 전체 검색(폴백)
    rag_route_margin: float = 0.03  # 1위-2위 차 미만이면 모호 → 전체 검색

    # --- DB (선택) — 설정 시 폼·문서 이력 영속화. 없으면 메모리 동작 ---
    db_url: str = ""  # 예: postgresql+psycopg2://user:pw@host:port/db
    default_user_email: str = "the@aeokorea.com"
    default_user_name: str = "김세경"

    # --- 데이터 경로 ---
    qdrant_dir: Path = PROJECT_ROOT / "data" / "qdrant"  # Qdrant 임베디드 로컬
    fastembed_dir: Path = PROJECT_ROOT / "data" / "fastembed"  # BM25 sparse 모델 캐시
    forms_dir: Path = PROJECT_ROOT / "data" / "forms"
    knowledge_dir: Path = PROJECT_ROOT / "data" / "knowledge"  # 사내 공용 지식(_global)
    knowledge_user_dir: Path = PROJECT_ROOT / "data" / "knowledge_user"  # 사용자별 개인 지식
    upload_dir: Path = PROJECT_ROOT / "data" / "uploads"
    output_dir: Path = PROJECT_ROOT / "data" / "outputs"


settings = Settings()
