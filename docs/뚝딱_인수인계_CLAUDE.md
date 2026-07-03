# 뚝딱(TookTak) 프로젝트 인수인계 — Claude 온보딩 문서

> 이 파일은 **Claude(또는 개발자)가 뚝딱 프로젝트에 처음 투입될 때 읽는 컨텍스트 문서**다.
> 이것만 읽으면 구조·기술·운영·주의사항을 파악하고 바로 이어서 작업할 수 있게 작성했다.
> 기준: 운영본(https://tooktak.xos.kr), 작업 루트 `/workspace/tooktak/www/`.

---

## 0. 한 문장 정의

뚝딱은 **"빈 PDF 양식 + 컨셉 한 줄"을 넣으면, 사내 문서를 근거로 빈칸을 자동으로 채워 완성 PDF를 만드는, 외부로 데이터를 한 건도 안 내보내는(온프레미스) LLM·RAG 문서 자동화 시스템**이다.

핵심 가치 3가지: ① 빈 양식 자동 채움(좌표 정밀 주입) ② 외부 전송 0건(온프레미스 보안) ③ 근거/추론 구분(환각 제어).

팀 뚝딱 · 엑시오 기업과제(PBL) · 멘토 김전일. 팀장 김세경(기획·프론트), 채요한(파싱), 박은선(RAG), 이권형(생성·백엔드).

---

## 1. 처리 흐름 (6단계 파이프라인)

```
① 업로드 → ② 파싱 → ③ 검색(RAG) → ④ 생성(LLM) → ⑤ 주입 → ⑥ 다운로드
(빈 양식)  (칸 위치)   (근거 찾기)     (값 만들기)    (칸에 박기) (완성본)
```
"양식을 읽고(파싱) → 자료를 찾고(검색) → 답을 쓰고(생성) → 칸에 박는다(주입)."

오케스트레이션은 `backend/app/services/orchestrator.py`가 담당(단방향 DAG).

---

## 2. 기술 스택 (정확 — 선언만 된 것과 실사용 구분됨)

| 영역 | 실제 사용 |
|---|---|
| 생성 LLM | Qwen3 8B (Ollama, Apache-2.0) — `.env`의 `TOOKTAK_LLM_MODEL` |
| 임베딩 | Granite-embedding 278m (768d) — `.env`의 `TOOKTAK_EMBED_MODEL` (config 기본값은 bge-m3지만 .env가 덮어씀) |
| 벡터DB | Qdrant **임베디드(로컬 파일)** — `data/qdrant/`, 단일 프로세스 락 |
| 검색 | fastembed(BM25 sparse) + dense 하이브리드(RRF) → cross-encoder(jina) 리랭킹 → 임계값 → 카테고리 라우팅 |
| 텍스트 분할 | `langchain-text-splitters`의 RecursiveCharacterTextSplitter (청킹에만 LangChain 사용) |
| PDF 파싱·주입 | **PyMuPDF(fitz)** — 핵심. 폼필드·좌표 추출 + 한글 주입·평탄화 |
| PDF 텍스트추출 폴백 | **pdfplumber** — fitz가 못 뽑는 PDF 대비(orchestrator `_extract_text`) |
| PDF 문서 생성(보조) | ReportLab — `backend/scripts/make_*.py`에서만 |
| 한글 폰트 | **NanumGothic(OFL) 번들** — `backend/assets/fonts/NanumGothic.ttf` |
| 백엔드 | FastAPI · Uvicorn · Python 3.11 |
| DB | PostgreSQL · SQLAlchemy 2.0 (`backend/app/db.py`) |
| 프론트 | React 18 · Vite 6 · 순수 CSS (SPA, `frontend/src/App.jsx` 단일 파일) |
| 배포 | nginx(리버스 프록시·TLS) · supervisord · Let's Encrypt |

> ⚠️ `pypdf`는 미사용이라 pyproject에서 제거됨. pdfplumber는 텍스트추출 폴백으로 실사용.

---

## 3. 디렉터리·파일 지도 (어디에 뭐가 있나)

```
www/
├─ backend/
│  ├─ app/
│  │  ├─ api/routes.py          REST 엔드포인트(auth·forms·documents·knowledge·settings·files) + 다운로드 화이트리스트
│  │  ├─ config.py              설정값(청크 800/오버랩 120, top_k 4, 카테고리, 경로, 모델 기본값)
│  │  ├─ db.py                  PostgreSQL 영속화(사용자·폼·문서·이력)
│  │  ├─ main.py                앱 진입점 + lifespan(self-heal 재인덱싱) + dist StaticFiles 서빙
│  │  ├─ parsing/parser.py      AcroForm 위젯(필드명·타입·좌표·필수) 추출 (fitz)
│  │  ├─ parsing/flat_parser.py 비-AcroForm(평면) PDF 처리
│  │  ├─ rag/pipeline.py        Qdrant 하이브리드 검색·리랭킹·owner 격리 필터·add/delete
│  │  ├─ rag/embeddings.py      Granite 임베딩(배치 + 점진적 축소 폴백 _embed_one_safe)
│  │  ├─ rag/preprocess.py      청킹(langchain-text-splitters)
│  │  ├─ generation/generator.py 근거 기반 값 생성 + grounded 판정(_is_grounded), grounded_ratio
│  │  ├─ generation/llm.py      Ollama(Qwen3) 호출(think=False, JSON 강제)
│  │  ├─ generation/prompts.py  프롬프트 템플릿
│  │  ├─ injection/injector.py  좌표에 NanumGothic 주입·평탄화(폭 정밀 측정)
│  │  ├─ services/orchestrator.py 파이프라인 + 지식베이스 관리(_extract_text: fitz→pdfplumber 폴백)
│  │  ├─ services/store.py      업로드 폼 인메모리 스토어
│  │  ├─ schemas/               모듈 간 인터페이스 계약(form·generation·rag·api)
│  │  └─ eval/                  harness.py(KPI 측정)·metrics.py(숫자인식 채점)·netguard.py(외부호출 감시)
│  ├─ scripts/                  양식·문서 생성(make_*.py, ReportLab), 인덱싱, run_eval.py
│  ├─ assets/fonts/NanumGothic.ttf  번들 한글 폰트
│  ├─ eval/datasets/*.json      평가셋(quote_basic·standard_quote·business_plan)
│  ├─ .env                      실행 환경값(모델·DB·Ollama·기본사용자) — 비밀 포함, 커밋 금지
│  └─ pyproject.toml            의존성
├─ frontend/
│  └─ src/App.jsx               로그인·대시보드·작성마법사·문서관리·지식베이스·설정·마이페이지 (단일 파일)
│     (주의: App.jsx.bak* 다수는 백업 잔재 — 무시. 실제 파일은 App.jsx)
├─ data/
│  ├─ knowledge/                사내 공용 지식(_global) — 모든 사용자 공유 (.md/.txt)
│  ├─ knowledge_user/<email>/<category>/  사용자별 개인 지식(PDF·md·txt), owner 격리
│  ├─ knowledge_samples/        시연용 샘플 회사정보 PDF(미래솔루션·뚝딱컴퍼니 등)
│  ├─ forms/                    빈 양식 PDF(견적서·한국선급·거래명세서 등 데모)
│  ├─ qdrant/                   Qdrant 임베디드 인덱스(.knowledge_sig 서명 파일 포함)
│  ├─ uploads/·outputs/         업로드 원본·생성 결과
│  └─ fastembed/                fastembed 모델 캐시
└─ docs/                        설계서·발표자료·다이어그램·인수인계
```

---

## 4. 설정 (.env / config.py)

**`backend/.env`** (실행 환경 — 여기 값이 config 기본값을 덮어씀):
- `TOOKTAK_LLM_MODEL=qwen3:8b`
- `TOOKTAK_EMBED_MODEL=granite-embedding:278m`
- `TOOKTAK_OLLAMA_BASE_URL=...`
- `TOOKTAK_DB_URL=...` (PostgreSQL, 비밀번호 포함 → 노출 금지)
- `TOOKTAK_DEFAULT_USER_EMAIL / _NAME`

**`backend/app/config.py`** 주요값:
- `chunk_size=800`, `chunk_overlap=120`, `top_k=4`
- `rag_default_category="회사정보"`, `rag_categories={...}`(한국선급 등)
- 경로: `forms_dir`, `upload_dir`, `knowledge_dir`(공용), `knowledge_user_dir`(개인), `qdrant_dir`

---

## 5. 지식(RAG) 구조 — 매우 중요

**3층 구조 + owner 격리:**
- `_global` (사내 공용): `data/knowledge/` — **모든 로그인 사용자가 공유**. 스마트인재개발원 회사정보·단가·거래조건 등.
- 개인 지식: `data/knowledge_user/<이메일>/<카테고리>/` — **본인만**.
- 생성 시 `owner_ids = ["_global", 로그인이메일]` → 검색은 이 owner 청크만 반환(orchestrator.py). **부계정은 주계정 개인지식 못 봄.**

**카테고리 라우팅**: 컨셉을 카테고리로 분류해 도메인 교차 노이즈 차단(견적↔회사정보, 선급↔한국선급).

**참고자료 첨부**: 생성 시 `attachment_text`로 임시 근거 주입(저장 안 함). 시연에서 "상대 업체 PDF"를 이 방식으로 넣음.

---

## 6. 배포·운영 (⚠️ 함정 주의)

- **nginx 설정 위치**: `/workspace/etc/nginx/nginx.conf` ← **기본 위치 `/etc/nginx/`가 아님!** (`-c` 옵션으로 지정). tooktak 서버 블록에 `client_max_body_size 500m`, `/`와 `/api`를 `127.0.0.1:8000`으로 프록시. **소유자 root/nabi — tooktak 계정은 수정 불가(sudo 없음).**
- **백엔드가 프론트 직접 서빙**: FastAPI가 `frontend/dist`를 StaticFiles로 서빙. → **배포 = `npm run build` + 백엔드 재시작**.
- **백엔드 재시작 방법**: 포트 8000 PID를 kill → supervisord/워처가 자동 재기동. **재시작 직후 ~10초간 502 블립** 정상 → sleep 후 재확인.
  ```bash
  PID=$(ss -ltnp | grep ':8000' | grep -o 'pid=[0-9]*' | cut -d= -f2 | head -1); kill "$PID"
  # 이후 health가 200 될 때까지 대기(약 10초) + 추가 502 블립 가능
  ```
- **self-heal 재인덱싱**: 시작 시 임베딩 차원 변경 또는 지식 코퍼스 서명(`data/qdrant/.knowledge_sig`) 변경 감지 → 자동 전체 재인덱싱(main.py `_reindex_if_needed`).
- **업로드 상한**: nginx 500MB + 백엔드 500MB(routes.py `upload_knowledge`, 두 곳 `500*1024*1024`).
- **대용량/대량 적재(웹 우회)**: 파일을 `data/knowledge_user/<email>/<category>/`에 직접 복사 → `data/qdrant/.knowledge_sig` 삭제 → 백엔드 재시작 → 자동 재인덱싱.

---

## 7. Qdrant 단일 프로세스 락 (반드시 인지)

임베디드 Qdrant는 **한 프로세스만 열 수 있다.** 백엔드가 실행 중이면 **별도 스크립트에서 RAGPipeline()을 열 수 없다(락 충돌).**
- 평가·채움 테스트는 **실행 중 백엔드의 HTTP API로** 하거나(권장), 백엔드를 멈추고 실행.
- 재인덱싱도 외부 스크립트로 못 하고 **백엔드가 시작 시 스스로** 함(위 self-heal).

---

## 8. KPI·평가

- 하네스: `backend/app/eval/harness.py`, 채점: `metrics.py`(숫자 포맷 인식: 600만원=6,000,000 동일 처리), 외부호출 감시: `netguard.py`(소켓 실측).
- 임계: 정확도 ≥0.80, 시간단축 ≥0.50, **근거일치율 ≥0.90**, 외부호출 0.
- 실측(현행): 정확도 100% 수준, 근거율 누적 90.9%(계산값은 '추론'으로 분류돼 표준견적 개별은 낮음), 외부호출 0.
- **근거/추론 판정**: `generation/generator.py` `_is_grounded`(느슨한 부분일치 휴리스틱). 값이 근거·컨셉·첨부에 있으면 grounded=True.

---

## 9. 트러블슈팅 이력 (겪은 문제 → 해결)

1. BGE-M3 임베딩 NaN 반환 버그 → Granite로 교체.
2. LLM 속도/라이선스: 14b(290초)·EXAONE(비상업) → Qwen3 8B(20초, Apache-2.0).
3. 벡터DB: ChromaDB(계획) → Qdrant(하이브리드·필터).
4. 대용량 임베딩 context length 초과(400) → 점진적 축소 폴백.
5. 지식 목록 21초(2.3만 청크 scroll, 임베디드 인덱스 무효) → `.counts.json` 캐시(0.03초).
6. 검색 품질 → 하이브리드+리랭킹+임계값+라우팅.
7. owner 격리 → 페이로드 재라벨링 + 검색 owner 필터.
8. 다열 라벨 오인식 → 가장 가까운 라벨만.
9. 긴 값 넘침 → 글자 자동 축소 + 멀티라인.
10. 한글 폰트 미설치 → NanumGothic 번들.
11. PDF 추출 안정성 → fitz 1차 + pdfplumber 폴백.
12. 배포 권한 → 백엔드 StaticFiles 직접 서빙 + nginx 프록시.
13. 파일선택 업로드 실패 → onPick에서 `[...e.target.files]` 배열 스냅샷 후 value 초기화(FileList가 초기화로 비워지던 버그).
14. 업로드 25MB 제한 → nginx 500MB로 상향.
15. 친화 에러 처리 → 전역 ErrorBoundary + 친화 메시지.
16. 근거율: 계산값(합계·부가세)이 '추론' 분류(값은 정확) → 근거/추론 구분 표시.

상세 설명: `docs/개발과정_트러블슈팅_뚝딱.md`, `docs/트러블슈팅_쉬운설명_뚝딱.md`.

---

## 10. 개발 워크플로 규칙 (Claude가 지킬 것)

- **프론트 빌드/배포는 "명시적 요청 시에만"** 한다. 임의로 `npm run build` 하지 말 것.
- 프론트 변경 반영 = `cd frontend && npm run build` (백엔드가 dist 서빙하므로 별도 복사 불필요). 백엔드 코드 변경 = 백엔드 재시작.
- nginx 변경은 root 필요 → tooktak 계정 불가. 관리자에게 요청.
- 임시 파일은 스크래치패드 사용. `.bak` 파일 양산 주의(frontend/src에 이미 다수 존재).
- 새 다운로드 문서는 `docs/`에 두고 `routes.py`의 `_DOWNLOADS` 화이트리스트에 등록 + 백엔드 재시작.

---

## 11. 알려진 한계·로드맵

- 임베디드 Qdrant → 대용량 시 서버형 Qdrant로 전환 필요(한 줄 설정).
- 단일 처리(동시성 제약) → 워커·큐 증설 여지.
- 평면(비-AcroForm)·스캔 PDF는 제한적(OCR 미적용). pdfplumber 좌표로 평면양식 확장 가능.
- 추론 자원: 구형 T4 GPU라 최신 대비 느림(양자화·최신 GPU·vLLM로 개선 가능).
- 자동 PII 점검·LLM 필드검증은 계획/수동.

---

## 12. 데모/발표 자료 (다운로드 API: `/api/files/<파일명>`)

- 양식: 견적서_RAG데모.pdf, 공급자정보확인서_RAG데모.pdf, 거래명세서_RAG데모.pdf, 한국선급_검사신청서_데모.pdf(+기자재·기술지침)
- 지식 샘플: 미래솔루션_회사정보.pdf, 뚝딱컴퍼니_회사정보.pdf
- 문서: 프로젝트_최종기획서_뚝딱, 개발과정_트러블슈팅_뚝딱, 트러블슈팅_쉬운설명_뚝딱, 발표_완전정복_뚝딱, 요구사항정의서_추가항목_뚝딱, 메뉴구조도_뚝딱.png

---

> 운영 데모: https://tooktak.xos.kr — 이 문서만으로 구조·운영·주의사항 파악 후 즉시 이어서 작업 가능.
