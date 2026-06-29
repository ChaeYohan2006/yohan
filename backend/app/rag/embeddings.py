"""임베딩 래퍼 — Ollama BGE-M3 (1024차원, 다국어).

pipeline 은 Embedder 프로토콜에만 의존하므로, 테스트는 가짜 임베더를 주입하고
모델 교체는 이 클래스(또는 settings.embed_model)만 바꾸면 된다.
BGE-M3 는 한국어·영어 혼합 문서에 강해 견적서·기획서·선급 양식 검색에 적합.
(중장기: dense+sparse 하이브리드 — FlagEmbedding 으로 sparse 추가 + RRF)
"""
from typing import Protocol

from app.config import settings


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    def __init__(self, model: str | None = None, base_url: str | None = None):
        import ollama

        self.model = model or settings.embed_model
        self._client = ollama.Client(host=base_url or settings.ollama_base_url)

    def embed(self, texts: list[str], batch_size: int = 64) -> list[list[float]]:
        if not texts:
            return []
        # 배치로 호출하되, 컨텍스트 초과로 실패하면 개별 처리로 폴백(대형/밀집 문서 안전).
        out: list[list[float]] = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            try:
                resp = self._client.embed(model=self.model, input=batch, truncate=True)
                out.extend(list(v) for v in resp.embeddings)
            except Exception:
                out.extend(self._embed_one_safe(t) for t in batch)
        return out

    def _embed_one_safe(self, text: str) -> list[float]:
        """단건 임베딩 — 컨텍스트 초과 시 길이를 줄여가며 재시도(밀집 청크 대응).

        토큰 밀도 높은 청크(표·숫자·영문 혼합)는 글자 수가 작아도 512토큰을 넘을 수
        있어 Ollama가 에러를 낸다. 2/3씩 줄여 끝내 임베딩(전체 원문은 페이로드에 보존).
        """
        s = text
        for _ in range(8):
            try:
                resp = self._client.embed(model=self.model, input=[s], truncate=True)
                return list(resp.embeddings[0])
            except Exception:
                if len(s) <= 80:
                    break
                s = s[: max(80, len(s) * 2 // 3)]
        resp = self._client.embed(model=self.model, input=[s[:80]], truncate=True)
        return list(resp.embeddings[0])
