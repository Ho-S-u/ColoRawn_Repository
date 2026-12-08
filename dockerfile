# ==============================================================================
# 1단계 (Builder Stage): React + TypeScript 프론트엔드 정적 파일 빌드
# ==============================================================================
# 가벼운 Alpine 기반 Node.js 20 이미지를 빌드 전용 스테이지(frontend-builder)로 사용
FROM node:20-alpine AS frontend-builder

# 프론트엔드 빌드를 수행할 컨테이너 내부 작업 디렉터리 설정
WORKDIR /frontend

# 의존성 캐시 효율을 높이기 위해 package.json과 package-lock.json을 먼저 복사 후 설치
COPY frontend/package*.json ./
RUN npm ci

# 프론트엔드 전체 소스를 복사한 뒤 TypeScript 검사 및 Vite 프로덕션 번들(/frontend/dist) 생성
COPY frontend/ ./
RUN npm run build

# ==============================================================================
# 2단계 (Runtime Stage): FastAPI 백엔드 + 빌드된 React 정적 웹 통합 실행
# ==============================================================================
# 최종 실행 이미지로 경량 Python 3.11-slim 이미지 사용 (빌드 단계의 Node 도구는 제외됨)
FROM python:3.11-slim

# 이미지 메타데이터(관리자 및 서비스 설명) 지정
LABEL maintainer="colorawn@example.com" \
      description="ColoRawn: FastAPI(백엔드) + React/TS(프론트엔드) + Gemini AI 색상 분석 서비스"

# 파이썬 환경 변수 설정:
# - PYTHONDONTWRITEBYTECODE=1 : __pycache__(.pyc) 파일 생성을 생략해 이미지/컨테이너 경량화
# - PYTHONUNBUFFERED=1        : stdout/stderr 로그를 버퍼링 없이 즉시 출력
# - COLORAWN_DATA_DIR=/app/data : SQLite DB(colorawn.db)가 저장될 영속 디렉터리 지정
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    COLORAWN_DATA_DIR=/app/data

# 백엔드 애플리케이션이 실행될 작업 디렉터리 설정
WORKDIR /app

# Python 의존성 목록을 먼저 복사하고 설치해 소스 수정 시 패키지 재설치를 방지(레이어 캐싱)
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# FastAPI 백엔드 소스, 시드 CSV(backend/seed/), RAG 지식 문서(backend/knowledge/) 복사
COPY backend/ ./

# 1단계 빌드 스테이지에서 생성된 React 정적 번들을 FastAPI 서빙 경로(/app/static)로 복사
COPY --from=frontend-builder /frontend/dist ./static

# 호스트 볼륨이 마운트될 SQLite 데이터 저장 디렉터리 생성
RUN mkdir -p /app/data

# 컨테이너 내부 FastAPI 서버 수신 포트 명시
EXPOSE 80

# 컨테이너 시작 시 Uvicorn ASGI 서버로 FastAPI 애플리케이션 실행
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "80"]
