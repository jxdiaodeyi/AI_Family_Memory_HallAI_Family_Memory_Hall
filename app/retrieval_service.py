from __future__ import annotations

import math
from dataclasses import dataclass

import httpx

from app.settings import Settings
from app.view_models import SearchDocument, SearchHit


@dataclass
class RankedDocument:
    document: SearchDocument
    score: float


class MemoryRetriever:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def search(self, query: str, documents: list[SearchDocument]) -> list[SearchHit]:
        clean_query = query.strip()
        if not clean_query:
            return []

        if self.settings.embedding_provider.strip().lower() == "siliconflow" and self.settings.resolved_embedding_api_key:
            try:
                ranked = await self._search_with_embeddings(clean_query, documents)
                if ranked:
                    return ranked
            except Exception:
                pass

        return self._search_with_keywords(clean_query, documents)

    async def _search_with_embeddings(self, query: str, documents: list[SearchDocument]) -> list[SearchHit]:
        payload = {
            "model": self.settings.embedding_model,
            "input": [query] + [item.search_text for item in documents],
        }
        headers = {
            "Authorization": f"Bearer {self.settings.resolved_embedding_api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=self.settings.llm_request_timeout) as client:
            response = await client.post(
                f"{self.settings.siliconflow_base_url.rstrip('/')}/embeddings",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()

        vectors = [item["embedding"] for item in response.json()["data"]]
        query_vector = vectors[0]
        doc_vectors = vectors[1:]
        ranked = [
            RankedDocument(document=doc, score=_cosine_similarity(query_vector, vector))
            for doc, vector in zip(documents, doc_vectors, strict=False)
        ]
        ranked.sort(key=lambda item: item.score, reverse=True)
        top_ranked = ranked[:8]

        if self.settings.rerank_provider.strip().lower() == "siliconflow" and self.settings.resolved_rerank_api_key:
            reranked = await self._rerank(query, top_ranked)
            if reranked:
                top_ranked = reranked

        return [self._to_hit(item.document, item.score) for item in top_ranked if item.score > 0]

    async def _rerank(self, query: str, ranked: list[RankedDocument]) -> list[RankedDocument]:
        payload = {
            "model": self.settings.rerank_model,
            "query": query,
            "documents": [item.document.search_text for item in ranked],
            "top_n": min(len(ranked), 8),
        }
        headers = {
            "Authorization": f"Bearer {self.settings.resolved_rerank_api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=self.settings.llm_request_timeout) as client:
            response = await client.post(
                f"{self.settings.siliconflow_base_url.rstrip('/')}/rerank",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()

        results = response.json().get("results", [])
        reranked: list[RankedDocument] = []
        for item in results:
            index = int(item.get("index", -1))
            if 0 <= index < len(ranked):
                reranked.append(
                    RankedDocument(document=ranked[index].document, score=float(item.get("relevance_score", 0.0)))
                )
        return reranked or ranked

    def _search_with_keywords(self, query: str, documents: list[SearchDocument]) -> list[SearchHit]:
        query_terms = [term for term in query.replace("，", " ").replace("。", " ").split() if term]
        if not query_terms:
            query_terms = [query]

        scored: list[RankedDocument] = []
        for item in documents:
            text = item.search_text
            score = sum(text.count(term) for term in query_terms)
            if score == 0 and query in text:
                score = 1
            if score > 0:
                scored.append(RankedDocument(document=item, score=float(score)))

        scored.sort(key=lambda item: item.score, reverse=True)
        return [self._to_hit(item.document, item.score) for item in scored[:8]]

    def _to_hit(self, document: SearchDocument, score: float) -> SearchHit:
        insight = document.insight
        return SearchHit(
            record_id=document.record.id,
            owner_id=document.record.owner_id,
            title=document.record.simulated_title,
            summary=document.record.simulated_summary,
            score=round(score, 4),
            people_hint=insight.people_hint if insight else "",
            time_hint=insight.time_hint if insight else "",
            location_hint=insight.location_hint if insight else "",
            keywords_text=insight.keywords_text if insight else "",
        )


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right, strict=False))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)

