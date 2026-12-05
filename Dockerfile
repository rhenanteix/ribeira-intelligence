FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY ribeira_intelligence ./ribeira_intelligence
COPY migrations ./migrations
COPY alembic.ini ./

RUN pip install --upgrade pip \
    && pip install -e "."

# Usuário não-root (Fase 8): a API não precisa rodar como root.
RUN groupadd -r ribeira && useradd -r -g ribeira ribeira \
    && chown -R ribeira:ribeira /app
USER ribeira

EXPOSE 8000

# Healthcheck sem curl (a imagem slim não o traz): urllib da stdlib.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)"

# A migration roda no compose (serviço migrate) ou manualmente; a API só sobe.
CMD ["uvicorn", "ribeira_intelligence.main:app", "--host", "0.0.0.0", "--port", "8000"]
