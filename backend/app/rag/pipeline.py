"""RAG 파이프라인 — 담당: 박은선.

벡터스토어: Qdrant(임베디드 로컬, path 모드 → 서버 불필요).
임베딩: BGE-M3(1024d, dense) via Ollama + BM25(sparse) via fastembed.
검색(2단계):
  1) dense(의미) + sparse(어휘) → Qdrant 네이티브 RRF 융합으로 후보 N개 (하이브리드)
  2) cross-encoder(jina multilingual)로 (질의,후보) 직접 채점 → top-k 정밀 재정렬

dense 는 의미 유사, sparse(BM25)는 정확 키워드·번호(선급번호·IMO 등) 매칭에 강하고,
cross-encoder 는 질의-문서를 함께 보고 정밀 채점한다. 견적서·선급 양식처럼 고유명사·
코드가 많은 도메인에 특히 효과적이다.

[로컬 ↔ 서버 전환] QdrantClient(path=...) → QdrantClient(url="http://...:6333") 한 줄.
[끄기] RAGPipeline(hybrid=False, rerank=False) — dense 단일 검색(단위 테스트 등).
"""
from pathlib import Path

from app.config import settings
from app.rag.embeddings import Embedder, OllamaEmbedder
from app.rag.preprocess import chunk_text, clean_text
from app.schemas.rag import RetrievalResult, RetrievedChunk

_KNOWLEDGE_GLOBS = ("*.md", "*.txt")
_DENSE = "dense"
_SPARSE = "sparse"
_GLOBAL = "_global"  # 사내 공용 지식의 owner 키 (사용자 개인 지식은 owner=이메일)


class RAGPipeline:
    def __init__(
        self,
        embedder: Embedder | None = None,
        persist_dir: Path | str | None = None,
        collection_name: str = "tooktak_knowledge",
        hybrid: bool = True,
        rerank: bool = True,
    ):
        self._embedder = embedder
        self.persist_dir = Path(persist_dir) if persist_dir else settings.qdrant_dir
        self.collection_name = collection_name
        self.hybrid = hybrid
        self.rerank = rerank
        self._client = None
        self._bm25 = None
        self._reranker = None
        self._cat_vecs = None  # 카테고리 설명 임베딩 캐시 (라우팅용)

    # --- 지연 초기화 (생성만으로는 Ollama·디스크 작업 없음) ---
    @property
    def embedder(self) -> Embedder:
        if self._embedder is None:
            self._embedder = OllamaEmbedder()
        return self._embedder

    @property
    def bm25(self):
        """BM25 sparse 인코더 (fastembed). 모델 캐시는 프로젝트 폴더에 고정."""
        if self._bm25 is None:
            from fastembed import SparseTextEmbedding

            self._bm25 = SparseTextEmbedding(
                "Qdrant/bm25", cache_dir=str(settings.fastembed_dir)
            )
        return self._bm25

    @property
    def reranker(self):
        """cross-encoder 리랭커 (fastembed, onnx). 캐시는 프로젝트 폴더에 고정."""
        if self._reranker is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            self._reranker = TextCrossEncoder(
                settings.rerank_model, cache_dir=str(settings.fastembed_dir)
            )
        return self._reranker

    @property
    def client(self):
        if self._client is None:
            from qdrant_client import QdrantClient

            self.persist_dir.mkdir(parents=True, exist_ok=True)
            self._client = QdrantClient(path=str(self.persist_dir))
        return self._client

    def _sparse_docs(self, texts: list[str]):
        from qdrant_client import models

        out = []
        for e in self.bm25.embed(texts):
            out.append(models.SparseVector(
                indices=[int(i) for i in e.indices],
                values=[float(v) for v in e.values],
            ))
        return out

    def _sparse_query(self, query: str):
        from qdrant_client import models

        e = next(iter(self.bm25.query_embed(query)))
        return models.SparseVector(
            indices=[int(i) for i in e.indices],
            values=[float(v) for v in e.values],
        )

    def _recreate(self, dim: int):
        """컬렉션을 비우고 새로 만든다 (전체 재인덱싱). dense 코사인 + (선택)sparse."""
        from qdrant_client import models

        if self.client.collection_exists(self.collection_name):
            self.client.delete_collection(self.collection_name)
        self.client.create_collection(
            self.collection_name,
            vectors_config={
                _DENSE: models.VectorParams(size=dim, distance=models.Distance.COSINE)
            },
            sparse_vectors_config=(
                {_SPARSE: models.SparseVectorParams()} if self.hybrid else None
            ),
        )

    # --- 인덱싱 ---
    def _category_of(self, path: Path, root: Path) -> str:
        """파일 경로 → 카테고리. 지정 폴더는 매핑, 그 외(루트)는 기본 카테고리."""
        rel = path.relative_to(root)
        if len(rel.parts) > 1:
            return settings.rag_category_dirs.get(rel.parts[0], settings.rag_default_category)
        return settings.rag_default_category

    def index(self, docs_dir: Path | str | None = None) -> int:
        root = Path(docs_dir) if docs_dir else settings.knowledge_dir
        docs: list[tuple[str, str, str]] = []
        for pattern in _KNOWLEDGE_GLOBS:
            for path in sorted(root.rglob(pattern)):  # 하위 폴더까지 재귀
                docs.append((path.read_text(encoding="utf-8"), path.name,
                             self._category_of(path, root)))
        return self.index_documents(docs)

    def index_documents(self, docs: list, owner: str = _GLOBAL) -> int:
        """(텍스트, 출처[, 카테고리]) 목록을 정제·청킹·중복제거 후 dense(+sparse) 저장.

        전체 재생성(_recreate) 방식 — 사내 공용 지식 인덱싱용. 사용자 개인 지식은
        컬렉션을 비우지 않는 add_documents()로 증분 추가한다.
        """
        from qdrant_client import models

        texts: list[str] = []
        sources: list[str] = []
        cats: list[str] = []
        seen: set[str] = set()
        for item in docs:
            raw, source = item[0], item[1]
            cat = item[2] if len(item) > 2 else settings.rag_default_category
            for ch in chunk_text(
                clean_text(raw), settings.chunk_size, settings.chunk_overlap
            ):
                if ch in seen:  # 중복 청크 제거
                    continue
                seen.add(ch)
                texts.append(ch)
                sources.append(source)
                cats.append(cat)

        if not texts:
            if self.client.collection_exists(self.collection_name):
                self.client.delete_collection(self.collection_name)
            return 0

        dense = self.embedder.embed(texts)
        sparse = self._sparse_docs(texts) if self.hybrid else None
        self._recreate(len(dense[0]))

        points = []
        for i, (t, s) in enumerate(zip(texts, sources)):
            vec = {_DENSE: dense[i]}
            if sparse is not None:
                vec[_SPARSE] = sparse[i]
            points.append(
                models.PointStruct(id=i, vector=vec,
                                   payload={"text": t, "source": s,
                                            "category": cats[i], "owner": owner})
            )
        self.client.upsert(self.collection_name, points=points)
        return len(texts)

    # --- 사용자 개인 지식 (증분 추가/삭제/목록) ---
    def _ensure_collection(self, dim: int) -> None:
        """컬렉션이 없으면 생성(있으면 그대로). 전체 재생성과 달리 기존 데이터 보존."""
        from qdrant_client import models

        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                self.collection_name,
                vectors_config={
                    _DENSE: models.VectorParams(size=dim, distance=models.Distance.COSINE)
                },
                sparse_vectors_config=(
                    {_SPARSE: models.SparseVectorParams()} if self.hybrid else None
                ),
            )

    def add_documents(self, docs: list, owner: str) -> int:
        """사용자 문서를 컬렉션을 비우지 않고 증분 추가한다(owner로 격리).

        포인트 ID는 (owner|source|chunk_index) 결정적 UUID → 재업로드 시 덮어쓰기(중복 X).
        """
        import uuid as _uuid

        from qdrant_client import models

        texts: list[str] = []
        sources: list[str] = []
        cats: list[str] = []
        for item in docs:
            raw, source = item[0], item[1]
            cat = item[2] if len(item) > 2 else settings.rag_default_category
            for ch in chunk_text(clean_text(raw), settings.chunk_size, settings.chunk_overlap):
                texts.append(ch); sources.append(source); cats.append(cat)
        if not texts:
            return 0
        dense = self.embedder.embed(texts)
        self._ensure_collection(len(dense[0]))
        sparse = self._sparse_docs(texts) if self.hybrid else None
        points = []
        for i, (t, s, c) in enumerate(zip(texts, sources, cats)):
            vec = {_DENSE: dense[i]}
            if sparse is not None:
                vec[_SPARSE] = sparse[i]
            pid = str(_uuid.uuid5(_uuid.NAMESPACE_URL, f"{owner}|{s}|{i}"))
            points.append(models.PointStruct(
                id=pid, vector=vec,
                payload={"text": t, "source": s, "category": c, "owner": owner}))
        self.client.upsert(self.collection_name, points=points)
        return len(texts)

    def delete_source(self, owner: str, source: str) -> None:
        """특정 사용자의 특정 문서(파일) 청크를 모두 삭제."""
        from qdrant_client import models

        if not self.client.collection_exists(self.collection_name):
            return
        self.client.delete(self.collection_name, points_selector=models.Filter(must=[
            models.FieldCondition(key="owner", match=models.MatchValue(value=owner)),
            models.FieldCondition(key="source", match=models.MatchValue(value=source)),
        ]))

    def ensure_payload_indexes(self) -> None:
        """owner·source·category 키워드 인덱스 생성(필터·카운트 가속). 멱등."""
        from qdrant_client import models

        if not self.client.collection_exists(self.collection_name):
            return
        for field in ("owner", "source", "category"):
            try:
                self.client.create_payload_index(
                    self.collection_name, field_name=field,
                    field_schema=models.PayloadSchemaType.KEYWORD)
            except Exception:
                pass  # 이미 있으면 무시

    def count_source(self, owner: str, source: str) -> int:
        """특정 사용자의 특정 문서 청크 수 (인덱스 기반 count — 빠름)."""
        from qdrant_client import models

        if not self.client.collection_exists(self.collection_name):
            return 0
        return self.client.count(self.collection_name, count_filter=models.Filter(must=[
            models.FieldCondition(key="owner", match=models.MatchValue(value=owner)),
            models.FieldCondition(key="source", match=models.MatchValue(value=source)),
        ])).count

    def delete_sources(self, owner: str, sources: list) -> None:
        """여러 문서 청크를 한 번에 삭제 (owner + source 목록)."""
        from qdrant_client import models

        if not sources or not self.client.collection_exists(self.collection_name):
            return
        self.client.delete(self.collection_name, points_selector=models.Filter(must=[
            models.FieldCondition(key="owner", match=models.MatchValue(value=owner)),
            models.FieldCondition(key="source", match=models.MatchAny(any=list(sources))),
        ]))

    def rename_source(self, owner: str, old: str, new: str) -> None:
        """문서 이름(source) 변경 — 해당 청크들의 source 페이로드 갱신."""
        from qdrant_client import models

        if not self.client.collection_exists(self.collection_name):
            return
        self.client.set_payload(self.collection_name, payload={"source": new},
            points=models.Filter(must=[
                models.FieldCondition(key="owner", match=models.MatchValue(value=owner)),
                models.FieldCondition(key="source", match=models.MatchValue(value=old)),
            ]))

    def delete_owner(self, owner: str) -> None:
        """사용자의 모든 개인 지식 청크 삭제."""
        from qdrant_client import models

        if not self.client.collection_exists(self.collection_name):
            return
        self.client.delete(self.collection_name, points_selector=models.Filter(must=[
            models.FieldCondition(key="owner", match=models.MatchValue(value=owner)),
        ]))

    def owner_sources(self, owner: str) -> dict:
        """사용자(owner)가 가진 문서별 청크 수 {source: count}."""
        from qdrant_client import models

        out: dict[str, int] = {}
        if not self.client.collection_exists(self.collection_name):
            return out
        offset = None
        while True:
            pts, offset = self.client.scroll(
                self.collection_name,
                scroll_filter=models.Filter(must=[
                    models.FieldCondition(key="owner", match=models.MatchValue(value=owner))]),
                with_payload=True, with_vectors=False, limit=256, offset=offset,
            )
            for p in pts:
                s = (p.payload or {}).get("source", "?")
                out[s] = out.get(s, 0) + 1
            if offset is None:
                break
        return out

    # --- 멀티 코퍼스 라우팅 ---
    def _route(self, query: str, qv: list[float]) -> str | None:
        """질의를 카테고리로 라우팅(임베딩 코사인). 점수 낮거나 모호하면 None(전체 검색)."""
        cats = settings.rag_categories
        if not cats:
            return None
        try:
            import math

            if self._cat_vecs is None:  # 카테고리 설명 임베딩 1회 캐시
                keys = list(cats.keys())
                vecs = self.embedder.embed([cats[kk] for kk in keys])
                self._cat_vecs = list(zip(keys, vecs))

            def cos(a, b):
                dot = sum(x * y for x, y in zip(a, b))
                na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(x * x for x in b))
                return dot / (na * nb + 1e-9)

            scored = sorted(((cos(qv, v), kk) for kk, v in self._cat_vecs), reverse=True)
            top = scored[0]
            second = scored[1] if len(scored) > 1 else (0.0, None)
            if top[0] < settings.rag_route_min or (top[0] - second[0]) < settings.rag_route_margin:
                print(f"[RAG] 라우팅 모호(1위 {top[1]}={top[0]:.3f}) → 전체 검색", flush=True)
                return None
            print(f"[RAG] 라우팅 → '{top[1]}' (코사인 {top[0]:.3f})", flush=True)
            return top[1]
        except Exception as e:
            print(f"[RAG] 라우팅 실패({e}) → 전체 검색", flush=True)
            return None

    # --- 검색 ---
    def retrieve(self, query: str, top_k: int | None = None,
                 owner_ids: list | None = None) -> RetrievalResult:
        from qdrant_client import models

        k = top_k or settings.top_k
        # 비어있으면 임베딩 호출 없이 즉시 반환 (오프라인 안전)
        if not self.client.collection_exists(self.collection_name):
            return RetrievalResult(query=query, chunks=[])
        if self.client.count(self.collection_name).count == 0:
            return RetrievalResult(query=query, chunks=[])

        # 1단계: 하이브리드(또는 dense)로 후보 fetch개 (리랭킹 시 더 넓게)
        fetch = settings.rerank_fetch if self.rerank else k
        dense = self.embedder.embed([query])[0]
        # 멀티 코퍼스 라우팅: 질의를 카테고리로 보내 해당 카테고리만 검색(모호하면 전체)
        # + owner 격리: owner_ids(예: ['_global', 이메일])에 해당하는 청크만 검색
        cat = self._route(query, dense)
        owner_cond = (models.FieldCondition(key="owner", match=models.MatchAny(any=owner_ids))
                      if owner_ids else None)
        # 라우팅된 카테고리 외의 '다른 알려진 코퍼스'만 제외 → 사용자 커스텀 카테고리는 항상 포함
        others = [k for k in settings.rag_categories if k != cat] if cat else []

        def _mkfilter(use_cat):
            must = [owner_cond] if owner_cond is not None else []
            must_not = []
            if use_cat and others:
                must_not.append(models.FieldCondition(
                    key="category", match=models.MatchAny(any=others)))
            if not must and not must_not:
                return None
            return models.Filter(must=must or None, must_not=must_not or None)

        def _search(flt):
            if self.hybrid:
                return self.client.query_points(
                    self.collection_name,
                    prefetch=[
                        models.Prefetch(query=dense, using=_DENSE,
                                        limit=max(fetch, 12), filter=flt),
                        models.Prefetch(query=self._sparse_query(query), using=_SPARSE,
                                        limit=max(fetch, 12), filter=flt),
                    ],
                    query=models.FusionQuery(fusion=models.Fusion.RRF),
                    limit=fetch, with_payload=True,
                )
            return self.client.query_points(
                self.collection_name, query=dense, using=_DENSE,
                limit=fetch, with_payload=True, query_filter=flt,
            )

        res = _search(_mkfilter(True))
        # 오라우팅 안전망: 카테고리 라우팅 결과가 0건이면 카테고리 제외만 풀고 재검색(owner 유지)
        if others and not res.points:
            print("[RAG] 라우팅 결과 0건 → 카테고리 해제 재검색(owner 유지)", flush=True)
            res = _search(_mkfilter(False))
        cands = [(p.payload or {}, float(p.score)) for p in res.points]

        # 2단계: cross-encoder 리랭킹 → 정밀 재정렬 (실패 시 1단계 순위 폴백)
        reranked = False
        if self.rerank and len(cands) > 1:
            try:
                import math

                scores = list(self.reranker.rerank(query, [m.get("text", "") for m, _ in cands]))
                order = sorted(range(len(cands)), key=lambda i: scores[i], reverse=True)
                cands = [(cands[i][0], 1.0 / (1.0 + math.exp(-scores[i]))) for i in order]
                reranked = True
            except Exception:
                pass  # 리랭커 로드/추론 실패 → 하이브리드 순위 그대로
        cands = cands[:k]

        # 3단계: 관련도 임계값 폴백 — 리랭킹이 실제 동작했을 때만(점수가 정규화 0~1).
        # 임계 미만 근거는 '무관'으로 보고 제외 → 도메인 밖 양식에서 헛근거 주입 방지.
        # 모두 제외되면 근거 없이 컨셉 기반 생성(값은 정직하게 '추론' 처리).
        thr = settings.rerank_min_score
        if reranked and thr > 0:
            print(f"[RAG] 리랭킹 점수(0~1): {[round(s, 3) for _, s in cands]} (임계 {thr})", flush=True)
            kept = [(m, s) for m, s in cands if s >= thr]
            if len(kept) < len(cands):
                print(f"[RAG] 관련도 임계값({thr}) 적용 → 근거 {len(cands)}개 중 "
                      f"{len(kept)}개 유지(무관 {len(cands) - len(kept)}개 제외)", flush=True)
            cands = kept

        chunks = [
            RetrievedChunk(
                text=m.get("text", ""), source=m.get("source", "unknown"),
                score=max(0.0, s), metadata=m,
            )
            for m, s in cands
        ]
        try:  # 검색 가시화 로그 (하이브리드/리랭크 결과 확인용)
            print(
                f"[RAG] hybrid={self.hybrid} rerank={self.rerank} q={query[:45]!r} "
                f"-> {[(c.source[:24], round(c.score, 3)) for c in chunks]}",
                flush=True,
            )
        except Exception:
            pass
        return RetrievalResult(query=query, chunks=chunks)
