from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class ColorAnalyzeRequest(BaseModel):
    r: Optional[int] = Field(None, ge=0, le=255)
    g: Optional[int] = Field(None, ge=0, le=255)
    b: Optional[int] = Field(None, ge=0, le=255)
    hex: Optional[str] = Field(None, description="HEX 색상 코드 (예: #8B5CF6)")
    save_history: bool = True

    @field_validator("hex")
    @classmethod
    def validate_hex(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        cleaned = v.strip().lstrip("#")
        if len(cleaned) != 6:
            raise ValueError("HEX code must be 6 hexadecimal characters")
        int(cleaned, 16)
        return f"#{cleaned.upper()}"


class SimilarColorItem(BaseModel):
    id: int
    name_kr: str
    name_en: str = ""
    hex: str
    r: int
    g: int
    b: int
    tone: str
    category: str = ""
    cluster_id: int
    saturation: float
    distance: float


class ClusterPoint(BaseModel):
    id: int
    name_kr: str
    hex: str
    tone: str
    cluster_id: int
    pc1: float
    pc2: float


class ClusterCentroid(BaseModel):
    cluster_id: int
    pc1: float
    pc2: float
    dominant_tone: str
    count: int


class ColorAnalysisResponse(BaseModel):
    rgb: Dict[str, int]
    hex: str
    hsv: Dict[str, float]
    saturation: float
    tone: str
    tone_probabilities: Dict[str, float]
    cluster_id: int
    cluster_quality: float
    cluster_quality_label: str
    query_pca: Dict[str, float]
    recommended_colors: List[SimilarColorItem]
    cluster_points: List[ClusterPoint]
    cluster_centroids: List[ClusterCentroid]


class DominantColorItem(BaseModel):
    hex: str
    r: int
    g: int
    b: int
    ratio: float
    tone: str
    saturation: float


class ImageProcessResponse(BaseModel):
    width: int
    height: int
    format: str
    sampled_pixel: Optional[Dict[str, Any]] = None
    dominant_colors: List[DominantColorItem]


class PaletteCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field("", max_length=500)


class PaletteColorCreateRequest(BaseModel):
    hex: str
    r: Optional[int] = Field(None, ge=0, le=255)
    g: Optional[int] = Field(None, ge=0, le=255)
    b: Optional[int] = Field(None, ge=0, le=255)
    name_kr: str = ""
    tone: str = ""
    saturation: Optional[float] = None
    note: str = ""


class PaletteColorOut(BaseModel):
    id: int
    palette_id: int
    hex: str
    r: int
    g: int
    b: int
    name_kr: str
    tone: str
    saturation: float
    note: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PaletteOut(BaseModel):
    id: int
    user_id: str
    name: str
    description: str
    created_at: datetime
    colors: List[PaletteColorOut] = []

    model_config = {"from_attributes": True}


class AiChatMessage(BaseModel):
    role: str
    content: str


class AiChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    selected_color: Optional[Dict[str, Any]] = None
    history: List[AiChatMessage] = []
    use_web_search: bool = True
    use_rag: bool = True


class ToolTraceItem(BaseModel):
    tool: str
    category: str  # "function_calling" | "rag" | "duckduckgo" 구분
    arguments: Dict[str, Any] = {}
    summary: str = ""


class AiChatResponse(BaseModel):
    reply: str
    mode: str  # "gemini" | "fallback" 실행 모드
    capabilities_used: List[str] = []
    tool_traces: List[ToolTraceItem] = []
    rag_sources: List[Dict[str, Any]] = []
    web_sources: List[Dict[str, Any]] = []
    suggested_colors: List[Dict[str, Any]] = []
