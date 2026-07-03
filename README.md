<p align="center">
  <img src="frontend/public/logo.png" alt="TookTak 로고" width="320" />
</p>

<h1 align="center">뚝딱 (TookTak)</h1>

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.138-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white)](https://vitejs.dev/)
[![Ollama](https://img.shields.io/badge/Ollama-Qwen3_8B-000000?logo=ollama&logoColor=white)](https://ollama.com/)
[![Vector DB](https://img.shields.io/badge/Vector_DB-Qdrant-FF6F61)](https://qdrant.tech/)
[![External calls](https://img.shields.io/badge/외부_호출-0건-brightgreen)](#)

> 운영 데모: **https://tooktak.xos.kr**

LLM·RAG 기반 **지능형 문서처리(IDP) 에이전트**.
빈 PDF 양식과 컨셉 한 줄만 넣으면, **사내 문서를 근거로 빈칸을 자동으로 채워 완성 PDF**를 만든다.
**모든 처리가 사내(로컬)에서만 동작 — 외부 AI API 호출 0건.**

---

## 한눈에 보기 (Why TookTak?)

| | 일반 생성형 AI(ChatGPT 등) | **뚝딱** |
|---|:---:|:---:|
| 빈 양식 자동 채움 | ✕ (대화/요약 중심) | **✓ 좌표까지 정밀 주입** |
| 데이터 보안 | ✕ 외부 서버 전송 | **✓ 완전 온프레미스 (전송 0건)** |
| 환각(거짓 생성) 제어 | △ | **✓ RAG 근거 + 근거/추론 구분 표시** |

> 핵심 가치 3가지: **① 빈 양식 자동 채움 ② 외부 전송 0건(보안) ③ 근거/추론 구분(신뢰)**

## 처리 흐름

```
로그인 → 빈 양식 업로드 → PDF 파싱 → RAG 검색 → LLM 생성 → 검수(근거/추론) → 좌표 주입 → 다운로드
                       (parsing)    (rag)    (generation)              (injection)
```

> "**읽고(파싱) → 찾고(검색) → 쓰고(생성) → 박는다(주입)**"

## 주요 기능

- 🔐 **회원/로그인** — 이메일+비밀번호(pbkdf2) 회원가입·로그인, **사용자별 문서 이력**. 비회원은 **로그인 화면으로 게이트**(둘러보기 차단)
- 📝 **새 문서 작성 (3단계 마법사)** — ① 양식 업로드 → ② 컨셉 입력 → ③ 미리보기·다운로드
- 📎 **참고 자료 첨부** — 컨셉 입력 시 **여러 자료를 드래그앤드롭**으로 첨부 → **이번 문서만 참고 / 지식 베이스에 영구 저장** 선택
- 🧠 **RAG 근거 생성** — BM25(키워드)+dense(의미) 하이브리드 검색 → cross-encoder 리랭킹 → 관련도 임계값·카테고리 라우팅 → 로컬 LLM 생성
- 🔎 **근거/추론 구분** — 값마다 `근거`(문서에서 찾음) / `추론`(AI 계산)을 표시해 검수·수정 가능
- 📄 **좌표 한글 주입** — 추출한 폼필드 좌표에 한글 폰트로 정밀 주입·평탄화 → 완성 PDF
- 📚 **지식 베이스 (RAG)** — 사용자가 직접 사내 문서를 올려 **개인 지식 구축**(계정별 격리). **드래그앤드롭·폴더째 업로드·다중 업로드**·카테고리 분류·검색·페이지네이션·선택/전체 삭제·미리보기·이름변경. (예: 한국선급 기술규칙 77종)
- 🗂 **문서 관리** — 생성 이력 조회, **미리보기·다운로드(표시 이름)·이름변경·삭제**(우클릭 메뉴)
- ⚙️ **설정** — 연결 상태(Ollama/Qdrant/PostgreSQL)·모델·검색 방식·**외부 호출 0건** 표시
- 👤 **마이페이지** — **이름 변경**·비밀번호 변경(실시간 검증)·회원 탈퇴
- 🛡 **안정성·사용성** — 사용자 친화 오류 화면(전역 에러 바운더리·서버 점검/네트워크/세션 만료 안내), 시작 시 **자동 재인덱싱(self-heal)**

## 시연

빈 거래명세서 양식에 **컨셉 한 줄**과 거래처 자료만 넣으면, 사내 문서를 근거로 두 회사 정보와 거래 내역을 채워 완성 PDF를 만든다.

| 입력 — 빈 거래명세서 양식 | 출력 — 시스템이 채운 완성 문서 |
|:---:|:---:|
| ![빈 양식](docs/screenshots/01_blank_form.png) | ![완성 문서](docs/screenshots/02_filled_result.png) |

> 입력 컨셉: *"뚝딱컴퍼니가 미래솔루션에 LLM·RAG 문서자동화 솔루션 구축을 공급하는 거래명세서. 수량 1식."*
> → **공급자(당사)** 정보는 사내 지식(RAG)에서, **공급받는자(거래처)** 정보는 첨부한 상대 업체 자료에서 조회하고, 공급가액·부가세·합계는 **자동 계산**한다.

### 웹 UI — 업로드 → 컨셉 입력 → 미리보기

| 1. 양식 업로드 | 2. 컨셉 입력 | 3. 미리보기·다운로드 |
|:---:|:---:|:---:|
| ![업로드](docs/screenshots/ui_1_upload.png) | ![컨셉 입력](docs/screenshots/ui_2_concept.png) | ![미리보기](docs/screenshots/ui_3_preview.png) |

## 기술 스택

| 영역 | 사용 기술 |
|---|---|
| 프론트엔드 | React 18 · Vite 6 · 순수 CSS (SPA) |
| 백엔드 | FastAPI 0.138 · Uvicorn (Python 3.11) |
| LLM (생성) | **Qwen3 8B** (Apache-2.0, 상업이용 자유) via Ollama — *교체 가능* |
| 임베딩 | **Granite-embedding 278m** (IBM, 다국어 768d) via Ollama |
| 검색(RAG) | Qdrant(임베디드) · fastembed(BM25 sparse + cross-encoder 리랭킹) |
| PDF 처리 | PyMuPDF(fitz) 파싱·주입 · pdfplumber 텍스트추출 폴백 · ReportLab 양식·문서 생성 |
| DB | PostgreSQL · SQLAlchemy 2.0 (문서·사용자 이력) |
| 배포 | nginx(리버스 프록시·TLS) · supervisord · Let's Encrypt |

> 💡 LLM/임베딩 모델은 `backend/.env` 한 줄로 교체 가능. (상업 배포 시 Apache-2.0 모델로 전환 등)

## 빠른 시작 — Docker (권장)

```bash
docker compose up --build
# 프론트엔드: http://localhost:5173
# 백엔드 API 문서: http://localhost:8000/docs
```

## 빠른 시작 — 로컬 개발

```bash
# 0) Ollama + 모델 (최초 1회)
ollama pull qwen3:8b              # 생성 LLM (Apache-2.0)
ollama pull granite-embedding:278m  # 임베딩

# 1) 백엔드
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e .
uvicorn app.main:app --port 8000   # 시작 시 임베딩 차원 불일치하면 자동 재인덱싱

# 2) 프론트엔드 (다른 터미널)
cd frontend
npm install
npm run dev                         # http://localhost:5173
```

> `backend/.env` 로 모델·DB·Ollama 주소를 설정한다(`TOOKTAK_LLM_MODEL`, `TOOKTAK_EMBED_MODEL`, `TOOKTAK_DB_URL` …).

## 프로젝트 구조

```
www/
├─ backend/                FastAPI — 파싱·RAG·생성·주입·인증
│  ├─ app/
│  │  ├─ api/routes.py     REST 엔드포인트 (auth·forms·documents·settings·files)
│  │  ├─ schemas/          모듈 간 인터페이스 계약
│  │  ├─ parsing/          PyMuPDF 폼필드·좌표 추출
│  │  ├─ rag/              청킹·임베딩(Granite)·Qdrant 하이브리드 검색
│  │  ├─ generation/       Ollama(Qwen3 8B) 필드값 생성
│  │  ├─ injection/        좌표 한글 주입·평탄화
│  │  ├─ services/         orchestrator(파이프라인) · store
│  │  ├─ db.py             PostgreSQL 영속화(사용자·폼·문서·이력)
│  │  └─ main.py           앱 진입점 + dist 정적 서빙 + 자동 재인덱싱
│  └─ scripts/             양식 생성·인덱싱·평가
├─ frontend/               React + Vite SPA
│  └─ src/App.jsx          로그인·대시보드·작성마법사·문서관리·설정·마이페이지
├─ data/                   knowledge(지식) · forms(양식) · qdrant(인덱스)
└─ docs/                   설계서·발표자료·다이어그램·스크린샷
```

## 배포 (운영 — tooktak.xos.kr)

- **nginx** 가 `/api` 와 `/` 를 모두 백엔드(`127.0.0.1:8000`)로 프록시 → 백엔드(FastAPI)가 **빌드된 프론트(`frontend/dist`)를 직접 서빙**.
- **배포 = `npm run build` + 백엔드 재시작** (별도 웹루트 복사 불필요).
- **supervisord** 가 백엔드를 자동 기동·크래시 복구. **Let's Encrypt** 로 HTTPS.
- 시작 시 임베딩 차원이 바뀌면(모델 교체) **자동 재인덱싱**되는 self-heal 내장.

## KPI (실측)

| KPI (합격선) | 견적서·단순 | 견적서·표준 | 사업계획서 |
|---|:---:|:---:|:---:|
| 채움 정확도 (≥ 80%) | 100% | 100% | 100% |
| 시간 단축 (≥ 50%) | 83% | 89% | 97% |
| 근거 일치율 (≥ 90%) | 100% | 63%¹ | 100% |
| 외부 호출 0건 (소켓 실측) | 0건 | 0건 | 0건 |

> ¹ 표준 견적서 63%는 단가·공급가·부가세·합계 등 자동 계산값이 '추론'으로 분류된 것 — 값은 정확, 코퍼스 근거에만 없을 뿐. (Qwen3 8B 재검증, 2026-06-26)

## 문서

- **[화면설계서](docs/화면설계서.pptx)** — 변경이력 · 플로우차트 · 메뉴구성 · 화면별 설계
- [발표 이해가이드](docs/발표_이해가이드.md) — 비전공 팀원용 시스템 이해 + Q&A
- [요구사항 정의서](docs/요구사항정의서.md) · [DB 요구사항분석서](docs/데이터베이스요구사항분석서.md) · [테이블 명세서](docs/테이블명세서.md)
- [시스템 구성도](docs/시스템구성도.md) · [유스케이스](docs/유스케이스.md) · [ERD](docs/erd.txt)

## 팀

뚝딱(TookTak) · 엑시오 기업과제(PBL) · 멘토 김전일
**김세경**(총괄·프론트) · **채요한**(파싱) · **박은선**(RAG) · **이권형**(생성·백엔드)
