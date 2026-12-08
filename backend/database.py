import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("COLORAWN_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_DB_PATH = DATA_DIR / "colorawn.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class ColorRecord(Base):
    __tablename__ = "colors"

    id = Column(Integer, primary_key=True, index=True)
    name_kr = Column(String(100), nullable=False, index=True)
    name_en = Column(String(100), nullable=False, default="")
    hex = Column(String(7), nullable=False, unique=True, index=True)
    r = Column(Integer, nullable=False)
    g = Column(Integer, nullable=False)
    b = Column(Integer, nullable=False)
    tone = Column(String(50), nullable=False, index=True)
    category = Column(String(50), nullable=False, default="")
    cluster_id = Column(Integer, nullable=True, index=True)


class Palette(Base):
    __tablename__ = "palettes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(80), nullable=False, default="default", index=True)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    colors = relationship(
        "PaletteColor",
        back_populates="palette",
        cascade="all, delete-orphan",
        order_by="PaletteColor.created_at.desc()",
    )


class PaletteColor(Base):
    __tablename__ = "palette_colors"

    id = Column(Integer, primary_key=True, index=True)
    palette_id = Column(Integer, ForeignKey("palettes.id", ondelete="CASCADE"), nullable=False, index=True)
    hex = Column(String(7), nullable=False)
    r = Column(Integer, nullable=False)
    g = Column(Integer, nullable=False)
    b = Column(Integer, nullable=False)
    name_kr = Column(String(100), nullable=False, default="")
    tone = Column(String(50), nullable=False, default="")
    saturation = Column(Float, nullable=False, default=0.0)
    note = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    palette = relationship("Palette", back_populates="colors")


class AnalysisHistory(Base):
    __tablename__ = "analysis_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(80), nullable=False, default="default", index=True)
    hex = Column(String(7), nullable=False)
    r = Column(Integer, nullable=False)
    g = Column(Integer, nullable=False)
    b = Column(Integer, nullable=False)
    tone = Column(String(50), nullable=False)
    saturation = Column(Float, nullable=False)
    cluster_id = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db_and_seed() -> None:
    """SQLite 테이블을 생성하고 초기 시드 데이터(color_data.csv)가 비어 있으면 적재한다."""
    Base.metadata.create_all(bind=engine)
    seed_candidates = [
        BASE_DIR / "seed" / "color_data.csv",
        BASE_DIR / "data" / "color_data.csv",
    ]
    csv_path = next((p for p in seed_candidates if p.exists()), None)

    db = SessionLocal()
    try:
        existing_count = db.query(ColorRecord).count()
        if existing_count == 0 and csv_path is not None:
            df = pd.read_csv(csv_path)
            records = []
            for _, row in df.iterrows():
                hex_val = str(row["HEX"]).strip().upper()
                if not hex_val.startswith("#"):
                    hex_val = f"#{hex_val}"
                records.append(
                    ColorRecord(
                        name_kr=str(row["name_kr"]).strip(),
                        name_en=str(row.get("name_en", "")).strip(),
                        hex=hex_val,
                        r=int(row["R"]),
                        g=int(row["G"]),
                        b=int(row["B"]),
                        tone=str(row["tone"]).strip(),
                        category=str(row.get("category", "")).strip(),
                    )
                )
            db.add_all(records)
            db.commit()

        # 최초 사용자를 위한 기본 작업 팔레트 자동 생성
        if db.query(Palette).filter(Palette.user_id == "default").count() == 0:
            starter = Palette(
                user_id="default",
                name="기본 작업 팔레트",
                description="추출하거나 추천받은 색상을 저장하는 기본 팔레트입니다.",
            )
            db.add(starter)
            db.commit()
    finally:
        db.close()
