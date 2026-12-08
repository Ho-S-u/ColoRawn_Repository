"""
ColoRawn 색상 분석 엔진
Guide/ColoRawn_BaseCode.R 로직의 Python 이전 모듈:
- RGB 정규화 (0~1 Min-Max)
- K-means 군집 분석 (k=5, seed=123), betweenss/totss 군집 품질, PCA 2D 투영
- KNN 색상 톤 분류 (k=5)
- HSV 변환 및 채도(Saturation) 계산
- 유클리디안 거리 기반 유사 색상 Top 5 추천
- Python Pillow 기반 서버 이미지 처리 및 대표 색상 추출
"""

from __future__ import annotations

import colorsys
import io
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.neighbors import KNeighborsClassifier
from sqlalchemy.orm import Session

from database import ColorRecord


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{int(r):02X}{int(g):02X}{int(b):02X}"


def hex_to_rgb(hex_code: str) -> Tuple[int, int, int]:
    cleaned = hex_code.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Invalid HEX code: {hex_code}")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def compute_hsv_and_saturation(r: int, g: int, b: int) -> Tuple[Dict[str, float], float]:
    """
    ColoRawn_BaseCode.R [14번] HSV 채도 계산 수식을 그대로 재현하고
    전체 HSV(H: 색상각, S: 채도, V: 명도) 값을 함께 반환한다.
    """
    r_n = r / 255.0
    g_n = g / 255.0
    b_n = b / 255.0

    max_rgb = max(r_n, g_n, b_n)
    min_rgb = min(r_n, g_n, b_n)
    saturation = 0.0 if max_rgb == 0 else (max_rgb - min_rgb) / max_rgb

    h, s, v = colorsys.rgb_to_hsv(r_n, g_n, b_n)
    hsv = {
        "h": round(h * 360.0, 1),
        "s": round(s * 100.0, 1),
        "v": round(v * 100.0, 1),
    }
    return hsv, round(saturation, 3)


def min_max_normalize(matrix: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """R의 `nor <- function(x) { (x - min(x)) / (max(x) - min(x)) }` 함수를 열 단위로 재현한다."""
    mins = matrix.min(axis=0)
    maxs = matrix.max(axis=0)
    ranges = np.where((maxs - mins) == 0, 1.0, (maxs - mins))
    return (matrix - mins) / ranges, mins, ranges


class ColorAnalyzerEngine:
    """SQLite 색상 데이터셋을 학습해 ColoRawn_BaseCode.R 분석을 수행하는 인메모리 ML 엔진."""

    def __init__(self) -> None:
        self.records: List[Dict[str, Any]] = []
        self.rgb_matrix: Optional[np.ndarray] = None
        self.rgb_norm: Optional[np.ndarray] = None
        self.norm_mins: Optional[np.ndarray] = None
        self.norm_ranges: Optional[np.ndarray] = None
        self.kmeans: Optional[KMeans] = None
        self.cluster_quality: float = 0.0
        self.knn: Optional[KNeighborsClassifier] = None
        self.pca: Optional[PCA] = None
        self.pca_coords: Optional[np.ndarray] = None
        self.centroids_2d: List[Dict[str, Any]] = []

    def fit_from_db(self, db: Session) -> None:
        rows = db.query(ColorRecord).order_by(ColorRecord.id.asc()).all()
        if not rows:
            return

        rgb_list = [[row.r, row.g, row.b] for row in rows]
        tones = [row.tone for row in rows]

        rgb_matrix = np.array(rgb_list, dtype=np.float64)
        rgb_norm, mins, ranges = min_max_normalize(rgb_matrix)

        n_clusters = min(5, len(rows))
        kmeans = KMeans(n_clusters=n_clusters, random_state=123, n_init=10)
        cluster_labels = kmeans.fit_predict(rgb_norm)

        # R 코드 대응: quality <- km$betweenss / km$totss
        totss = float(np.sum((rgb_norm - rgb_norm.mean(axis=0)) ** 2))
        withinss = float(kmeans.inertia_)
        betweenss = max(0.0, totss - withinss)
        quality = (betweenss / totss) if totss > 0 else 0.0

        # KNN 분류기: R의 knn(train, test, cl, k=5) 대응
        n_neighbors = min(5, len(rows))
        knn = KNeighborsClassifier(n_neighbors=n_neighbors)
        knn.fit(rgb_matrix, tones)

        # 군집 분포 확인용 2D PCA 좌표 투영 (R clusplot 대응)
        pca = PCA(n_components=2, random_state=123)
        pca_coords = pca.fit_transform(rgb_norm)
        centroid_coords = pca.transform(kmeans.cluster_centers_)

        # 색상 DB 필터링 조회를 위해 군집 ID를 SQLite에 반영
        dirty = False
        records: List[Dict[str, Any]] = []
        for idx, row in enumerate(rows):
            cluster_id = int(cluster_labels[idx]) + 1  # R 군집 번호(1~5)와 동일하게 1부터 시작
            if row.cluster_id != cluster_id:
                row.cluster_id = cluster_id
                dirty = True
            _, sat = compute_hsv_and_saturation(row.r, row.g, row.b)
            records.append(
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
                    "cluster_id": cluster_id,
                    "saturation": sat,
                    "pc1": round(float(pca_coords[idx, 0]), 4),
                    "pc2": round(float(pca_coords[idx, 1]), 4),
                }
            )
        if dirty:
            db.commit()

        centroids_2d: List[Dict[str, Any]] = []
        for c_idx in range(n_clusters):
            cid = c_idx + 1
            cluster_tones = [rec["tone"] for rec in records if rec["cluster_id"] == cid]
            dominant_tone = Counter(cluster_tones).most_common(1)[0][0] if cluster_tones else ""
            centroids_2d.append(
                {
                    "cluster_id": cid,
                    "pc1": round(float(centroid_coords[c_idx, 0]), 4),
                    "pc2": round(float(centroid_coords[c_idx, 1]), 4),
                    "dominant_tone": dominant_tone,
                    "count": len(cluster_tones),
                }
            )

        self.records = records
        self.rgb_matrix = rgb_matrix
        self.rgb_norm = rgb_norm
        self.norm_mins = mins
        self.norm_ranges = ranges
        self.kmeans = kmeans
        self.cluster_quality = quality
        self.knn = knn
        self.pca = pca
        self.pca_coords = pca_coords
        self.centroids_2d = centroids_2d

    def _ensure_fitted(self, db: Session) -> None:
        if self.rgb_matrix is None or self.knn is None or self.kmeans is None:
            self.fit_from_db(db)
        if self.rgb_matrix is None:
            raise RuntimeError("Color database is empty; cannot run analysis.")

    def analyze(self, db: Session, r: int, g: int, b: int) -> Dict[str, Any]:
        self._ensure_fitted(db)

        hex_code = rgb_to_hex(r, g, b)
        hsv, saturation = compute_hsv_and_saturation(r, g, b)

        query_raw = np.array([[r, g, b]], dtype=np.float64)
        query_norm = (query_raw - self.norm_mins) / self.norm_ranges

        # KNN 톤 예측 및 이웃 클래스별 확률 계산
        pred_tone = str(self.knn.predict(query_raw)[0])
        proba_values = self.knn.predict_proba(query_raw)[0]
        tone_probs = {
            str(cls): round(float(prob), 3)
            for cls, prob in zip(self.knn.classes_, proba_values)
            if prob > 0
        }

        # K-means 군집 할당 및 2D PCA 좌표 계산
        cluster_id = int(self.kmeans.predict(query_norm)[0]) + 1
        query_pca = self.pca.transform(query_norm)[0]

        # 유클리디안 거리 기반 유사 색상 Top 5 추출 (ColoRawn_BaseCode.R [15번] 대응)
        distances = np.sqrt(np.sum((self.rgb_matrix - query_raw) ** 2, axis=1))
        top_indices = np.argsort(distances)[:5]

        recommended = []
        for idx in top_indices:
            rec = self.records[int(idx)]
            recommended.append(
                {
                    "id": rec["id"],
                    "name_kr": rec["name_kr"],
                    "name_en": rec["name_en"],
                    "hex": rec["hex"],
                    "r": rec["r"],
                    "g": rec["g"],
                    "b": rec["b"],
                    "tone": rec["tone"],
                    "category": rec["category"],
                    "cluster_id": rec["cluster_id"],
                    "saturation": rec["saturation"],
                    "distance": round(float(distances[int(idx)]), 2),
                }
            )

        return {
            "rgb": {"r": int(r), "g": int(g), "b": int(b)},
            "hex": hex_code,
            "hsv": hsv,
            "saturation": saturation,
            "tone": pred_tone,
            "tone_probabilities": tone_probs,
            "cluster_id": cluster_id,
            "cluster_quality": round(self.cluster_quality, 4),
            "cluster_quality_label": f"{round(self.cluster_quality * 100, 1)}%",
            "query_pca": {
                "pc1": round(float(query_pca[0]), 4),
                "pc2": round(float(query_pca[1]), 4),
            },
            "recommended_colors": recommended,
            "cluster_points": [
                {
                    "id": rec["id"],
                    "name_kr": rec["name_kr"],
                    "hex": rec["hex"],
                    "tone": rec["tone"],
                    "cluster_id": rec["cluster_id"],
                    "pc1": rec["pc1"],
                    "pc2": rec["pc2"],
                }
                for rec in self.records
            ],
            "cluster_centroids": self.centroids_2d,
        }

    def recommend_with_preference(
        self,
        db: Session,
        r: int,
        g: int,
        b: int,
        preference: str = "",
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        선호 분위기(따뜻한, 차가운, 밝은, 어두운, 파스텔, 비비드 등)를 반영해
        유사 색상을 추천한다. Gemini Function Calling 자연어 요청 처리에 사용된다.
        """
        self._ensure_fitted(db)
        pref = preference.lower().strip()

        target_r, target_g, target_b = float(r), float(g), float(b)
        if any(k in pref for k in ["warm", "따뜻", "웜", "포근"]):
            target_r = min(255.0, target_r + 28.0)
            target_g = min(255.0, target_g + 8.0)
            target_b = max(0.0, target_b - 28.0)
        elif any(k in pref for k in ["cool", "차가", "쿨", "시원"]):
            target_r = max(0.0, target_r - 26.0)
            target_g = min(255.0, target_g + 6.0)
            target_b = min(255.0, target_b + 30.0)
        elif any(k in pref for k in ["bright", "light", "밝", "화사", "파스텔", "연하"]):
            target_r = min(255.0, target_r + 35.0)
            target_g = min(255.0, target_g + 35.0)
            target_b = min(255.0, target_b + 35.0)
        elif any(k in pref for k in ["dark", "deep", "어둡", "딥", "진하", "차분"]):
            target_r = max(0.0, target_r - 35.0)
            target_g = max(0.0, target_g - 35.0)
            target_b = max(0.0, target_b - 35.0)

        target = np.array([[target_r, target_g, target_b]], dtype=np.float64)
        distances = np.sqrt(np.sum((self.rgb_matrix - target) ** 2, axis=1))

        # 사용자가 특정 톤을 명시한 경우 해당 톤 후보 우선 필터링
        candidate_indices = list(range(len(self.records)))
        if "파스텔" in pref or "pastel" in pref:
            filtered = [i for i in candidate_indices if self.records[i]["tone"] == "파스텔"]
            if filtered:
                candidate_indices = filtered
        elif "비비드" in pref or "vivid" in pref or "선명" in pref:
            filtered = [i for i in candidate_indices if self.records[i]["tone"] == "비비드"]
            if filtered:
                candidate_indices = filtered
        elif "뮤트" in pref or "muted" in pref or "차분" in pref:
            filtered = [i for i in candidate_indices if self.records[i]["tone"] == "뮤트"]
            if filtered:
                candidate_indices = filtered
        elif "딥" in pref or "deep" in pref:
            filtered = [i for i in candidate_indices if self.records[i]["tone"] == "딥"]
            if filtered:
                candidate_indices = filtered

        # 따뜻함/차가움을 요청한 경우 기준 색보다 해당 방향성이 강한 후보 우선 선별
        if any(k in pref for k in ["warm", "따뜻", "웜"]):
            warmer = [
                i for i in candidate_indices
                if (self.records[i]["r"] - self.records[i]["b"]) >= (r - b)
            ]
            if len(warmer) >= limit:
                candidate_indices = warmer
        elif any(k in pref for k in ["cool", "차가", "쿨", "시원"]):
            cooler = [
                i for i in candidate_indices
                if (self.records[i]["b"] - self.records[i]["r"]) >= (b - r)
            ]
            if len(cooler) >= limit:
                candidate_indices = cooler

        candidate_indices.sort(key=lambda idx: float(distances[idx]))
        selected = candidate_indices[:limit]

        results = []
        for idx in selected:
            rec = self.records[idx]
            results.append(
                {
                    "id": rec["id"],
                    "name_kr": rec["name_kr"],
                    "name_en": rec["name_en"],
                    "hex": rec["hex"],
                    "r": rec["r"],
                    "g": rec["g"],
                    "b": rec["b"],
                    "tone": rec["tone"],
                    "category": rec["category"],
                    "saturation": rec["saturation"],
                    "distance": round(float(distances[idx]), 2),
                }
            )
        return results

    def process_image_with_pillow(
        self,
        db: Session,
        image_bytes: bytes,
        sample_x: Optional[int] = None,
        sample_y: Optional[int] = None,
        n_colors: int = 5,
    ) -> Dict[str, Any]:
        """
        Python Pillow를 이용한 서버 측 이미지 처리:
        - 이미지 해상도(가로/세로) 및 포맷 확인
        - 지정 좌표(sample_x, sample_y) 픽셀 RGB/HEX 샘플링 (선택)
        - 축소 이미지 픽셀에 K-means를 적용해 대표 색상 추출
        """
        self._ensure_fitted(db)

        with Image.open(io.BytesIO(image_bytes)) as img:
            img_format = img.format or "UNKNOWN"
            rgb_img = img.convert("RGB")
            width, height = rgb_img.size

            sampled_pixel = None
            if sample_x is not None and sample_y is not None:
                clamped_x = max(0, min(width - 1, sample_x))
                clamped_y = max(0, min(height - 1, sample_y))
                pr, pg, pb = rgb_img.getpixel((clamped_x, clamped_y))
                sampled_pixel = {
                    "x": clamped_x,
                    "y": clamped_y,
                    "r": int(pr),
                    "g": int(pg),
                    "b": int(pb),
                    "hex": rgb_to_hex(pr, pg, pb),
                }

            # 빠른 대표 색상 군집 추출을 위해 썸네일 크기로 다운샘플링
            thumb = rgb_img.copy()
            thumb.thumbnail((140, 140))
            pixels = np.array(thumb, dtype=np.float64).reshape(-1, 3)

            unique_pixels = np.unique(pixels, axis=0)
            actual_k = min(n_colors, len(unique_pixels))
            if actual_k <= 0:
                dominant_colors = []
            elif actual_k == 1:
                pr, pg, pb = [int(round(v)) for v in unique_pixels[0]]
                _, sat = compute_hsv_and_saturation(pr, pg, pb)
                tone = str(self.knn.predict(np.array([[pr, pg, pb]], dtype=np.float64))[0])
                dominant_colors = [
                    {
                        "hex": rgb_to_hex(pr, pg, pb),
                        "r": pr,
                        "g": pg,
                        "b": pb,
                        "ratio": 1.0,
                        "tone": tone,
                        "saturation": sat,
                    }
                ]
            else:
                km = KMeans(n_clusters=actual_k, random_state=123, n_init=5)
                labels = km.fit_predict(pixels)
                counts = Counter(labels)
                total = float(len(labels))
                dominant_colors = []
                for label_idx, count in counts.most_common():
                    center = km.cluster_centers_[label_idx]
                    cr, cg, cb = [max(0, min(255, int(round(v)))) for v in center]
                    _, sat = compute_hsv_and_saturation(cr, cg, cb)
                    tone = str(self.knn.predict(np.array([[cr, cg, cb]], dtype=np.float64))[0])
                    dominant_colors.append(
                        {
                            "hex": rgb_to_hex(cr, cg, cb),
                            "r": cr,
                            "g": cg,
                            "b": cb,
                            "ratio": round(count / total, 3),
                            "tone": tone,
                            "saturation": sat,
                        }
                    )

        return {
            "width": width,
            "height": height,
            "format": img_format,
            "sampled_pixel": sampled_pixel,
            "dominant_colors": dominant_colors,
        }


analyzer_engine = ColorAnalyzerEngine()
