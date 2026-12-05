# Status de desenvolvimento — Ribeira Intelligence

Atualizado: 2026-12-05 (Fase 8 concluída, branch `phase-8-production-readiness`).

## Implementado (Fase 8)

- [x] Segurança (`core/security.py`, `core/audit.py`): chaves por escopo —
      `API_KEY` (legada, acesso total), `API_WRITE_KEY` (só generate/refresh/
      calculate), `API_READ_KEY` (só leitura, opt-in; sem ela, leituras são
      públicas). Comparação em tempo constante; `require_api_key` mantido
      como alias de escrita. Auditoria de toda operação de escrita
      (middleware: ação, escopo, request_id, status — nunca o valor da
      chave). Redação de segredos no `JsonFormatter` (`api_key`, `token`,
      `password`, `Authorization: Bearer` → `[REDACTED]`). Autorização por
      perfil = escopos de chave (não há identidade de usuário neste backend);
      acesso a relatórios documentado (dados agregados, sem dono).
      Docs: `docs/SECURITY.md` (novo).
- [x] Observabilidade: `GET /metrics` (Prometheus, sem dependência nova —
      contadores por rota/status, histograma de latência, chamadas ao Hub,
      operações de escrita). Cliente do Hub registra resultado e latência de
      cada chamada. `/ready` ganhou o componente `migrations` (revisão
      aplicada vs head `0007_phase7`). `/system/integrations/status` ganhou
      `total_calls`, `error_count`, `recent_error_rate`, `last_latency_ms`.
- [x] Validação de entradas (revisão): listas em corpos limitadas a 50 itens
      (`BenchmarkRequest`, `GenerateRequest`, `ReportGenerateRequest`);
      `GET /benchmark/rankings` máx. 50 municípios; status de ciclo de vida
      só `active | superseded | expired` (422 fora disso, em vez de lista
      vazia silenciosa). Paralelização do comparativo regional
      (`reports/service.py`, semáforo de 8 — mesmo padrão da Fase 6) e dos
      indicadores do benchmark (gather).
- [x] Desempenho: `tests/performance/test_performance.py` (p50/p95 dos 8
      endpoints principais, Hub mockado + SQLite em memória — p95 medido
      abaixo de 0,1 s; **não é número de produção**) e `scripts/bench.py`
      (contra um servidor rodando).
- [x] Docker: Dockerfile com usuário não-root e healthcheck (urllib);
      healthcheck da API no compose. **Build NÃO validado** — sem Docker nem
      Podman neste ambiente (ver `docs/DEPLOYMENT.md`).
- [x] CI: `.github/workflows/ci.yml` criado **localmente** (ruff + pytest +
      smoke do Alembic em SQLite + build Docker) — **upload manual
      obrigatório** (GitHub App sem permissão Workflows).
- [x] Teste de contrato completo: `tests/integration/test_hub_contract.py`
      agora cobre **todos** os métodos do `DataHubClient` contra o stub
      (health, municípios, compare, resumos, indicadores, geo).
- [x] Docs finais: `docs/SECURITY.md`, `docs/OPERATIONS.md` (runbook),
      `docs/INTEGRATION_GUIDE.md` (contrato para a Ribeira Connect) novos;
      `docs/DEPLOYMENT.md` reescrito (Docker, CI, flows Prefect, checklist);
      README, API_REFERENCE, DATA_HUB_INTEGRATION (checklist de validação
      contra o Hub real), DEVELOPMENT_STATUS (este) e ROADMAP atualizados.
- [x] Testes: **293 passando** (258 das Fases 1–7 + 35 novos: 14 unit
      segurança + 7 integração escopos + 5 unit métricas + 7 integração
      observabilidade + 1 desempenho + 1 contrato); ruff ok; Alembic smoke
      (SQLite) cria 14 tabelas; smoke com uvicorn real (Hub inalcançável,
      banco migrado): `/health` 200, `/metrics` 200 com conteúdo Prometheus,
      `/docs` 200, `/ready` `degraded` (banco e migrations ok, Hub fora),
      `POST /insights/generate` → 502 `data_hub_unavailable` com evento de
      auditoria registrado. Servidor parado após o teste.

## Implementado (Fase 7)

- [x] Forecast Engine (`modules/forecasting/`, experimental, Python puro — sem
      dependência nova): naive, moving_average, linear (OLS) e suavização
      exponencial (alpha 0,3); ARIMA só por elegibilidade (mín. 20 obs. +
      estacionariedade — sempre inelegível com as séries atuais). Backtesting
      por corte temporal (MAE/RMSE/MAPE; MAPE null com real 0), seleção
      automática por menor RMSE, intervalo aproximado de 95% a partir dos
      resíduos. Com séries anuais de 3 obs., só naive e SES são elegíveis.
      Endpoints `POST /api/v1/forecasts/generate` (API key), `GET
      /api/v1/forecasts`, `/municipalities/{ibge}`, `/{forecast_id}`.
      Docs: `docs/FORECAST_METHODOLOGY.md` (novo).
- [x] Reports Engine (`modules/reports/`): 10 templates em JSON estruturado
      (diagnóstico municipal, 4 panoramas, comparativo regional, oportunidades,
      maturidade digital, executivo institucional). Resumo executivo montado a
      partir dos números; dimensões sem dados saem como relatório de lacunas.
      Geração assíncrona via BackgroundTasks (status pending/processing/
      completed/failed), download JSON (CSV/PDF depois). Endpoints `GET
      /api/v1/reports/templates`, `POST /generate`, `GET /{id}`, `/{id}/status`,
      `/{id}/download`. Docs: `docs/REPORTS.md` (novo).
- [x] Persistência Fase 7: Alembic 0007 (`forecasts`, `reports`) + flow Prefect
      `refresh-forecasts` (população, PIB, PIB per capita dos pilotos).
- [x] Testes: 258 passando (221 das Fases 1–6 + 37 novos: 17 unit forecasting +
      8 integração forecasting + 9 integração reports + 2 flow + 1 ajuste);
      ruff ok; Alembic smoke (SQLite) cria 14 tabelas; smoke com uvicorn real
      (Hub inalcançável): `/health` 200, `/docs` 200, 9 rotas novas no OpenAPI,
      `POST /forecasts/generate` → 502 `data_hub_unavailable`, `/ready` →
      `degraded` (banco ok, Hub fora).

## Implementado (Fase 6)

- [x] Scoring Engine (`modules/scoring/`): 6 índices compostos (Economic,
      Territorial Development, Tourism, Education, Sustainability, Business),
      pesos EXPERIMENTAIS versionados (`2026-12-05-v1`), normalização min-max
      sobre o Vale do Ribeira (22 municípios), cobertura mínima ponderada de
      60% (abaixo dela, sem cálculo). Calculáveis hoje: Economic e Territorial
      (e Tourism, se o Cadastur for ingerido); Education, Sustainability e
      Business sempre `unavailable` (zero indicadores no catálogo).
      Endpoints `GET /api/v1/scores/catalog`, `/{index_id}/methodology`,
      `/{ibge_code}`, `/{ibge_code}/{index_id}`, `POST /calculate` (API key,
      idempotente). Docs: `docs/SCORING_METHODOLOGY.md` (novo).
- [x] Geo Intelligence (`modules/geospatial/`): boundaries (GeoJSON válido,
      EPSG:4326, coordenadas validadas), points-of-interest (prestadores sem
      coordenadas no Hub — `georeferenced_count` 0, nunca ponto inventado;
      `silver.tourism_providers` verificado na migração 0002 do Hub, sem
      colunas de lat/lon), density (calculada + indicador do Hub lado a lado),
      services (por km²), heatmap (centróides + peso, sem renderização),
      coverage (geometria na região). Fetches da região paralelizados
      (semáforo de 8): com o Hub fora, `/scores` dá 502 em ~7 s em vez de
      estourar 30 s. Sem PostGIS próprio (modelagem futura documentada).
      Docs: `docs/GEOSPATIAL.md` (novo).
- [x] Persistência Fase 6: Alembic 0006 (`score_results`, upsert por
      município+índice, metodologia versionada registrada) + flow Prefect
      `refresh-scores` idempotente (testado).
- [x] Testes: 221 passando (179 das Fases 1–5 + 42 novos: 12 unit scoring +
      5 unit geo + 11 integração scoring + 12 integração geo + 2 flow);
      ruff ok; Alembic smoke (SQLite) cria 12 tabelas; smoke com uvicorn
      real (Hub inalcançável): `/health` 200, `/docs` 200, 11 rotas novas
      no OpenAPI, `/scores/3542602` → 502 em ~7 s, `/geo/.../boundaries` →
      502 `geometry_unavailable`, `/geo/.../coverage` → 200 com cobertura 0.

## Implementado (Fase 5)

- [x] Auditoria educacional/ambiental ANTES de codificar (via API do GitHub):
      ZERO indicadores educacionais e ZERO ambientais no catálogo do Hub (19
      datasets). Conectores INEP (`inep_education`, CKAN, 7 datasets,
      `domain.education_inep`) e INMET (`inmet_weather`, estações/histórico,
      `domain.weather_inmet`) existem no código do Hub, mas NÃO estão no
      catálogo nem na API — sem contrato consumível. Router geospatial do Hub
      VERIFICADO e real (geometry/neighbors/spatial-indicators/centroid/bbox/
      regional-groups). CSVs mock (education_inep, weather_inmet) não são
      catálogo/API e não são usados.
- [x] Education Intelligence (`modules/education/`): overview (status
      `unavailable`, cobertura 0, população como contexto, contrato esperado
      da Rota Universitária documentado), institutions, courses
      (`unavailable`), opportunities (lista vazia sem evidência) e skills-gap
      (oferta E demanda `null` com motivos — gap nunca estimado de um lado
      só). Docs: `docs/EDUCATION_INTELLIGENCE.md` (novo).
- [x] Environmental Intelligence (`modules/environmental/`): overview
      `partial` com contexto territorial real (geometria, área km², centróide,
      bbox, vizinhos, indicadores espaciais) + 8 indicadores ausentes;
      land-use, protected-areas, water e sustainability `unavailable` — nenhum
      diagnóstico ambiental conclusivo sem dados. Contrato esperado do Ribeira
      Sustain documentado. Docs: `docs/ENVIRONMENTAL_INTELLIGENCE.md` (novo).
- [x] Cliente: `get_municipality_geometry()`, `get_municipality_neighbors()`,
      `get_spatial_indicators()` (rotas geo verificadas; teste de contrato em
      `tests/unit/test_client.py`).
- [x] Lacunas transversais ampliadas: `GET /api/v1/gaps/{ibge}` agora com 5
      dimensões (turismo, empresas, economia, educação, ambiental); insights
      de lacuna passam a cobrir educação (9) e ambiental (8) — regras v1,
      limiares inalterados; geração sintética de Registro: 29 → 46 insights
      (24 → 41 lacunas). Ver `docs/INSIGHTS_METHODOLOGY.md`.
- [x] Persistência Fase 5: Alembic 0005 (`education_analyses`,
      `environmental_analyses`); flow Prefect
      `refresh-education-environmental-analyses` idempotente (testado).
- [x] Testes: 179 passando (153 das Fases 1–4 + 26 novos: 7 unit educação +
      6 unit ambiental + 5 integração educação + 5 integração ambiental +
      2 flow + 1 cliente geo), ruff ok; migration 0005 validada (upgrade
      cria 11 tabelas, downgrade base limpo, upgrade novamente ok — smoke
      SQLite); smoke uvicorn: /health e /docs 200, 10 rotas novas no OpenAPI,
      overview educacional com Hub fora → 502 tratado, overview ambiental com
      Hub fora → 200 `partial` (tolerante), skills-gap 200 `unavailable`.
- [x] Docs: EDUCATION_INTELLIGENCE e ENVIRONMENTAL_INTELLIGENCE (novos);
      INDICATORS, API_REFERENCE, DATA_HUB_INTEGRATION, INSIGHTS_METHODOLOGY,
      README, DEVELOPMENT_STATUS (este) e ROADMAP atualizados.

## Implementado (Fase 4)

- [x] Insights Engine (`modules/insights/`): regras determinísticas versionadas
      (`2026-12-05-v1`) sobre as análises das Fases 1–3 — crescimento/queda
      (≥ 10%), mudança significativa (≥ 20%, severidade high), tendência,
      estabilidade, anomalia (1,5 × IQR), dado desatualizado (≥ 5 anos),
      concentração (HHI > 2500 alta / 1500–2500 moderada), oportunidades
      turísticas (PIB em crescimento + oferta baixa; densidade < 1/1.000 hab.;
      hospedagem < 20%) e lacuna de informação (um insight por indicador
      ausente). Cada insight cita evidências (valor, indicador, período,
      fonte) e limitações. Ver `docs/INSIGHTS_METHODOLOGY.md`.
- [x] Opportunity Engine (`modules/opportunities/`): enriquece as hipóteses
      das Fases 2–3 (diversificação setorial, valor agropecuário, oferta
      turística, mercado concentrado) com recomendações, entidades
      potencialmente beneficiadas e critérios; regra transversal nova
      (PIB ≥ +10% + oferta turística < 1/1.000 hab.). Prioridade máxima
      `medium`; categorias sem evidência (educação, qualificação,
      transformação digital, infraestrutura, sustentabilidade) aparecem como
      `unavailable`, nunca como oportunidade inventada.
- [x] Endpoints: `GET /api/v1/insights` (filtros por município/categoria/tipo/
      severidade/status), `GET /api/v1/insights/{insight_id}`,
      `GET /api/v1/insights/municipalities/{ibge_code}`,
      `POST /api/v1/insights/generate` e os equivalentes de
      `/api/v1/opportunities`. Geração protegida por API key quando `API_KEY`
      está configurada (401 sem ela — testado) + rate limit.
- [x] Persistência Fase 4: Alembic 0004 (`insights`, `opportunities`) com
      chave natural + versão e status active/superseded/expired; flow Prefect
      `refresh-insights-opportunities` idempotente (testado).
- [x] Idempotência e versionamento testados: gerar 2x não duplica; conteúdo
      mudado cria nova versão (antiga `superseded`); condição que sumiu vira
      `expired`.
- [x] Testes: 153 passando (122 das Fases 1–3 + 31 novos: 11 unit regras de
      insights + 4 unit oportunidades + 14 integração + 2 flow), ruff ok;
      migration 0004 validada (upgrade cria 9 tabelas, downgrade base limpo —
      smoke SQLite); smoke uvicorn: /health e /docs 200, 8 rotas novas no
      OpenAPI, generate com Hub fora → 502 tratado, /ready `degraded`
      (banco ok, Hub fora).
- [x] Docs: INSIGHTS_METHODOLOGY (novo); API_REFERENCE, README,
      DEVELOPMENT_STATUS (este) e ROADMAP atualizados.

## Implementado (Fase 3)

- [x] Auditoria Cadastur: 4 indicadores reais verificados no catálogo
      (`registered_accommodation_providers`, `registered_food_service_providers`,
      `registered_travel_agencies`, `registered_tourism_providers` — MTUR,
      mensais, unidade `providers`). Conector Cadastur do Hub tem `collect()`
      vazio (stub): só `health()`/`discover_metadata()` funcionam.
- [x] **Correção de auditoria**: o router `summary` do Hub EXISTE
      (`/summary`, `/tourism/summary`, `/tourism-profile`, `/economy/summary`,
      `/demography/summary`, `/derived-indicators`, `/economic-profile`) — as
      Fases 1–2 haviam registrado incorretamente que não existiam. Cliente
      ganhou `get_tourism_summary()`, `get_tourism_profile()` etc.
      (`docs/DATA_HUB_INTEGRATION.md` corrigido).
- [x] Tourism Intelligence (`modules/tourism/`): overview, supply,
      accommodation com Cadastur real (total, por 1.000 hab., participação por
      categoria, prestadores detalhados); demand, visitor-profile e
      sustainability retornam `unavailable` — demanda nunca inferida da oferta,
      buscas/cliques nunca tratados como visitas; seasonality só com série
      mensal elegível (≥ 12 meses distintos).
- [x] Business Intelligence (`modules/business/`): overview/segments com
      VAB/HHI como proxy (limitação explícita: não é CNAE); market-gaps e
      opportunities como hipóteses; digital-maturity e training-needs
      `unavailable` (dependem do Ribeira Readiness — contrato documentado em
      `docs/TOURISM_INTELLIGENCE.md`).
- [x] Lacunas transversais: `GET /api/v1/gaps/{ibge}` por dimensão (turismo,
      empresas, economia) com cobertura e fontes prioritárias.
- [x] Persistência Fase 3: Alembic 0003 (`tourism_analyses`,
      `business_analyses`); flow Prefect `refresh-tourism-business-analyses`
      idempotente (testado, 2 testes).
- [x] Teste de contrato estendido: stub do Hub agora serve `/tourism/summary`
      e `/tourism-profile` via ASGITransport.
- [x] Testes: 122 passando (79 das Fases 1–2 + 43 novos), ruff ok; migration
      0003 validada (upgrade cria as 7 tabelas, downgrade base limpo — smoke
      SQLite); smoke uvicorn: /health e /docs 200, 15 rotas novas no OpenAPI,
      demanda/maturidade 200 `unavailable` com Hub fora, overview 502 tratado.
- [x] Docs: TOURISM_INTELLIGENCE (novo); INDICATORS, API_REFERENCE, README,
      DEVELOPMENT_STATUS (este) e ROADMAP atualizados.

## Implementado (Fase 2)

- [x] Catálogo real de indicadores: 19 códigos verificados em
      `data-hub-ribeira/src/ribeira_data_hub/catalog/datasets.py`
      (`domain/indicators.py`, `docs/INDICATORS.md`). Emprego formal,
      admissões/desligamentos, empresas/CNAE, distribuição etária e renda NÃO
      existem no catálogo — viram `unavailable` com fontes necessárias.
- [x] Analytics Engine (`modules/analytics/`): descritiva, variação %,
      CAGR, crescimento acumulado, média móvel, normalização min-max/z-score,
      outliers IQR, Pearson/Spearman, tendência por regressão linear — com
      metodologia, nº de observações e limitações em cada análise
      (`docs/ANALYTICS_METHODOLOGY.md`).
- [x] Benchmark Engine (`modules/benchmarking/`): `POST /api/v1/benchmark/compare`
      e `GET /api/v1/benchmark/rankings` — período comum, ranking, percentis,
      desvio vs média regional, per capita do PIB, normalização; períodos
      incompatíveis sinalizados sem ranking.
- [x] Territorial aprofundado: `GET /api/v1/territorial/{ibge}/diagnosis`
      (evolução populacional e do PIB, densidade, snapshot econômico, gaps) e
      `GET /api/v1/territorial/regions/{region_id}/overview` (região =
      lista explícita de 22 IBGEs do Vale do Ribeira; o cabeçalho do Hub diz
      23, mas só 22 estão listados).
- [x] Economic Intelligence (`modules/economic/`): overview, sectors,
      trends, opportunities — PIB/VAB reais, participação setorial, HHI,
      hipóteses com evidências; employment/businesses retornam `unavailable`
      (sem CAGED/RAIS/CNPJ no catálogo); quociente locacional não calculado
      (sem referência estado/país).
- [x] Persistência Fase 2: Alembic 0002 (`benchmark_runs`,
      `economic_analyses`); flow Prefect `refresh-economic-analyses`
      idempotente (testado, 2 testes).
- [x] Teste de contrato: stub do Hub servido via ASGITransport prova que o
      `DataHubClient` consome os endpoints verificados via HTTP real.
- [x] Testes: 79 passando (41 da Fase 1 + 38 novos), ruff ok; migration 0002
      validada (upgrade cria as 5 tabelas, downgrade base limpo — smoke SQLite).
- [x] Docs: ANALYTICS_METHODOLOGY e INDICATORS (novos); API_REFERENCE,
      README, DEVELOPMENT_STATUS (este) e ROADMAP atualizados.

## Implementado (Fase 1)

- [x] Auditoria do repositório: estava vazio (só LICENSE, commit inicial
      2026-11-30). Nada para reaproveitar; arquitetura criada do zero seguindo
      o spec e o padrão do Data Hub.
- [x] Auditoria do Data Hub (`rhenanteix/data-hub-ribeira`): endpoints
      verificados no código (ver `docs/DATA_HUB_INTEGRATION.md`), com
      divergências do README documentadas.
- [x] Estrutura modular (`ribeira_intelligence/`): core, clients, domain,
      modules, infrastructure, schemas, workflows.
- [x] `DataHubClient` async (httpx): timeout 30 s, retry exponencial só p/
      429/5xx, `Retry-After`, circuit-breaker, cache em memória com TTL,
      validação de contrato, logging estruturado, `trust_env=False`.
- [x] Territorial: municípios, perfil, indicadores, histórico.
- [x] Data quality: disponibilidade/cobertura por município.
- [x] Sistema: `/health`, `/ready`, `/api/v1/system/*` (data-availability,
      integrations/status, readiness, refresh-availability).
- [x] Banco próprio (Postgres): `analysis_runs`, `data_availability`;
      Alembic 0001_initial (upgrade + downgrade validados como smoke no SQLite).
- [x] Flow Prefect `refresh-data-availability`: idempotente, reexecutável,
      registra run e snapshots.
- [x] Segurança: API key opcional (refresh), rate limit em memória, validação
      de IBGE, envelope de erro único, sem segredo em log.
- [x] Docs: README, ARCHITECTURE, DATA_HUB_INTEGRATION, API_REFERENCE,
      DATA_QUALITY, DEVELOPMENT_STATUS (este), ROADMAP, DEPLOYMENT.
- [x] Dockerfile + docker-compose (api + postgres:16 + migrate).

## Parcial / não verificado (após a Fase 8 — o que falta para produção)

- [ ] **Docker**: build e `docker compose up` nunca rodaram (sem Docker
      neste ambiente). Validar no ambiente de deploy; o job `docker` do CI
      faz o build em todo push.
- [ ] **Migration contra Postgres real**: validada só como smoke no SQLite
      (não havia Postgres nem Docker neste ambiente). Validar
      `alembic upgrade head` contra Postgres 16 antes de produção. PostGIS
      também pendente de validação (modelagem documentada, sem implementação).
- [ ] **Dados reais do Hub**: nenhum servidor do Hub estava rodando aqui; o
      cliente foi verificado com mocks, com stub HTTP do contrato (agora
      cobrindo todos os métodos) e com Hub inalcançável (502 tratado).
      Primeiro teste contra o Hub real continua sendo a pendência nº 1
      (pós-Fase 8) — checklist em `docs/DATA_HUB_INTEGRATION.md`. Atenção
      extra: o conector Cadastur do Hub tem `collect()` vazio — mesmo com o
      Hub no ar, a tabela `silver.tourism_providers` pode estar vazia até a
      ingestão ser implementada no Hub. Atenção extra (Fase 5): os
      conectores INEP e INMET do Hub existem no código, mas não estão
      publicados no catálogo nem na API — mesmo com o Hub no ar, educação e
      clima continuam indisponíveis até a publicação.
- [ ] **Flow Prefect agendado**: os flows existem e a lógica é testada, mas
      não há deployment/agendamento configurado (ver `docs/DEPLOYMENT.md`
      para os comandos de cada flow).
- [ ] **CI**: `.github/workflows/ci.yml` existe localmente, mas precisa de
      upload manual (GitHub App sem permissão Workflows).
- [ ] **Desempenho em produção**: os números medidos são com Hub mockado e
      SQLite em memória (p95 < 0,1 s). Medir de novo contra o Hub real e
      Postgres com `scripts/bench.py` antes de divulgar qualquer número.

## Pós-Fase 8 (próximos passos — ver `docs/ROADMAP.md`)

1. Abrir a PR única (Fases 1–8) e subir o `.github/workflows/ci.yml`
   manualmente.
2. Validar o consumo real do Data Hub (checklist em
   `docs/DATA_HUB_INTEGRATION.md`).
3. Validar Docker + Postgres 16 (+ PostGIS, se for implementar geoespacial
   próprio) no ambiente de deploy.
4. Publicação INEP/INMET no catálogo do Hub (desbloqueia educação e clima),
   ingestão Cadastur (desbloqueia turismo), Fase 08 do Hub (CAGED/RAIS —
   desbloqueia emprego/empresas), Ribeira Readiness, Rota Universitária,
   Ribeira Sustain.
5. Exportação CSV/PDF de relatórios; agendamento dos flows Prefect.
