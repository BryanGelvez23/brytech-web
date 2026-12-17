FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 APP_ENV=production
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 tienda
COPY . .
RUN chmod -R a+rX /app && mkdir -p assets/uploads && chown tienda:tienda assets/uploads
USER tienda
EXPOSE 8000
CMD ["sh","-ec","alembic upgrade head && python -m backend.cli seed && exec uvicorn backend.main:app --host 0.0.0.0 --port 8000 --no-access-log --proxy-headers"]
