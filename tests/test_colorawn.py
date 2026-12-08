import io
import os
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

# 격리된 테스트 전용 임시 SQLite DB 경로 지정
TEST_DATA_DIR = Path(__file__).resolve().parent / ".test_data"
TEST_DATA_DIR.mkdir(parents=True, exist_ok=True)
os.environ["COLORAWN_DATA_DIR"] = str(TEST_DATA_DIR)
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DATA_DIR / 'test_colorawn.db'}"

from color_analyzer import compute_hsv_and_saturation, hex_to_rgb, rgb_to_hex  # noqa: E402
from main import app  # noqa: E402
from rag_engine import rag_engine  # noqa: E402


def test_csv_hex_rgb_consistency():
    csv_path = BACKEND_DIR / "seed" / "color_data.csv"
    if not csv_path.exists():
        csv_path = BACKEND_DIR / "data" / "color_data.csv"
    df = pd.read_csv(csv_path)
    assert len(df) >= 60
    for _, row in df.iterrows():
        r, g, b = int(row["R"]), int(row["G"]), int(row["B"])
        expected_hex = rgb_to_hex(r, g, b)
        assert str(row["HEX"]).strip().upper() == expected_hex, f"Mismatch on {row['name_kr']}"


def test_hsv_saturation_matches_r_formula():
    # 순수 검정(#000000)은 채도 0.0이어야 함
    _, sat_black = compute_hsv_and_saturation(0, 0, 0)
    assert sat_black == 0.0

    # 순수 빨강(#FF0000)은 채도 1.0, 색상각 0.0도여야 함
    hsv_red, sat_red = compute_hsv_and_saturation(255, 0, 0)
    assert sat_red == 1.0
    assert hsv_red["h"] == 0.0

    # 임의 색상(#8B5CF6) 채도 수식 검증
    r, g, b = hex_to_rgb("#8B5CF6")
    _, sat = compute_hsv_and_saturation(r, g, b)
    expected = round((246 / 255 - 92 / 255) / (246 / 255), 3)
    assert sat == expected


def test_rag_retrieval_purple_harmony():
    hits = rag_engine.search("보라색과 잘 어울리는 색상 조합은 무엇일까?", top_k=3)
    assert len(hits) >= 1
    combined = " ".join(h["title"] + " " + h["content"] for h in hits)
    assert "보라" in combined or "배색" in combined


def test_api_end_to_end():
    db_file = TEST_DATA_DIR / "test_colorawn.db"
    if db_file.exists():
        db_file.unlink()

    with TestClient(app) as client:
        # 1. 헬스 체크 및 시드 데이터 적재 확인
        health = client.get("/api/health")
        assert health.status_code == 200
        h_json = health.json()
        assert h_json["status"] == "ok"
        assert h_json["color_db_count"] >= 60

        # 2. 색상 분석 (KNN 톤, K-means 군집, 유클리디안 유사 색상 Top 5)
        res = client.post("/api/analyze", json={"hex": "#8B5CF6"})
        assert res.status_code == 200
        data = res.json()
        assert data["hex"] == "#8B5CF6"
        assert data["rgb"] == {"r": 139, "g": 92, "b": 246}
        assert data["tone"] == "비비드"
        assert 1 <= data["cluster_id"] <= 5
        assert 0.5 < data["cluster_quality"] <= 1.0
        assert len(data["recommended_colors"]) == 5
        assert data["recommended_colors"][0]["hex"] == "#8B5CF6"
        assert data["recommended_colors"][0]["distance"] == 0.0
        assert len(data["cluster_centroids"]) == 5

        # 3. Python Pillow 이미지 업로드 및 대표 색상 추출 검증
        img = Image.new("RGB", (40, 40), color=(255, 107, 74))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        img_res = client.post(
            "/api/image/process",
            files={"file": ("sample.png", buf, "image/png")},
            data={"sample_x": "10", "sample_y": "10", "n_colors": "5"},
        )
        assert img_res.status_code == 200
        img_json = img_res.json()
        assert img_json["width"] == 40
        assert img_json["sampled_pixel"]["hex"] == "#FF6B4A"
        assert img_json["dominant_colors"][0]["hex"] == "#FF6B4A"

        # 4. 사용자별 팔레트 생성·색상 추가·조회·삭제(CRUD) 검증
        p_res = client.post(
            "/api/palettes",
            json={"name": "테스트 팔레트", "description": "단위 테스트"},
            headers={"X-User-Id": "pytest-user"},
        )
        assert p_res.status_code == 201
        palette_id = p_res.json()["id"]

        add_res = client.post(
            f"/api/palettes/{palette_id}/colors",
            json={"hex": "#8B5CF6", "note": "포인트 컬러"},
            headers={"X-User-Id": "pytest-user"},
        )
        assert add_res.status_code == 201
        color_id = add_res.json()["id"]

        list_res = client.get("/api/palettes", headers={"X-User-Id": "pytest-user"})
        assert list_res.status_code == 200
        assert len(list_res.json()[0]["colors"]) == 1

        del_color = client.delete(
            f"/api/palettes/{palette_id}/colors/{color_id}",
            headers={"X-User-Id": "pytest-user"},
        )
        assert del_color.status_code == 200

        # 5. AI 채팅 검증 (GEMINI_API_KEY 미설정 시 로컬 폴백 도구 실행)
        ai_res = client.post(
            "/api/ai/chat",
            json={
                "message": "이 색상과 비슷하면서 조금 더 따뜻한 색상을 추천해 줘.",
                "selected_color": {"hex": "#8B5CF6", "rgb": {"r": 139, "g": 92, "b": 246}},
                "use_rag": True,
                "use_web_search": False,
            },
            headers={"X-User-Id": "pytest-user"},
        )
        assert ai_res.status_code == 200
        ai_json = ai_res.json()
        assert "function_calling" in ai_json["capabilities_used"]
        assert len(ai_json["suggested_colors"]) >= 1
