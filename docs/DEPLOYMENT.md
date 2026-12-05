# Deployment

## Local (sem Docker)

```bash
cp .env.example .env
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn ribeira_intelligence.main:app --port 8001
```

## Docker Compose (recomendado)

```bash
docker compose up --build
# db (postgres:16) -> migrate (alembic upgrade head) -> api em :8001
```

Variáveis via ambiente ou arquivo `.env` na raiz (o compose lê `DATA_HUB_BASE_URL`,
`DATA_HUB_API_KEY`, `API_KEY`, `API_READ_KEY`, `API_WRITE_KEY`, etc.).

> **Validação do Docker (Fase 8): NÃO validada neste ambiente** — não há
> Docker nem Podman instalados aqui, então o `docker build` e o
> `docker compose up` nunca rodaram. O Dockerfile (usuário não-root,
> healthcheck via urllib) e o compose (healthcheck da API) foram revisados
> e os YAMLs validados, mas o build é a primeira coisa a rodar no ambiente
> de deploy. O job `docker` do CI (abaixo) faz o build em todo push.

## Prefect — flows e agendamento

Os flows existem em `ribeira_intelligence/workflows/` e a lógica é testada;
não há deployment agendado por padrão. Flows disponíveis:

| Flow | Módulo | O que faz |
|---|---|---|
| `refresh-data-availability` | `refresh_availability.py` | Disponibilidade/cobertura por município |
| `refresh-economic-analyses` | `refresh_economic_analyses.py` | Análises econômicas |
| `refresh-tourism-business-analyses` | `refresh_tourism_business.py` | Análises de turismo e empresas |
| `refresh-insights-opportunities` | `refresh_insights.py` | Geração de insights/oportunidades |
| `refresh-education-environmental-analyses` | `refresh_education_environmental.py` | Análises de educação e meio ambiente |
| `refresh-scores` | `refresh_scores.py` | Cálculo dos índices |
| `refresh-forecasts` | `refresh_forecasts.py` | Projeções (população, PIB, PIB per capita) |

Execução manual:

```bash
python -m ribeira_intelligence.workflows.refresh_availability
```

Agendamento (com o servidor Prefect no ar), exemplo — repetir o padrão
para cada flow:

```bash
prefect deploy ribeira_intelligence/workflows/refresh_availability.py:refresh_data_availability_flow \
  --name refresh-data-availability-daily --cron "0 6 * * *"
```

Ou dispare sob demanda via `POST /api/v1/system/refresh-availability`
(protegido por `X-API-Key` com escopo de escrita — ver `docs/SECURITY.md`).

## CI/CD

O workflow está em `.github/workflows/ci.yml` (criado na Fase 8): job `test`
(ruff + pytest + smoke do Alembic em SQLite) e job `docker` (build da imagem
+ `docker compose config -q`).

**Upload manual obrigatório**: o GitHub App do usuário não tem permissão
Workflows, então o arquivo **não pode ser enviado via conector**. Para ativar
o CI, suba `.github/workflows/ci.yml` via git próprio ou pela interface web
do GitHub (Add file > Create new file em `.github/workflows/ci.yml`).

## Produção (checklist antes do primeiro deploy)

- [ ] Validar `docker build` e `docker compose up` no ambiente de deploy
      (não validado na Fase 8 — sem Docker neste ambiente).
- [ ] Validar `alembic upgrade head` contra Postgres 16 real (até hoje, só
      smoke em SQLite).
- [ ] Validar consumo real do Data Hub (Hub no ar) — checklist em
      `docs/DATA_HUB_INTEGRATION.md`.
- [ ] Definir `API_WRITE_KEY` (ou `API_KEY`) e `DATA_HUB_API_KEY` como
      secrets, nunca no repo. Ver `docs/SECURITY.md`.
- [ ] `APP_ENV=production`, `LOG_LEVEL=INFO`.
- [ ] Restringir `GET /metrics` na rede (só o Prometheus).
- [ ] TLS no reverse proxy (a API não termina TLS).
- [ ] Agendar os flows Prefect (acima).
- [ ] Ativar o CI com o upload manual do `.github/workflows/ci.yml`.
- [ ] Apontar o Prometheus para `/metrics` e os alertas do runbook
      (`docs/OPERATIONS.md`).
