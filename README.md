# Ribeira Intelligence

Backend de inteligência territorial do ecossistema **Ribeira Smart** (Ribeira Connect).
Consome os dados estruturados do **Ribeira Data Hub** e os transforma em inteligência
estratégica: perfil municipal e diagnóstico, comparações territoriais (benchmark),
análise econômica (PIB, VAB setorial, HHI, tendências), inteligência turística
(Cadastur: oferta registrada) e empresarial (VAB/HHI como proxy; empresas/CNAE
indisponíveis), inteligência educacional e ambiental (sem indicadores no catálogo
— disponibilidade, lacunas e fontes necessárias; overview ambiental com contexto
territorial real do router geospatial do Hub), disponibilidade/cobertura de
indicadores, insights automatizados por regras determinísticas e oportunidades
territoriais com evidências, e refresh orquestrado com Prefect.

> **Fase 8 (esta entrega):** Production Readiness — chaves de API por escopo
> (leitura/escrita/legada), auditoria e redação de segredos em logs, métricas
> Prometheus (`GET /metrics`), readiness com verificação de migrations,
> validação de entradas, paralelização do comparativo regional, teste de
> desempenho, Docker (usuário não-root, healthcheck) e CI local
> (`.github/workflows/ci.yml` — upload manual, ver `docs/DEPLOYMENT.md`),
> teste de contrato completo do cliente do Data Hub e docs finais
> (`SECURITY.md`, `OPERATIONS.md`, `INTEGRATION_GUIDE.md`). Sem frontend
> neste repositório, sem Commercial API. Ver `docs/DEVELOPMENT_STATUS.md`
> para o que está implementado, parcial ou planejado — e o que ainda NÃO foi
> validado (Docker, Postgres real, Hub real).

## Regras duras

- **Sem dados fictícios como reais.** Fixtures sintéticas existem só em `tests/fixtures/`,
  identificadas como sintéticas.
- **Dado ausente é `null` + `status: "unavailable"` + motivo — nunca 0.**
- **Sem inventar indicadores** — só o que o Data Hub devolver.
- **Sem causalidade por correlação** — a Fase 1 não faz análise causal.
- **Nunca acessar o banco do Data Hub diretamente** — só via API.
- Código IBGE validado: 7 dígitos numéricos.

## Requisitos

- Python >= 3.12
- PostgreSQL 16 (produção/local com Docker) — ver `docker-compose.yml`
- Ribeira Data Hub rodando e acessível em `DATA_HUB_BASE_URL`
  (repositório: `rhenanteix/data-hub-ribeira`)

## Instalação

```bash
cp .env.example .env   # ajuste DATABASE_URL e DATA_HUB_BASE_URL
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Rodando

```bash
# 1. Suba o Postgres (ou aponte DATABASE_URL para um Postgres existente)
docker compose up -d db

# 2. Migrations (banco próprio do Intelligence)
alembic upgrade head

# 3. API
uvicorn ribeira_intelligence.main:app --reload --port 8001
# Docs: http://localhost:8001/docs
# Health: curl http://localhost:8001/health
```

Com Docker (api + postgres + migrate):

```bash
docker compose up --build
# API em http://localhost:8001
```

## Testes

```bash
pytest            # suíte completa (unit + integração + contrato + desempenho)
pytest tests/performance -s   # tabela de latência p50/p95
ruff check ribeira_intelligence migrations tests
python scripts/bench.py --base-url http://localhost:8001   # contra um servidor rodando
```

## Configuração (.env)

| Variável | Padrão | Descrição |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://ribeira:ribeira@localhost:5432/ribeira_intelligence` | Banco próprio do Intelligence |
| `DATA_HUB_BASE_URL` | `http://localhost:8000` | Base da API do Data Hub |
| `DATA_HUB_API_KEY` | `` (vazio) | Chave do Hub, se exigida |
| `DATA_HUB_TIMEOUT` | `30` | Timeout em segundos |
| `DATA_HUB_MAX_RETRIES` | `3` | Retries só para 429/5xx |
| `DATA_HUB_CACHE_TTL_SECONDS` | `300` | TTL do cache em memória |
| `API_KEY` | `` (vazio) | Se definida, protege os POSTs de geração/refresh via header `X-API-Key` |
| `RATE_LIMIT_PER_MINUTE` | `300` | Rate limit por IP (0 desativa) |

## Endpoints (Fases 1–8)

| Método | Rota | Descrição |
|---|---|---|
| GET | `/health` | Liveness (não depende de banco nem Hub) |
| GET | `/ready` | Readiness: banco obrigatório; Hub e migrations reportados |
| GET | `/metrics` | Métricas Prometheus (contadores, histograma, chamadas ao Hub) |
| GET | `/api/v1/territorial/municipalities` | Municípios do Hub (`?uf=&name=`) |
| GET | `/api/v1/territorial/{ibge_code}/profile` | Perfil municipal consolidado |
| GET | `/api/v1/territorial/{ibge_code}/indicators` | Indicadores do município |
| GET | `/api/v1/territorial/{ibge_code}/history?indicator=` | Série histórica de um indicador |
| GET | `/api/v1/territorial/{ibge_code}/diagnosis` | Diagnóstico: evolução, densidade, snapshot econômico, lacunas |
| GET | `/api/v1/territorial/regions/vale-do-ribeira/overview` | Panorama do Vale do Ribeira (22 municípios) |
| POST | `/api/v1/benchmark/compare` | Comparação entre municípios (ranking, percentis, per capita) |
| GET | `/api/v1/benchmark/rankings?indicator=&municipalities=` | Ranking de um indicador |
| GET | `/api/v1/economic/{ibge_code}/overview` | PIB, PIB per capita, VAB setorial, HHI |
| GET | `/api/v1/economic/{ibge_code}/sectors` | Distribuição setorial (VAB) |
| GET | `/api/v1/economic/{ibge_code}/trends` | Séries: variação, CAGR, tendência, correlação |
| GET | `/api/v1/economic/{ibge_code}/opportunities` | Hipóteses de oportunidade com evidências |
| GET | `/api/v1/economic/{ibge_code}/employment` | `unavailable` — sem CAGED/RAIS no catálogo |
| GET | `/api/v1/economic/{ibge_code}/businesses` | `unavailable` — sem CNPJ/RAIS no catálogo |
| GET | `/api/v1/tourism/{ibge_code}/overview` | Oferta Cadastur, prestadores/1.000 hab., lacunas |
| GET | `/api/v1/tourism/{ibge_code}/supply` | Oferta por categoria (hospedagem, alimentação, agências) |
| GET | `/api/v1/tourism/{ibge_code}/demand` | `unavailable` — sem fonte de demanda; oferta não é proxy |
| GET | `/api/v1/tourism/{ibge_code}/seasonality` | Sazonalidade só com série mensal elegível (≥12 meses) |
| GET | `/api/v1/tourism/{ibge_code}/visitor-profile` | `unavailable` — sem pesquisa de perfil |
| GET | `/api/v1/tourism/{ibge_code}/accommodation` | Prestadores de hospedagem (capacidade/ocupação: `unavailable`) |
| GET | `/api/v1/tourism/{ibge_code}/opportunities` | Hipóteses turísticas com evidências |
| GET | `/api/v1/tourism/{ibge_code}/sustainability` | `unavailable` — sem indicador no catálogo |
| GET | `/api/v1/business/{ibge_code}/overview` | VAB/HHI como proxy; empresas/CNAE `unavailable` |
| GET | `/api/v1/business/{ibge_code}/segments` | Segmentos = VAB setorial (não é CNAE) |
| GET | `/api/v1/business/{ibge_code}/digital-maturity` | `unavailable` — depende do Ribeira Readiness |
| GET | `/api/v1/business/{ibge_code}/market-gaps` | Lacunas de mercado (hipóteses com evidências) |
| GET | `/api/v1/business/{ibge_code}/opportunities` | Oportunidades empresariais (idem) |
| GET | `/api/v1/education/{ibge_code}/overview` | `unavailable` — sem indicador educacional no catálogo; população como contexto |
| GET | `/api/v1/education/{ibge_code}/institutions` | `unavailable` — INEP/e-MEC |
| GET | `/api/v1/education/{ibge_code}/courses` | `unavailable` — INEP/e-MEC |
| GET | `/api/v1/education/{ibge_code}/opportunities` | Lista vazia — sem evidência; Rota Universitária planejada |
| GET | `/api/v1/education/{ibge_code}/skills-gap` | `unavailable` — oferta e demanda `null` |
| GET | `/api/v1/environmental/{ibge_code}/overview` | `partial` — geometria/área/vizinhos reais; indicadores ambientais `unavailable` |
| GET | `/api/v1/environmental/{ibge_code}/land-use` | `unavailable` — MapBiomas |
| GET | `/api/v1/environmental/{ibge_code}/protected-areas` | `unavailable` — SNUC/ICMBio |
| GET | `/api/v1/environmental/{ibge_code}/water` | `unavailable` — ANA/SNIS |
| GET | `/api/v1/environmental/{ibge_code}/sustainability` | `unavailable` — Ribeira Sustain |
| GET | `/api/v1/business/{ibge_code}/training-needs` | `unavailable` — depende do Readiness/CAGED |
| GET | `/api/v1/gaps/{ibge_code}` | Lacunas por dimensão (turismo, empresas, economia, educação, ambiental) |
| GET | `/api/v1/insights` | Insights (filtros: município, categoria, tipo, severidade, status) |
| GET | `/api/v1/insights/municipalities/{ibge_code}` | Insights de um município |
| GET | `/api/v1/insights/{insight_id}` | Um insight pelo UUID |
| POST | `/api/v1/insights/generate` | Gera insights (API key quando configurada; idempotente) |
| GET | `/api/v1/opportunities` | Oportunidades (filtros: município, categoria, prioridade, status) |
| GET | `/api/v1/opportunities/municipalities/{ibge_code}` | Oportunidades de um município |
| GET | `/api/v1/opportunities/{opportunity_id}` | Uma oportunidade pelo UUID |
| POST | `/api/v1/opportunities/generate` | Gera oportunidades (API key quando configurada; idempotente) |
| GET | `/api/v1/data-quality/municipalities/{ibge_code}` | Disponibilidade/cobertura |
| GET | `/api/v1/system/data-availability?ibge_code=` | Idem, via sistema |
| GET | `/api/v1/system/integrations/status` | Status ao vivo do Data Hub |
| GET | `/api/v1/system/readiness` | Mesmo conteúdo do `/ready` |
| POST | `/api/v1/system/refresh-availability` | Refresh manual (flow Prefect) |
| GET | `/api/v1/scores/catalog` | 6 índices: componentes, pesos experimentais, cobertura mínima |
| GET | `/api/v1/scores/{index_id}/methodology` | Metodologia de um índice |
| GET | `/api/v1/scores/{ibge_code}` | Todos os índices de um município (ao vivo) |
| GET | `/api/v1/scores/{ibge_code}/{index_id}` | Um índice (score 0–100 ou `unavailable`) |
| POST | `/api/v1/scores/calculate` | Calcula e persiste os índices (API key quando configurada) |
| GET | `/api/v1/geo/{ibge_code}/boundaries` | GeoJSON da geometria municipal (EPSG:4326) |
| GET | `/api/v1/geo/{ibge_code}/points-of-interest` | Prestadores Cadastur (sem coordenadas no Hub: não georreferenciados) |
| GET | `/api/v1/geo/{ibge_code}/density` | Densidade calculada + indicador do Hub |
| GET | `/api/v1/geo/{ibge_code}/services` | Prestadores por categoria + por km² |
| GET | `/api/v1/geo/{ibge_code}/heatmap?weight=` | Pontos (centróide + peso) prontos para mapa de calor |
| GET | `/api/v1/geo/{ibge_code}/coverage` | Cobertura de geometria na região (22 municípios) |
| GET | `/api/v1/forecasts` | Projeções geradas (filtros: município, indicador) |
| GET | `/api/v1/forecasts/municipalities/{ibge_code}` | Projeções de um município |
| GET | `/api/v1/forecasts/{forecast_id}` | Uma projeção pelo UUID (observado × previsto) |
| POST | `/api/v1/forecasts/generate` | Gera projeções (API key quando configurada; série curta só elege naive/SES) |
| GET | `/api/v1/reports/templates` | 10 templates de relatório |
| POST | `/api/v1/reports/generate` | Gera relatório (assíncrono; API key quando configurada) |
| GET | `/api/v1/reports/{report_id}` | Relatório com conteúdo JSON estruturado |
| GET | `/api/v1/reports/{report_id}/status` | Status da geração (pending/processing/completed/failed) |
| GET | `/api/v1/reports/{report_id}/download` | Download do JSON estruturado (CSV/PDF depois) |

Exemplo:

```bash
curl http://localhost:8001/api/v1/territorial/3542602/profile
curl "http://localhost:8001/api/v1/territorial/3542602/history?indicator=population"
curl "http://localhost:8001/api/v1/system/data-availability?ibge_code=3542602"
curl -X POST http://localhost:8001/api/v1/benchmark/compare \
  -H 'Content-Type: application/json' \
  -d '{"municipalities": ["3542602", "3514809"], "indicators": ["population_estimate", "municipality_gdp_per_capita"]}'
curl http://localhost:8001/api/v1/economic/3542602/overview
curl http://localhost:8001/api/v1/territorial/regions/vale-do-ribeira/overview
curl http://localhost:8001/api/v1/insights
curl -X POST http://localhost:8001/api/v1/insights/generate \
  -H 'Content-Type: application/json' \
  -d '{"municipalities": ["3542602"]}'
curl http://localhost:8001/api/v1/scores/3542602
curl http://localhost:8001/api/v1/scores/ribeira-economic-index/methodology
curl http://localhost:8001/api/v1/geo/3542602/boundaries
curl "http://localhost:8001/api/v1/geo/3542602/heatmap?weight=providers_per_1000"
curl -X POST http://localhost:8001/api/v1/forecasts/generate \
  -H 'Content-Type: application/json' \
  -d '{"municipalities": ["3542602"], "indicator_id": "population_estimate", "horizon": 3}'
curl http://localhost:8001/api/v1/reports/templates
curl -X POST http://localhost:8001/api/v1/reports/generate \
  -H 'Content-Type: application/json' \
  -d '{"template_id": "diagnostico-municipal", "municipality_code": "3542602"}'
```

## Dados reais disponíveis

Só os endpoints do Data Hub **verificados no código dele** (ver
`docs/DATA_HUB_INTEGRATION.md`). Não havia servidor do Hub rodando durante o
desenvolvimento desta fase, então nenhum dado real foi consumido aqui: o cliente
falha de forma explícita (502 `data_hub_unavailable`) quando o Hub está fora, e
os testes usam fixtures sintéticas identificadas.

## Limitações conhecidas

- **Docker não validado neste ambiente** (sem Docker/Podman aqui): o build e
  o `docker compose up` nunca rodaram — validar no ambiente de deploy; o job
  `docker` do CI faz o build em todo push.
- Sem Postgres local neste ambiente: a migration foi validada apenas como
  smoke com SQLite; **validar `alembic upgrade head` contra Postgres 16
  antes de subir em produção**. PostGIS também pendente de validação.
- CI: `.github/workflows/ci.yml` existe **localmente** (criado na Fase 8),
  mas precisa de **upload manual** — o GitHub App não tem permissão
  Workflows; ver `docs/DEPLOYMENT.md`.
- Nenhum dado real consumido até hoje (sem Hub rodando aqui): o primeiro
  teste contra o Hub real é a pendência nº 1 pós-Fase 8 — checklist em
  `docs/DATA_HUB_INTEGRATION.md`.
- Os flows Prefect existem, mas não há deployment/agendamento configurado.
- Índices de educação, sustentabilidade e empresas sempre retornam
  `unavailable` (zero indicadores no catálogo do Hub); o de turismo depende
  da ingestão Cadastur (stub no Hub). PostGIS não implementado nesta fase
  (sem banco geoespacial validado aqui) — modelagem futura em
  `docs/GEOSPATIAL.md`.
- Projeções são **experimentais**: com séries anuais de 3 observações, só
  naive e suavização exponencial são elegíveis; ARIMA nunca é ajustado sem
  série longa. Relatórios em JSON (CSV/PDF depois); geração via
  BackgroundTasks, sem fila externa.
- Desempenho medido aqui é com Hub mockado (ver `tests/performance/`): p95
  local abaixo de 0,1 s por endpoint — não é número de produção.

## Documentação

- `docs/ARCHITECTURE.md` — arquitetura e decisões
- `docs/DATA_HUB_INTEGRATION.md` — contratos verificados + divergências do README do Hub
- `docs/INDICATORS.md` — catálogo real de indicadores (19) + os indisponíveis e o que falta
- `docs/ANALYTICS_METHODOLOGY.md` — fórmulas, critérios e limitações das análises
- `docs/INSIGHTS_METHODOLOGY.md` — regras de insights e oportunidades (limiares, severidade, deduplicação, expiração)
- `docs/TOURISM_INTELLIGENCE.md` — auditoria Cadastur, regras de turismo, contrato Readiness
- `docs/SCORING_METHODOLOGY.md` — índices compostos: pesos experimentais, normalização, cobertura mínima
- `docs/GEOSPATIAL.md` — GeoJSON, CRS, pontos de interesse, heatmap, preparação PostGIS
- `docs/FORECAST_METHODOLOGY.md` — métodos de projeção, elegibilidade, backtesting, intervalos
- `docs/REPORTS.md` — templates, estrutura do relatório, geração assíncrona
- `docs/API_REFERENCE.md` — referência da API
- `docs/DATA_QUALITY.md` — qualidade de dados e status
- `docs/DEVELOPMENT_STATUS.md` — o que está pronto / parcial / planejado
- `docs/ROADMAP.md` — Fases 3–8
- `docs/DEPLOYMENT.md` — deploy, Docker, CI e Prefect
- `docs/SECURITY.md` — chaves por escopo, auditoria, segredos, LGPD
- `docs/OPERATIONS.md` — runbook: monitoramento, Hub/banco fora, migrations
- `docs/INTEGRATION_GUIDE.md` — contrato de consumo para a Ribeira Connect
