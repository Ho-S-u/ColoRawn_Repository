"""
ColoRawn RAG 검색 엔진
backend/knowledge/color_theory.md 문서를 섹션별 청크로 색인화하고,
한국어 형태소에 강한 문자 n-gram TF-IDF + 키워드 유사도 검색을 수행한다.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

KNOWLEDGE_PATH = Path(__file__).resolve().parent / "knowledge" / "color_theory.md"


class ColorKnowledgeRAG:
    def __init__(self, knowledge_path: Path = KNOWLEDGE_PATH) -> None:
        self.knowledge_path = knowledge_path
        self.chunks: List[Dict[str, str]] = []
        self.vectorizer: TfidfVectorizer | None = None
        self.matrix = None
        self._load_and_index()

    def _load_and_index(self) -> None:
        if not self.knowledge_path.exists():
            return

        text = self.knowledge_path.read_text(encoding="utf-8")
        lines = text.splitlines()

        current_section = "색채 지식"
        current_title = "개요"
        buffer: List[str] = []
        chunks: List[Dict[str, str]] = []

        def flush_chunk() -> None:
            body = "\n".join(buffer).strip()
            if body:
                chunks.append(
                    {
                        "id": f"chunk-{len(chunks) + 1}",
                        "section": current_section,
                        "title": current_title,
                        "content": body,
                    }
                )

        for line in lines:
            if line.startswith("## "):
                flush_chunk()
                buffer = []
                current_section = line[3:].strip()
                current_title = current_section
            elif line.startswith("### "):
                flush_chunk()
                buffer = []
                current_title = line[4:].strip()
            elif line.startswith("# "):
                continue
            else:
                buffer.append(line)

        flush_chunk()

        self.chunks = chunks
        if not chunks:
            return

        corpus = [f"{c['section']} {c['title']}\n{c['content']}" for c in chunks]
        # 별도 형태소 분석기 없이도 한국어 조사·어미 변화를 잘 포착하도록 문자 n-gram 사용
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        self.matrix = self.vectorizer.fit_transform(corpus)

    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        if not self.chunks or self.vectorizer is None or self.matrix is None:
            return []

        cleaned = query.strip()
        if not cleaned:
            return []

        q_vec = self.vectorizer.transform([cleaned])
        scores = cosine_similarity(q_vec, self.matrix).flatten()

        # 제목/본문에 검색어 토큰이 직접 포함된 경우 소폭 가산점 부여
        tokens = [t for t in re.split(r"[\s,./?!]+", cleaned.lower()) if len(t) >= 2]
        boosted = scores.copy()
        for idx, chunk in enumerate(self.chunks):
            haystack = f"{chunk['section']} {chunk['title']} {chunk['content']}".lower()
            hits = sum(1 for tok in tokens if tok in haystack)
            if hits > 0:
                boosted[idx] += 0.08 * min(hits, 4)

        top_indices = np.argsort(boosted)[::-1][:top_k]
        results: List[Dict[str, Any]] = []
        for idx in top_indices:
            score = float(boosted[int(idx)])
            if score <= 0.02:
                continue
            chunk = self.chunks[int(idx)]
            results.append(
                {
                    "id": chunk["id"],
                    "section": chunk["section"],
                    "title": chunk["title"],
                    "content": chunk["content"],
                    "score": round(score, 4),
                }
            )
        return results


rag_engine = ColorKnowledgeRAG()
