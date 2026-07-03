<p align="center">
  <img src="frontend/public/logo.png" alt="TookTak 로고" width="320" />
</p>

<h1 align="center">뚝딱 (TookTak)</h1>

[![GitHub](https://img.shields.io/badge/GitHub-PDF__auto__maker-181717?logo=github&logoColor=white)](https://github.com/car216999/PDF_auto_maker)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.137-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Ollama](https://img.shields.io/badge/Ollama-Qwen3_8B-000000?logo=ollama&logoColor=white)](https://ollama.com/)
[![Qdrant](https://img.shields.io/badge/Vector_DB-Qdrant-FF6F61)](https://qdrant.tech/)
[![Tests](https://img.shields.io/badge/tests-43_passing-success)](backend/tests)
[![External calls](https://img.shields.io/badge/외부_호출-0건-brightgreen)](#)

> 저장소: **https://github.com/car216999/PDF_auto_maker**

LLM·RAG 기반 **지능형 문서처리(IDP) 에이전트**. 빈 양식 + 컨셉 입력만으로 완성 문서를 생성한다.
**외부 API 호출 0건 — 완전 로컬.** (Qwen3 8B · BGE-M3 · PyMuPDF · Qdrant)

## 처리 흐름

```
빈 양식 업로드 → PDF 파싱 → RAG 검색 → LLM 생성 → 좌표 주입 → 미리보기/다운로드
              (parsing)   (rag)    (generation)  (injection)
```

## 시연

빈 거래명세서 양식에 **컨셉 한 줄**과 거래처 자료만 넣으면, 사내 문서를 근거로 두 회사 정보와 거래 내역을 채워 완성 PDF를 만든다.

| 입력 — 빈 거래명세서 양식 | 출력 — 시스템이 채운 완성 문서 |
|:---:|:---:|
| ![빈 양식](docs/screenshots/01_blank_form.png) | ![완성 문서](docs/screenshots/02_filled_result.png) |

> 입력 컨셉: *"뚝딱컴퍼니가 미래솔루션에 LLM·RAG 문서자동화 솔루션 구축을 공급하는 거래명세서. 수량 1식."*
>
> **공급자(당사)** 정보는 사내 지식(RAG)에서, **공급받는자(거래처)** 정보는 첨부한 상대 업체 자료에서 조회하고, 공급가액·부가세·합계금액은 **자동 계산** — 모두 한글 폰트로 좌표에 정밀 주입.

### 웹 UI — 업로드 → 컨셉 입력 → 미리보기

| 1. 양식 업로드 | 2. 컨셉 입력 | 3. 미리보기·다운로드 |
|:---:|:---:|:---:|
| ![업로드](docs/screenshots/ui_1_upload.png) | ![컨셉 입력](docs/screenshots/ui_2_concept.png) | ![미리보기](docs/screenshots/ui_3_preview.png) |

> 미리보기에서 각 값은 **`근거`**(사내 문서에서 찾음) / **`추론`**(모델이 계산·추정)으로 구분 표시되어, 사용자가 신뢰도를 한눈에 보고 수정할 수 있다 — 환각 검수가 UI에 녹아든 부분.

## 빠른 시작 — Docker (권장)

```bash
docker compose up --build
# 프론트엔드: http://localhost:5173
# 백엔드 API 문서: http://localhost:8000/docs
```

`ollama → 모델 다운로드 → 백엔드 → 프론트엔드` 순으로 자동 기동한다.
최초 1회 모델 다운로드(~5GB)가 있고, 이후에는 외부 통신이 없다.
GPU 사용 시 `docker-compose.yml` 의 `deploy.resources` 주석을 해제한다.

## 빠른 시작 — 로컬 개발

```bash
# 0) Ollama + 모델 (최초 1회)
ollama pull qwen3:8b
ollama pull bge-m3

# 1) 백엔드
cd backend
uv sync
uv run python -m scripts.index_knowledge        # 사내 문서 인덱싱
uv run uvicorn app.main:app --port 8000

# 2) 프론트엔드 (다른 터미널)
cd frontend
npm install
npm run dev                                       # http://localhost:5173
```

## 구조

```
tooktak/
├─ backend/          FastAPI — 파싱·RAG·생성·주입·평가
│  ├─ app/
│  │  ├─ schemas/    모듈 간 인터페이스 계약
│  │  ├─ parsing/    PyMuPDF 폼필드·좌표 추출
│  │  ├─ rag/        청킹·임베딩·Qdrant 검색
│  │  ├─ generation/ Ollama(qwen3) 필드값 생성
│  │  ├─ injection/  좌표 한글 주입·평탄화
│  │  └─ eval/       KPI 측정 하네스
│  ├─ scripts/       양식 생성·인덱싱·평가 실행
│  └─ tests/         37개 (오프라인 빠른 검증)
├─ frontend/         React + Vite 대시보드
├─ data/             knowledge(지식) · forms(양식) · qdrant(인덱스)
└─ docker-compose.yml
```

## KPI (기획서 11장 — 실측)

```bash
cd backend && uv run python -m scripts.run_eval
```

| KPI (합격선) | 견적서·단순 | 견적서·표준 | 사업계획서 |
|---|:---:|:---:|:---:|
| 채움 정확도 (≥ 80%) | 93% | 100% | 100% |
| 시간 단축 (≥ 50%) | 98% | 99% | 100% |
| 근거 일치율 (≥ 90%) | 100% | 88%¹ | 100% |
| 외부 호출 0건 (소켓 실측) | 0건 | 0건 | 0건 |

> ¹ 표준 견적서 근거율 88%는 자동 계산값(부가세·합계) 2개 때문 — 값은 정확하나 strict 근거 매칭에서 제외됨. 정직하게 측정값 그대로 보고한다.

## 문서

**설계**
- [요구사항 정의서](docs/요구사항정의서.md) — 기능·비기능 요구사항 · 제약 · 우선순위
- [빅데이터 분석 정의서](docs/빅데이터분석정의서.md) — 데이터 준비·전처리·분석·모델·검증
- [시스템 구성도](docs/시스템구성도.md) — 계층 아키텍처 · 처리 흐름 · 배포 구성 (Mermaid)
- [유스케이스 다이어그램](docs/유스케이스.md) — 액터 · 유스케이스 · 관계
- [데이터베이스 요구사항 분석서](docs/데이터베이스요구사항분석서.md) — 요구사항 · 객체 정의 · ERD
- [ERD DDL](docs/erd.txt) — aquerytool 임포트용 9개 테이블 스키마
- [테이블 명세서](docs/테이블명세서.md) — 컬럼 명세 + 관계 요약

**발표**
- [발표 정리](docs/발표정리.md) — 슬라이드 구성 · Q&A · 핵심 숫자
- [발표 대본](docs/발표대본.md) — 슬라이드별 대사 · 데모 내레이션

**모듈·운영**
- [백엔드 README](backend/README.md) — 구조 · 실행 · API
- [프론트엔드 README](frontend/README.md) — UI 흐름 · 실행
- [KPI 평가 하네스](backend/eval/README.md) — 측정 방법 · 데이터셋
- [월요일 교체 가이드](docs/월요일_교체가이드.md) — 기획서 지식 교체 절차

## 팀

뚝딱(TookTak) — 김세경(총괄·프론트) · 채요한(파싱) · 박은선(RAG) · 이권형(생성·백엔드)
