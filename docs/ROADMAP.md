# Roadmap — Ribeira Intelligence

## Fase 1 — Fundação e integração ✅ (2026-12-05)
Auditoria, estrutura modular, DataHubClient, territorial básico, data quality,
banco próprio + Alembic, health/ready, flow Prefect, testes e docs.

## Fase 2 — Territorial e Economic Intelligence ✅ (2026-12-05)
- Catálogo real de 19 indicadores verificados; Analytics Engine; Benchmark
  Engine (`POST /api/v1/benchmark/compare`, rankings); diagnóstico municipal
  e panorama do Vale do Ribeira (22 IBGEs); Economic Intelligence (PIB/VAB,
  HHI, tendências, hipóteses de oportunidade); employment/businesses como
  `unavailable` — **não existem no catálogo do Hub** (sem CAGED/RAIS/CNPJ);
  quociente locacional não calculado (sem referência estado/país).
  Persistência: Alembic 0002 (`benchmark_runs`, `economic_analyses`) + flow
  Prefect `refresh-economic-analyses`. 79 testes passando.
- **Pré-requisito pendente**: validar consumo real do Data Hub (Hub no ar,
  `DATA_HUB_BASE_URL`) — segue como pendência nº 1 da Fase 6.

## Fase 3 — Tourism e Business Intelligence ✅ (2026-12-05)
- Cadastur real auditado: 4 indicadores (hospedagem, alimentação, agências,
  total — MTUR, mensais). Tourism Intelligence (overview/supply/accommodation
  com Cadastur; demand, visitor-profile e sustainability como `unavailable` —
  demanda nunca inferida da oferta, buscas/cliques nunca tratados como
  visitas; sazonalidade só com série mensal elegível). Business Intelligence
  (VAB/HHI como proxy; maturidade digital e capacitação `unavailable` —
  dependem do Ribeira Readiness, contrato em `docs/TOURISM_INTELLIGENCE.md`).
  Lacunas transversais (`GET /api/v1/gaps/{ibge}`). **Correção de auditoria**:
  o router `summary` do Hub existe (`tourism-profile`, `tourism/summary`
  etc.) — as Fases 1–2 haviam registrado o contrário; o cliente passou a
  usá-lo. **Bloqueio empresarial mantido**: empresas/CNAE/emprego e
  maturidade digital fora do catálogo. Persistência: Alembic 0003
  (`tourism_analyses`, `business_analyses`) + flow Prefect
  `refresh-tourism-business-analyses`. 122 testes passando.
- **Pré-requisito pendente**: validar consumo real do Data Hub (Hub no ar,
  `DATA_HUB_BASE_URL`) — segue como pendência nº 1 da Fase 6. Atenção: o
  conector Cadastur do Hub tem `collect()` vazio (stub), então a tabela de
  prestadores pode estar vazia mesmo com o Hub no ar.

## Fase 4 — Insights e oportunidades ✅ (2026-12-05)
- Insights Engine: regras determinísticas versionadas (`2026-12-05-v1`) com
  evidências — crescimento/queda (≥ 10%), mudança significativa (≥ 20%),
  tendência, estabilidade, anomalia (1,5 × IQR), dado desatualizado (≥ 5
  anos), concentração (HHI), oportunidades turísticas e lacuna de informação.
  Opportunity Engine: hipóteses das Fases 2–3 enriquecidas + regra
  transversal (PIB em crescimento + oferta turística baixa); categorias sem
  evidência como `unavailable`. Endpoints `GET/POST /api/v1/insights` e
  `/api/v1/opportunities` (generate protegido por API key). Persistência:
  Alembic 0004 (`insights`, `opportunities`, versionamento active/
  superseded/expired) + flow Prefect `refresh-insights-opportunities`
  idempotente. 153 testes passando.
- **Pré-requisito pendente**: validar consumo real do Data Hub (Hub no ar,
  `DATA_HUB_BASE_URL`) — segue como pendência nº 1 da Fase 6.

## Fase 5 — Education e Environmental Intelligence ✅ (2026-12-05)
- Auditoria: ZERO indicadores educacionais e ZERO ambientais no catálogo do
  Hub; conectores INEP e INMET existem no código do Hub, mas não estão
  publicados no catálogo nem na API (sem contrato consumível); router
  geospatial do Hub verificado e real. Education Intelligence (overview/
  institutions/courses/opportunities/skills-gap — tudo `unavailable` com
  fontes, exceto população como contexto; contrato Rota Universitária
  documentado) e Environmental Intelligence (overview `partial` com
  geometria/área/vizinhos reais; land-use/protected-areas/water/
  sustainability `unavailable`; contrato Ribeira Sustain documentado).
  Gaps com 5 dimensões; insights de lacuna cobrem educação (9) e ambiental
  (8). Persistência: Alembic 0005 (`education_analyses`,
  `environmental_analyses`) + flow Prefect
  `refresh-education-environmental-analyses`. 179 testes passando.
- **Pré-requisito pendente**: validar consumo real do Data Hub (Hub no ar,
  `DATA_HUB_BASE_URL`) — segue como pendência nº 1 da Fase 6. Atenção: o
  conector Cadastur do Hub tem `collect()` vazio (stub), então a tabela de
  prestadores pode estar vazia mesmo com o Hub no ar.

## Fase 6 — Scoring e Geo Intelligence ✅ (2026-12-05)
- Scoring Engine: 6 índices (Economic, Territorial Development, Tourism,
  Education, Sustainability, Business), pesos experimentais versionados
  (`2026-12-05-v1`), min-max sobre o Vale do Ribeira, cobertura mínima
  ponderada de 60%. Calculáveis hoje: Economic e Territorial (Tourism
  depende da ingestão Cadastur, stub no Hub); Education, Sustainability e
  Business sempre `unavailable` (zero indicadores no catálogo). Endpoints
  `GET /api/v1/scores/...` + `POST /calculate` (API key, idempotente).
  Persistência: Alembic 0006 (`score_results`) + flow Prefect
  `refresh-scores`. 221 testes passando.
- Geo Intelligence: boundaries (GeoJSON EPSG:4326 validado), points-of-interest
  (prestadores sem coordenadas no Hub — verificado na migração 0002, sem
  lat/lon), density, services, heatmap (dados preparados, sem renderização),
  coverage. Fetches da região paralelizados (Hub fora: 502 em ~7 s).
  **PostGIS NÃO implementado** — sem banco geoespacial validado neste
  ambiente; modelagem futura documentada em `docs/GEOSPATIAL.md`.
- **Pré-requisito pendente**: validar consumo real do Data Hub (Hub no ar,
  `DATA_HUB_BASE_URL`) — segue como pendência nº 1 da Fase 8.

## Fase 7 — Forecast e Reports ✅ (2026-12-05)
- Forecast Engine (experimental, Python puro, sem dependência nova): naive,
  moving_average, linear (OLS) e suavização exponencial (alpha 0,3); ARIMA só
  por elegibilidade (mín. 20 obs. — sempre inelegível hoje). Backtesting por
  corte temporal (MAE/RMSE/MAPE, MAPE null com real 0), seleção automática por
  menor RMSE, intervalo aproximado de 95% a partir dos resíduos. Com séries
  anuais de 3 obs., só naive e SES são elegíveis. Endpoints
  `POST /api/v1/forecasts/generate` (API key) + `GET /forecasts`,
  `/municipalities/{ibge}`, `/{id}`. Persistência: Alembic 0007 (`forecasts`)
  + flow Prefect `refresh-forecasts`. 258 testes passando.
- Reports Engine: 10 templates em JSON estruturado (diagnóstico municipal,
  panoramas, comparativo regional dos 22 municípios, oportunidades,
  maturidade digital, executivo institucional). Resumo executivo montado a
  partir dos números; dimensões sem dados saem como relatório de lacunas.
  Geração assíncrona via BackgroundTasks (pending/processing/completed/
  failed), download JSON (CSV/PDF depois). Endpoints `GET /reports/templates`,
  `POST /generate`, `GET /{id}`, `/{id}/status`, `/{id}/download`.
  Persistência: Alembic 0007 (`reports`).
- **Pré-requisito pendente**: validar consumo real do Data Hub (Hub no ar,
  `DATA_HUB_BASE_URL`) — segue como pendência nº 1 da Fase 8.

## Fase 8 — Production Readiness ✅ (2026-12-05)
- Segurança: chaves por escopo (`API_KEY` legada, `API_WRITE_KEY`,
  `API_READ_KEY` opt-in), comparação em tempo constante, auditoria de
  operações de escrita (escopo, nunca o valor da chave), redação de segredos
  no log JSON. Validação de entradas revisada (listas máx. 50, status de
  ciclo de vida validado). Docs: `docs/SECURITY.md` (novo).
- Observabilidade: `GET /metrics` (Prometheus, sem dependência nova),
  cliente do Hub registra resultado/latência de cada chamada, `/ready` com
  componente `migrations` (revisão vs head), `/integrations/status` com
  contadores e taxa de erro recente.
- Performance: teste de desempenho (`tests/performance/`, p95 local < 0,1 s
  com Hub mockado — não é número de produção) e `scripts/bench.py`;
  comparativo regional e benchmark paralelizados.
- Docker: usuário não-root + healthcheck; **build não validado** (sem Docker
  neste ambiente). CI: `.github/workflows/ci.yml` criado localmente
  (upload manual obrigatório). Teste de contrato completo do cliente.
  Docs: `SECURITY.md`, `OPERATIONS.md` (runbook), `INTEGRATION_GUIDE.md`
  novos; `DEPLOYMENT.md` reescrito.
- **Pendências que a Fase 8 não conseguiu fechar** (por falta de ambiente,
  não por falta de código): Docker, Postgres 16 real, PostGIS, Hub real.
  Ver `docs/DEVELOPMENT_STATUS.md` ("Parcial / não verificado").

## Pós-Fase 8 (próximos passos)

1. **PR única (Fases 1–8)** + upload manual do `.github/workflows/ci.yml`.
2. **Validação contra o Hub real** — checklist em
   `docs/DATA_HUB_INTEGRATION.md` (pendência nº 1 desde a Fase 1).
3. **Deploy**: Docker + Postgres 16 validados; Prometheus em `/metrics`;
   flows Prefect agendados.
4. **Desbloqueios no Hub**: publicação INEP/INMET no catálogo (educação e
   clima), ingestão Cadastur (turismo), Fase 08 do Hub — CAGED/RAIS
   (emprego/empresas); integrações Ribeira Readiness, Rota Universitária e
   Ribeira Sustain (contratos já documentados).
5. **Evoluções do Intelligence**: exportação CSV/PDF de relatórios,
   PostGIS próprio, Redis para rate limit distribuído (se mais de uma
   réplica), ARIMA com séries longas quando o Hub tiver histórico maior.

**Fora de escopo em todas as fases: Commercial API.**
