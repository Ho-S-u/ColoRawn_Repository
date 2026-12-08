"""
ColoRawn AI 서비스 모듈
Gemini API(Function Calling), 내부 색채 지식 RAG 검색, DuckDuckGo 외부 웹 검색을 통합한다.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from color_analyzer import (
    analyzer_engine,
    compute_hsv_and_saturation,
    hex_to_rgb,
    rgb_to_hex,
)
from database import ColorRecord, Palette, PaletteColor
from rag_engine import rag_engine
from schemas import AiChatRequest
from web_search import search_duckduckgo

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

SYSTEM_INSTRUCTION = """당신은 'ColoRawn'의 AI 색채 분석 및 디자인 어시스턴트입니다.
사용자의 자연어 요청을 해석하고, 아래 3가지 핵심 도구를 적절히 조합해 한국어로 친절하고 정확하게 답변하세요:

1. Function Calling (백엔드 서비스 기능 실행):
   - 색상 분석이 필요하면 `analyze_color_tool`을 호출하세요.
   - 특정 색상과 비슷하거나 특정 분위기(예: 더 따뜻한, 차가운, 밝은, 파스텔, 딥)의 추천이 필요하면 `recommend_similar_colors_tool`을 호출하세요.
   - 색상 DB 검색이 필요하면 `search_colors_by_tone_tool`을 호출하세요.
   - 사용자가 팔레트 저장이나 조회를 요청하면 `save_color_to_palette_tool` 또는 `list_user_palettes_tool`을 호출하세요.

2. RAG (내부 색채 지식 검색):
   - 색채학 이론, 배색 원리(보색, 유사색, 톤온톤, 60-30-10 등), 특정 색상 계열과의 어울리는 조합, 디자인/일러스트 색상 활용법을 물으면 반드시 `search_color_knowledge_tool`을 먼저 호출해 근거를 확인하고 답변하세요.

3. DuckDuckGo (외부 웹 검색):
   - 최신 디자인 트렌드, 올해/계절 유행 컬러, 브랜드 사례, 외부 참고 자료가 필요하면 `web_search_color_trends_tool`을 호출하세요.

중요 원칙:
- 사용자가 현재 선택 중인 색상이 컨텍스트로 주어졌는데 "이 색상"이라고 말하면 그 선택된 색상의 HEX/RGB를 기준으로 도구를 호출하세요.
- 추천 색상이나 분석 수치는 도구 실행 결과에 기반해 정확히 안내하세요 (HEX 코드, 색상명, 톤, 채도 등).
"""


def _parse_hex_or_default(hex_code: str) -> tuple[int, int, int, str]:
    cleaned = hex_code.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"올바른 6자리 HEX 코드가 아닙니다: {hex_code}")
    r, g, b = hex_to_rgb(cleaned)
    return r, g, b, rgb_to_hex(r, g, b)


def run_ai_chat(
    db: Session,
    user_id: str,
    request: AiChatRequest,
    api_key_override: Optional[str] = None,
) -> Dict[str, Any]:
    tool_traces: List[Dict[str, Any]] = []
    rag_sources: List[Dict[str, Any]] = []
    web_sources: List[Dict[str, Any]] = []
    suggested_colors: List[Dict[str, Any]] = []
    capabilities_used: List[str] = []

    def mark_capability(name: str) -> None:
        if name not in capabilities_used:
            capabilities_used.append(name)

    # --- Gemini Function Calling에 노출할 백엔드 도구 함수 정의 ---

    def analyze_color_tool(hex_code: str) -> Dict[str, Any]:
        """HEX 코드(예: #8B5CF6)를 기준으로 KNN 톤 분류, HSV 채도, 유클리디안 유사 색상 Top 5를 분석한다."""
        try:
            r, g, b, norm_hex = _parse_hex_or_default(hex_code)
            result = analyzer_engine.analyze(db, r, g, b)
            mark_capability("function_calling")
            tool_traces.append(
                {
                    "tool": "analyze_color_tool",
                    "category": "function_calling",
                    "arguments": {"hex_code": norm_hex},
                    "summary": f"{norm_hex} 분석 완료 (톤: {result['tone']}, 채도: {result['saturation']}, 군집 #{result['cluster_id']})",
                }
            )
            for c in result["recommended_colors"][:5]:
                suggested_colors.append(c)
            return {
                "hex": result["hex"],
                "rgb": result["rgb"],
                "hsv": result["hsv"],
                "saturation": result["saturation"],
                "tone": result["tone"],
                "cluster_id": result["cluster_id"],
                "cluster_quality": result["cluster_quality_label"],
                "top_5_similar": [
                    {
                        "name_kr": c["name_kr"],
                        "hex": c["hex"],
                        "tone": c["tone"],
                        "saturation": c["saturation"],
                        "distance": c["distance"],
                    }
                    for c in result["recommended_colors"]
                ],
            }
        except Exception as exc:
            return {"error": str(exc)}

    def recommend_similar_colors_tool(
        hex_code: str,
        preference: str = "",
        limit: int = 5,
    ) -> Dict[str, Any]:
        """ColoRawn DB에서 기준 HEX 색상과 유사하면서 선호 분위기('따뜻한', '차가운', '밝은', '어두운', '파스텔', '비비드', '뮤트', '딥')를 반영한 색상을 추천한다."""
        try:
            r, g, b, norm_hex = _parse_hex_or_default(hex_code)
            safe_limit = max(1, min(10, int(limit)))
            items = analyzer_engine.recommend_with_preference(
                db, r, g, b, preference=preference, limit=safe_limit
            )
            mark_capability("function_calling")
            tool_traces.append(
                {
                    "tool": "recommend_similar_colors_tool",
                    "category": "function_calling",
                    "arguments": {
                        "hex_code": norm_hex,
                        "preference": preference,
                        "limit": safe_limit,
                    },
                    "summary": f"{norm_hex} 기준 '{preference or '기본 유사'}' 색상 {len(items)}개 추천",
                }
            )
            for item in items:
                suggested_colors.append(item)
            return {"base_hex": norm_hex, "preference": preference, "recommendations": items}
        except Exception as exc:
            return {"error": str(exc)}

    def search_colors_by_tone_tool(tone: str = "", keyword: str = "") -> Dict[str, Any]:
        """SQLite 색상 DB에서 톤(비비드, 파스텔, 딥, 뮤트, 모노톤) 또는 키워드(한글/영문 색상명, 계열)로 색상을 검색한다."""
        query = db.query(ColorRecord)
        if tone.strip():
            query = query.filter(ColorRecord.tone.ilike(f"%{tone.strip()}%"))
        if keyword.strip():
            kw = f"%{keyword.strip()}%"
            query = query.filter(
                (ColorRecord.name_kr.ilike(kw))
                | (ColorRecord.name_en.ilike(kw))
                | (ColorRecord.category.ilike(kw))
                | (ColorRecord.hex.ilike(kw))
            )
        rows = query.limit(10).all()
        items = []
        for row in rows:
            _, sat = compute_hsv_and_saturation(row.r, row.g, row.b)
            items.append(
                {
                    "id": row.id,
                    "name_kr": row.name_kr,
                    "hex": row.hex,
                    "r": row.r,
                    "g": row.g,
                    "b": row.b,
                    "tone": row.tone,
                    "category": row.category,
                    "saturation": sat,
                }
            )
        mark_capability("function_calling")
        tool_traces.append(
            {
                "tool": "search_colors_by_tone_tool",
                "category": "function_calling",
                "arguments": {"tone": tone, "keyword": keyword},
                "summary": f"색상 DB 검색 결과 {len(items)}건",
            }
        )
        for item in items[:5]:
            suggested_colors.append(item)
        return {"count": len(items), "colors": items}

    def save_color_to_palette_tool(
        palette_name: str,
        hex_code: str,
        name_kr: str = "",
        note: str = "",
    ) -> Dict[str, Any]:
        """HEX 색상을 사용자의 SQLite 팔레트에 저장한다. 지정한 이름의 팔레트가 없으면 자동으로 생성한다."""
        try:
            r, g, b, norm_hex = _parse_hex_or_default(hex_code)
            p_name = palette_name.strip() or "기본 작업 팔레트"
            palette = (
                db.query(Palette)
                .filter(Palette.user_id == user_id, Palette.name == p_name)
                .first()
            )
            if palette is None:
                palette = Palette(
                    user_id=user_id,
                    name=p_name,
                    description="AI 어시스턴트를 통해 생성된 팔레트",
                )
                db.add(palette)
                db.commit()
                db.refresh(palette)

            analysis = analyzer_engine.analyze(db, r, g, b)
            resolved_name = name_kr.strip()
            if not resolved_name:
                db_match = db.query(ColorRecord).filter(ColorRecord.hex == norm_hex).first()
                resolved_name = db_match.name_kr if db_match else norm_hex

            entry = PaletteColor(
                palette_id=palette.id,
                hex=norm_hex,
                r=r,
                g=g,
                b=b,
                name_kr=resolved_name,
                tone=analysis["tone"],
                saturation=analysis["saturation"],
                note=note.strip(),
            )
            db.add(entry)
            db.commit()
            db.refresh(entry)

            mark_capability("function_calling")
            tool_traces.append(
                {
                    "tool": "save_color_to_palette_tool",
                    "category": "function_calling",
                    "arguments": {
                        "palette_name": p_name,
                        "hex_code": norm_hex,
                        "name_kr": resolved_name,
                    },
                    "summary": f"팔레트 '{p_name}'에 {norm_hex} 저장 완료",
                }
            )
            return {
                "saved": True,
                "palette_id": palette.id,
                "palette_name": palette.name,
                "hex": norm_hex,
                "name_kr": resolved_name,
                "tone": analysis["tone"],
            }
        except Exception as exc:
            return {"saved": False, "error": str(exc)}

    def list_user_palettes_tool() -> Dict[str, Any]:
        """현재 사용자가 보유한 팔레트 목록과 저장된 색상들을 조회한다."""
        palettes = (
            db.query(Palette)
            .filter(Palette.user_id == user_id)
            .order_by(Palette.created_at.desc())
            .all()
        )
        output = [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "colors": [
                    {
                        "hex": c.hex,
                        "name_kr": c.name_kr,
                        "tone": c.tone,
                        "saturation": c.saturation,
                        "note": c.note,
                    }
                    for c in p.colors
                ],
            }
            for p in palettes
        ]
        mark_capability("function_calling")
        tool_traces.append(
            {
                "tool": "list_user_palettes_tool",
                "category": "function_calling",
                "arguments": {"user_id": user_id},
                "summary": f"사용자 팔레트 {len(output)}개 조회",
            }
        )
        return {"user_id": user_id, "palettes": output}

    def search_color_knowledge_tool(query: str) -> Dict[str, Any]:
        """색채 이론, 배색 원리(보색, 유사색, 톤온톤, 60-30-10 등), 색상 심리, UI/일러스트 배색 사례가 담긴 내부 RAG 지식 베이스를 검색한다."""
        hits = rag_engine.search(query, top_k=3)
        mark_capability("rag")
        for h in hits:
            if not any(existing["id"] == h["id"] for existing in rag_sources):
                rag_sources.append(h)
        tool_traces.append(
            {
                "tool": "search_color_knowledge_tool",
                "category": "rag",
                "arguments": {"query": query},
                "summary": f"내부 색채 지식 RAG 문서 {len(hits)}건 검색",
            }
        )
        return {"query": query, "documents": hits}

    def web_search_color_trends_tool(query: str) -> Dict[str, Any]:
        """DuckDuckGo 외부 웹 검색을 통해 최신 컬러 트렌드, 디자인 팔레트, 브랜딩 참고 자료를 탐색한다."""
        res = search_duckduckgo(query, max_results=4)
        mark_capability("duckduckgo")
        for item in res.get("results", []):
            web_sources.append(item)
        tool_traces.append(
            {
                "tool": "web_search_color_trends_tool",
                "category": "duckduckgo",
                "arguments": {"query": query},
                "summary": f"DuckDuckGo 웹 검색 {len(res.get('results', []))}건 수집",
            }
        )
        return res

    # 사용자 토글 설정(RAG / 웹 검색 사용 여부)에 따라 사용 가능한 도구 목록 구성
    tools: List[Any] = [
        analyze_color_tool,
        recommend_similar_colors_tool,
        search_colors_by_tone_tool,
        save_color_to_palette_tool,
        list_user_palettes_tool,
    ]
    if request.use_rag:
        tools.append(search_color_knowledge_tool)
    if request.use_web_search:
        tools.append(web_search_color_trends_tool)

    # 현재 선택된 색상 정보와 최근 대화 이력을 포함한 프롬프트 컨텍스트 구성
    context_lines: List[str] = []
    if request.selected_color:
        sc = request.selected_color
        context_lines.append(
            f"[현재 사용자가 선택한 색상] HEX: {sc.get('hex', '미지정')}, "
            f"RGB: {sc.get('rgb', {})}, "
            f"예측 톤: {sc.get('tone', '미분석')}, "
            f"채도: {sc.get('saturation', '미분석')}"
        )

    if request.history:
        recent = request.history[-6:]
        context_lines.append("[이전 대화 요약]")
        for msg in recent:
            role_label = "사용자" if msg.role == "user" else "AI"
            context_lines.append(f"- {role_label}: {msg.content}")

    user_prompt = "\n".join(context_lines + ["", f"[사용자 질문] {request.message}"]).strip()

    api_key = (api_key_override or "").strip() or os.getenv("GEMINI_API_KEY", "").strip()

    if api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=20_000),
            )
            primary_model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or "gemini-2.5-flash"
            candidate_models = [primary_model]
            if "gemini-2.5-flash" not in candidate_models:
                candidate_models.append("gemini-2.5-flash")

            response = None
            last_exc: Optional[Exception] = None
            for model_name in candidate_models:
                try:
                    config_kwargs: Dict[str, Any] = {
                        "system_instruction": SYSTEM_INSTRUCTION,
                        "tools": tools,
                        "temperature": 0.4,
                    }
                    # 대화형 응답 지연을 줄이기 위해 Flash 모델 Thinking 예산을 0으로 최적화
                    if "2.5-flash" in model_name or "3.5-flash" in model_name:
                        config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)

                    response = client.models.generate_content(
                        model=model_name,
                        contents=user_prompt,
                        config=types.GenerateContentConfig(**config_kwargs),
                    )
                    break
                except Exception as model_exc:
                    last_exc = model_exc
                    continue

            if response is None and last_exc is not None:
                raise last_exc

            reply_text = (response.text or "").strip() if response else ""
            if not reply_text:
                reply_text = "요청하신 색상 작업을 처리했습니다. 아래 실행 결과와 추천 색상을 확인해 주세요."

            return {
                "reply": reply_text,
                "mode": "gemini",
                "capabilities_used": capabilities_used,
                "tool_traces": tool_traces,
                "rag_sources": rag_sources,
                "web_sources": web_sources,
                "suggested_colors": _dedupe_colors(suggested_colors),
            }
        except Exception as exc:
            # Gemini 호출 실패 시 오류 원인을 안내하며 로컬 도구 폴백 응답 제공
            fallback = _run_local_orchestrated_fallback(
                request=request,
                selected_color=request.selected_color,
                analyze_fn=analyze_color_tool,
                recommend_fn=recommend_similar_colors_tool,
                search_rag_fn=search_color_knowledge_tool if request.use_rag else None,
                web_fn=web_search_color_trends_tool if request.use_web_search else None,
                gemini_error=str(exc),
            )
            return {
                "reply": fallback,
                "mode": "fallback",
                "capabilities_used": capabilities_used,
                "tool_traces": tool_traces,
                "rag_sources": rag_sources,
                "web_sources": web_sources,
                "suggested_colors": _dedupe_colors(suggested_colors),
            }

    # GEMINI_API_KEY가 미설정된 경우 로컬 규칙 기반 도구 실행 결과와 키 설정 안내 반환
    fallback = _run_local_orchestrated_fallback(
        request=request,
        selected_color=request.selected_color,
        analyze_fn=analyze_color_tool,
        recommend_fn=recommend_similar_colors_tool,
        search_rag_fn=search_color_knowledge_tool if request.use_rag else None,
        web_fn=web_search_color_trends_tool if request.use_web_search else None,
        gemini_error=None,
    )
    return {
        "reply": fallback,
        "mode": "fallback",
        "capabilities_used": capabilities_used,
        "tool_traces": tool_traces,
        "rag_sources": rag_sources,
        "web_sources": web_sources,
        "suggested_colors": _dedupe_colors(suggested_colors),
    }


def _dedupe_colors(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    unique: List[Dict[str, Any]] = []
    for item in items:
        hx = item.get("hex")
        if hx and hx not in seen:
            seen.add(hx)
            unique.append(item)
    return unique[:8]


def _run_local_orchestrated_fallback(
    request: AiChatRequest,
    selected_color: Optional[Dict[str, Any]],
    analyze_fn,
    recommend_fn,
    search_rag_fn,
    web_fn,
    gemini_error: Optional[str],
) -> str:
    """
    GEMINI_API_KEY가 설정되지 않았거나 호출할 수 없을 때
    Function Calling, RAG, DuckDuckGo 도구를 로컬 규칙으로 직접 실행해 응답을 생성한다.
    """
    msg = request.message
    parts: List[str] = []

    if gemini_error:
        parts.append(f"⚠️ Gemini API 호출 중 오류가 발생해 로컬 분석 엔진 모드로 응답합니다. (`{gemini_error}`)")
    else:
        parts.append(
            "ℹ️ `GEMINI_API_KEY`가 설정되지 않아 **로컬 도구 직접 실행 모드**로 동작했습니다. "
            "`.env` 또는 상단 AI 설정에서 Gemini API 키를 입력하면 자연어 추론 답변이 활성화됩니다."
        )

    hex_code = (selected_color or {}).get("hex")
    if hex_code and any(k in msg for k in ["추천", "비슷", "따뜻", "차가", "밝", "파스텔", "어둡", "분석"]):
        pref = ""
        for kw in ["따뜻", "차가", "쿨", "웜", "밝", "파스텔", "비비드", "뮤트", "딥", "어둡"]:
            if kw in msg:
                pref = kw
                break
        rec = recommend_fn(hex_code=hex_code, preference=pref, limit=5)
        if "recommendations" in rec:
            lines = [
                f"- **{c['name_kr']}** (`{c['hex']}`, {c['tone']}, 채도 {c['saturation']})"
                for c in rec["recommendations"]
            ]
            parts.append(f"\n### 🎨 추천 색상 ({hex_code} 기준)\n" + "\n".join(lines))
    elif hex_code:
        analyze_fn(hex_code=hex_code)

    if search_rag_fn and any(k in msg for k in ["조합", "배색", "이론", "어울리", "보라", "색채", "톤"]):
        rag_res = search_rag_fn(query=msg)
        docs = rag_res.get("documents", [])
        if docs:
            parts.append(f"\n### 📚 내부 색채 지식 (RAG)\n**{docs[0]['title']}**\n{docs[0]['content'][:420]}")

    if web_fn and any(k in msg for k in ["트렌드", "검색", "최신", "웹", "사례", "2025", "2026"]):
        web_res = web_fn(query=msg)
        items = web_res.get("results", [])
        if items:
            lines = [f"- [{it['title']}]({it['url']}): {it['snippet'][:120]}" for it in items[:3]]
            parts.append("\n### 🌐 DuckDuckGo 웹 검색 결과\n" + "\n".join(lines))

    return "\n".join(parts)
