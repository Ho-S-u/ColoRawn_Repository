"""
ColoRawn FastAPI 백엔드 서버
- R 기반 Python 색상 분석 엔진 (K-means, KNN, 유클리디안 유사 색상 Top 5, HSV 채도)
- Pillow 기반 서버 측 이미지 처리 및 대표 색상 추출
- SQLite 색상 DB 및 사용자별 팔레트 관리
- Gemini AI (Function Calling) + RAG 색채 지식 검색 + DuckDuckGo 웹 검색 연동
- Docker 프로덕션 환경에서 React SPA 정적 파일 서빙
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from ai_service import DEFAULT_GEMINI_MODEL, run_ai_chat
from color_analyzer import (
    analyzer_engine,
    compute_hsv_and_saturation,
    hex_to_rgb,
    rgb_to_hex,
)
from database import (
    AnalysisHistory,
    ColorRecord,
    Palette,
    PaletteColor,
    SessionLocal,
    get_db,
    init_db_and_seed,
)
from rag_engine import rag_engine
from schemas import (
    AiChatRequest,
    AiChatResponse,
    ColorAnalysisResponse,
    ColorAnalyzeRequest,
    ImageProcessResponse,
    PaletteColorCreateRequest,
    PaletteColorOut,
    PaletteCreateRequest,
    PaletteOut,
)
from web_search import search_duckduckgo

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_CANDIDATES = [
    BASE_DIR / "static",
    BASE_DIR.parent / "frontend" / "dist",
]


def _resolve_static_dir() -> Optional[Path]:
    for candidate in STATIC_CANDIDATES:
        if candidate.exists() and (candidate / "index.html").exists():
            return candidate
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db_and_seed()
    db = SessionLocal()
    try:
        analyzer_engine.fit_from_db(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="ColoRawn API",
    description="AI 기반 색상 추출·분석 및 팔레트 관리 웹 서비스",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _resolve_user_id(x_user_id: Optional[str]) -> str:
    cleaned = (x_user_id or "default").strip()
    return cleaned[:80] if cleaned else "default"


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)):
    color_count = db.query(ColorRecord).count()
    return {
        "status": "ok",
        "service": "ColoRawn",
        "color_db_count": color_count,
        "rag_chunks": len(rag_engine.chunks),
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "gemini_model": DEFAULT_GEMINI_MODEL,
        "cluster_quality": round(analyzer_engine.cluster_quality, 4),
    }


@app.post("/api/analyze", response_model=ColorAnalysisResponse)
def analyze_color(
    payload: ColorAnalyzeRequest,
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(default="default"),
):
    if payload.hex:
        r, g, b = hex_to_rgb(payload.hex)
    elif payload.r is not None and payload.g is not None and payload.b is not None:
        r, g, b = payload.r, payload.g, payload.b
    else:
        raise HTTPException(status_code=400, detail="RGB (r, g, b) 또는 hex 값을 입력해 주세요.")

    result = analyzer_engine.analyze(db, r, g, b)

    if payload.save_history:
        user_id = _resolve_user_id(x_user_id)
        history_entry = AnalysisHistory(
            user_id=user_id,
            hex=result["hex"],
            r=r,
            g=g,
            b=b,
            tone=result["tone"],
            saturation=result["saturation"],
            cluster_id=result["cluster_id"],
        )
        db.add(history_entry)
        db.commit()

    return result


@app.post("/api/image/process", response_model=ImageProcessResponse)
async def process_uploaded_image(
    file: UploadFile = File(...),
    sample_x: Optional[int] = Form(default=None),
    sample_y: Optional[int] = Form(default=None),
    n_colors: int = Form(default=5),
    db: Session = Depends(get_db),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="업로드된 이미지 파일이 비어 있습니다.")

    try:
        safe_n = max(1, min(8, n_colors))
        return analyzer_engine.process_image_with_pillow(
            db=db,
            image_bytes=content,
            sample_x=sample_x,
            sample_y=sample_y,
            n_colors=safe_n,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"이미지 처리 실패: {exc}")


@app.get("/api/colors")
def list_colors(
    tone: Optional[str] = Query(default=None),
    cluster_id: Optional[int] = Query(default=None),
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(ColorRecord)
    if tone:
        query = query.filter(ColorRecord.tone == tone)
    if cluster_id is not None:
        query = query.filter(ColorRecord.cluster_id == cluster_id)
    if q and q.strip():
        kw = f"%{q.strip()}%"
        query = query.filter(
            (ColorRecord.name_kr.ilike(kw))
            | (ColorRecord.name_en.ilike(kw))
            | (ColorRecord.hex.ilike(kw))
            | (ColorRecord.category.ilike(kw))
        )
    rows = query.order_by(ColorRecord.id.asc()).all()
    items = []
    for row in rows:
        hsv, sat = compute_hsv_and_saturation(row.r, row.g, row.b)
        items.append(
            {
                "id": row.id,
                "name_kr": row.name_kr,
                "name_en": row.name_en,
                "hex": row.hex,
                "r": row.r,
                "g": row.g,
                "b": row.b,
                "tone": row.tone,
                "category": row.category,
                "cluster_id": row.cluster_id,
                "saturation": sat,
                "hsv": hsv,
            }
        )
    return {"count": len(items), "colors": items}


@app.get("/api/history")
def list_analysis_history(
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(default="default"),
):
    user_id = _resolve_user_id(x_user_id)
    rows = (
        db.query(AnalysisHistory)
        .filter(AnalysisHistory.user_id == user_id)
        .order_by(AnalysisHistory.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "user_id": user_id,
        "history": [
            {
                "id": row.id,
                "hex": row.hex,
                "r": row.r,
                "g": row.g,
                "b": row.b,
                "tone": row.tone,
                "saturation": row.saturation,
                "cluster_id": row.cluster_id,
                "created_at": row.created_at,
            }
            for row in rows
        ],
    }


@app.get("/api/palettes", response_model=List[PaletteOut])
def list_palettes(
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(default="default"),
):
    user_id = _resolve_user_id(x_user_id)
    palettes = (
        db.query(Palette)
        .filter(Palette.user_id == user_id)
        .order_by(Palette.created_at.desc())
        .all()
    )
    return palettes


@app.post("/api/palettes", response_model=PaletteOut, status_code=201)
def create_palette(
    payload: PaletteCreateRequest,
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(default="default"),
):
    user_id = _resolve_user_id(x_user_id)
    palette = Palette(
        user_id=user_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
    )
    db.add(palette)
    db.commit()
    db.refresh(palette)
    return palette


@app.delete("/api/palettes/{palette_id}")
def delete_palette(
    palette_id: int,
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(default="default"),
):
    user_id = _resolve_user_id(x_user_id)
    palette = (
        db.query(Palette)
        .filter(Palette.id == palette_id, Palette.user_id == user_id)
        .first()
    )
    if not palette:
        raise HTTPException(status_code=404, detail="팔레트를 찾을 수 없습니다.")
    db.delete(palette)
    db.commit()
    return {"deleted": True, "palette_id": palette_id}


@app.post("/api/palettes/{palette_id}/colors", response_model=PaletteColorOut, status_code=201)
def add_color_to_palette(
    palette_id: int,
    payload: PaletteColorCreateRequest,
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(default="default"),
):
    user_id = _resolve_user_id(x_user_id)
    palette = (
        db.query(Palette)
        .filter(Palette.id == palette_id, Palette.user_id == user_id)
        .first()
    )
    if not palette:
        raise HTTPException(status_code=404, detail="팔레트를 찾을 수 없습니다.")

    try:
        r, g, b = hex_to_rgb(payload.hex)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    norm_hex = rgb_to_hex(r, g, b)
    r_val = payload.r if payload.r is not None else r
    g_val = payload.g if payload.g is not None else g
    b_val = payload.b if payload.b is not None else b

    tone = payload.tone.strip()
    saturation = payload.saturation
    if not tone or saturation is None:
        analysis = analyzer_engine.analyze(db, r_val, g_val, b_val)
        tone = tone or analysis["tone"]
        saturation = saturation if saturation is not None else analysis["saturation"]

    name_kr = payload.name_kr.strip()
    if not name_kr:
        db_match = db.query(ColorRecord).filter(ColorRecord.hex == norm_hex).first()
        name_kr = db_match.name_kr if db_match else norm_hex

    item = PaletteColor(
        palette_id=palette.id,
        hex=norm_hex,
        r=r_val,
        g=g_val,
        b=b_val,
        name_kr=name_kr,
        tone=tone,
        saturation=float(saturation),
        note=payload.note.strip(),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@app.delete("/api/palettes/{palette_id}/colors/{color_id}")
def remove_color_from_palette(
    palette_id: int,
    color_id: int,
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(default="default"),
):
    user_id = _resolve_user_id(x_user_id)
    palette = (
        db.query(Palette)
        .filter(Palette.id == palette_id, Palette.user_id == user_id)
        .first()
    )
    if not palette:
        raise HTTPException(status_code=404, detail="팔레트를 찾을 수 없습니다.")

    item = (
        db.query(PaletteColor)
        .filter(PaletteColor.id == color_id, PaletteColor.palette_id == palette_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="팔레트 내 색상을 찾을 수 없습니다.")

    db.delete(item)
    db.commit()
    return {"deleted": True, "color_id": color_id}


@app.post("/api/ai/chat", response_model=AiChatResponse)
def ai_chat(
    payload: AiChatRequest,
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(default="default"),
    x_gemini_api_key: Optional[str] = Header(default=None),
):
    user_id = _resolve_user_id(x_user_id)
    return run_ai_chat(
        db=db,
        user_id=user_id,
        request=payload,
        api_key_override=x_gemini_api_key,
    )


@app.get("/api/rag/search")
def rag_search(q: str = Query(..., min_length=1), top_k: int = Query(default=3, ge=1, le=8)):
    return {"query": q, "results": rag_engine.search(q, top_k=top_k)}


@app.get("/api/web/search")
def web_search(q: str = Query(..., min_length=1), max_results: int = Query(default=5, ge=1, le=8)):
    return search_duckduckgo(q, max_results=max_results)


# Docker 프로덕션 또는 로컬 빌드 산출물(dist)이 존재할 경우 React SPA 정적 파일 서빙
_static_dir = _resolve_static_dir()
if _static_dir is not None:
    assets_dir = _static_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        target = _static_dir / full_path
        if full_path and target.exists() and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(_static_dir / "index.html"))
