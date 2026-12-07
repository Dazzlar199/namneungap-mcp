# 남는값 MCP 서버 (Streamable HTTP, 인증 없음). 엔드포인트: http://<host>:8000/mcp , 상태: /health
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY namneungap ./namneungap

RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000
CMD ["python", "-m", "namneungap.server"]
