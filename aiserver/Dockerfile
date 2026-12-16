# SOFI AI 서버 이미지 (x86·ARM 모두 가능: Oracle Ampere A1도 그대로 빌드됨)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SOFI_DATA_DIR=/data

# pyzbar가 쓰는 zbar 라이브러리
RUN apt-get update \
    && apt-get install -y --no-install-recommends libzbar0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./
COPY demo ./demo

# root가 아닌 계정으로 실행
RUN useradd --create-home --uid 1000 sofi && mkdir -p /data && chown sofi:sofi /data
USER sofi

EXPOSE 5501
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5501/health', timeout=3)"

# Flask 개발 서버 대신 waitress(운영용 WSGI 서버)로 실행
CMD ["waitress-serve", "--listen=0.0.0.0:5501", "--threads=4", "--call", "app:create_app"]
