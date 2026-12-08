"""
ColoRawn DuckDuckGo 웹 검색 연동
최신 컬러 트렌드, 디자인 팔레트 및 외부 색채 참고 자료를 검색한다.
"""

from __future__ import annotations

from typing import Any, Dict, List


def search_duckduckgo(query: str, max_results: int = 5) -> Dict[str, Any]:
    """DuckDuckGo 텍스트 검색을 호출해 정규화된 검색 결과 목록을 반환한다."""
    cleaned = query.strip()
    if not cleaned:
        return {"query": query, "results": [], "error": "Empty query"}

    try:
        from duckduckgo_search import DDGS
    except ImportError:
        try:
            from ddgs import DDGS  # type: ignore
        except ImportError as exc:
            return {
                "query": cleaned,
                "results": [],
                "error": f"DuckDuckGo search library not installed: {exc}",
            }

    try:
        results: List[Dict[str, str]] = []
        with DDGS(timeout=10) as ddgs:
            raw_items = ddgs.text(cleaned, region="kr-kr", safesearch="moderate", max_results=max_results)
            for item in raw_items or []:
                results.append(
                    {
                        "title": str(item.get("title", "")).strip(),
                        "url": str(item.get("href", item.get("url", ""))).strip(),
                        "snippet": str(item.get("body", item.get("snippet", ""))).strip(),
                    }
                )
        return {"query": cleaned, "results": results}
    except Exception as exc:
        return {"query": cleaned, "results": [], "error": str(exc)}
