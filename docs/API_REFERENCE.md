# Referência da API — Ribeira Intelligence (Fase 8)

Base: `http://localhost:8001` · Docs interativas: `/docs` · OpenAPI: `/openapi.json`

Envelope de erro (todos os erros): `{"error": {"code": "...", "message": "..."}}`
Toda resposta inclui o header `X-Request-ID`.

Autenticação (Fase 8, ver `docs/SECURITY.md`): leituras públicas por padrão;
escritas (`POST .../generate`, `/refresh-availability`, `/calculate`) exigem
`X-API-Key` com escopo de escrita (`API_WRITE_KEY` ou `API_KEY` legada).
Rate limit: 300 req/min por IP (429). Listas em corpos: máx. 50 itens.

## Sistema

### GET /health
Liveness. Não depende de banco nem do Hub.

```json
{"status": "ok", "service": "ribeira-intelligence", "version": "0.1.0"}
```

### GET /metrics
Métricas Prometheus (contadores por rota/status, histograma de latência,
chamadas ao Data Hub, operações de escrita). Sem autenticação por padrão —
restringir na rede em produção (ver `docs/SECURITY.md`).

### GET /ready
Readiness. `status`: `ready` | `degraded` (banco ok, Hub fora ou migrations
pendentes) | `not_ready` (banco fora).
`components.database`, `components.migrations` e `components.data_hub`
detalham cada dependência.

### GET /api/v1/system/integrations/status
Status ao vivo do Data Hub (sem expor credenciais), com contadores do
cliente: `total_calls`, `error_count`, `recent_error_rate`, `last_latency_ms`.

```json
{"data_hub_base_url": "http://localhost:8000", "reachable": true, "status": "ok",
 "latency_ms": 12.4, "checked_at": "2026-12-05T05:41:30Z", "detail": null,
 "total_calls": 42, "error_count": 0, "recent_error_rate": 0.0, "last_latency_ms": {}}
```

### GET /api/v1/system/readiness
Mesmo conteúdo do `/ready`, sob o prefixo `/api/v1`.

### POST /api/v1/system/refresh-availability
Dispara o refresh de disponibilidade (mesma lógica do flow Prefect) e grava
snapshots + run no banco próprio. Protegido por `X-API-Key` com escopo de
escrita (ver acima). Query opcional: `?ibge_codes=3542602&ibge_codes=3514809`
(padrão: Registro e Eldorado).

## Territorial

### GET /api/v1/territorial/municipalities
Query: `?uf=SP&name=Registro`. Retorna `{items, count, source}`.

### GET /api/v1/territorial/{ibge_code}/profile
Perfil consolidado: dados do município + indicadores + contagem de
disponíveis/indisponíveis. IBGE inválido → 422 `invalid_ibge_code`;
município inexistente no Hub → 404 `data_hub_not_found`; Hub fora → 502
`data_hub_unavailable`.

### GET /api/v1/territorial/{ibge_code}/indicators
Query: `?indicator=&period=`. Cada indicador: `value` (null quando ausente),
`unit`, `reference_period`, `source`, `status` (`available` | `unavailable` |
`stale` | `partial`), `reason`, `required_sources`.

Exemplo de indicador indisponível:

```json
{"indicator": "hotel_occupancy_rate", "municipality_code": "3542602", "value": null,
 "status": "unavailable", "reason": "insufficient_source_data",
 "required_sources": ["accommodation_partners", "municipal_tourism_surveys"]}
```

### GET /api/v1/territorial/{ibge_code}/history?indicator={code}&limit=100
Série histórica. `limit` 1–1000. Série vazia → `status: "empty"`, `count: 0`
(não é erro).

## Qualidade de dados

### GET /api/v1/data-quality/municipalities/{ibge_code}
### GET /api/v1/system/data-availability?ibge_code={code}
Cobertura: catálogo de indicadores do Hub x o que existe para o município.

```json
{"municipality_code": "3542602", "total_indicators": 4, "available": 2,
 "unavailable": 2, "coverage": 0.5, "items": [...], "checked_at": "...",
 "source": {"source": "ribeira-data-hub"}}
```

`coverage` é null quando o catálogo está vazio.

## Territorial (Fase 2)

### GET /api/v1/territorial/{ibge_code}/diagnosis
Diagnóstico municipal: evolução populacional e do PIB (análises de série com
metodologia, CAGR, tendência e limitações), densidade (população / área, ou o
indicador `population_density`) e snapshot econômico. Distribuição etária,
renda, infraestrutura e serviços públicos não têm indicador no catálogo — vão
para `gaps` com as fontes necessárias.

### GET /api/v1/territorial/regions/{region_id}/overview
Panorama de uma região definida por lista explícita de IBGEs. Hoje só existe
`vale-do-ribeira` (22 municípios, ver `docs/INDICATORS.md`); região
desconhecida → 404 `region_not_found`. Devolve, por indicador
(`population_estimate`, `municipality_gdp`, `municipality_gdp_per_capita`),
valores, ranking, percentis e desvio vs média regional (mesma lógica do
benchmark).

## Benchmark (Fase 2)

### POST /api/v1/benchmark/compare
```json
{"municipalities": ["3542602", "3514809"],
 "indicators": ["population_estimate", "municipality_gdp_per_capita"],
 "reference_year": 2024,
 "normalization": "none"}
```
`normalization`: `none` | `min_max` | `z_score`. `reference_year` opcional —
sem ele, usa o período comum mais recente. IBGE inválido → 422
`invalid_ibge_code`; normalização inválida → 422 `invalid_normalization`.

Por indicador, a resposta traz: `values` (por município),
`normalized_values`, `ranking` (só se todos têm valor no mesmo período),
`percentiles`, `regional_mean`, `deviations_from_mean` e, para
`municipality_gdp`, `per_capita_values`. `status`: `available` | `partial` |
`unavailable` | `incompatible_periods` (sem período comum — sem ranking).
Indicador fora do catálogo (ex.: `formal_employment`) volta `unavailable`
com as fontes necessárias, sem quebrar a comparação dos demais.

### GET /api/v1/benchmark/rankings?indicator={code}&municipalities=3542602,3514809&reference_year=
Ranking de um indicador, com `rank`, `value`, `percentile` e
`deviation_from_mean` por município.

## Econômico (Fase 2)

Só indicadores reais do catálogo (ver `docs/INDICATORS.md`). Valores
monetários nominais, sem deflação.

### GET /api/v1/economic/{ibge_code}/overview
PIB, PIB per capita, população, participação setorial (VAB) e HHI de
concentração (0–10000; <1500 baixa, 1500–2500 moderada, >2500 alta), com
`methodology`, `limitations` e a lista `unavailable` (emprego/empresas).

### GET /api/v1/economic/{ibge_code}/sectors
Mesmo conteúdo do overview, focado na distribuição setorial.

### GET /api/v1/economic/{ibge_code}/trends
Análises de série (PIB, PIB per capita, população) com estatísticas,
variação, CAGR, média móvel, outliers e tendência. Inclui
`correlation_gdp_population` (Pearson/Spearman) com o aviso explícito de que
**correlação não implica causalidade**.

### GET /api/v1/economic/{ibge_code}/opportunities
Hipóteses com evidências, indicadores e limitações (ex.: HHI > 2500 =>
hipótese de diversificação). Prioridade máxima `medium`; nunca recomendação
categórica de investimento. Sem evidências suficientes, a lista vem vazia com
a limitação registrada.

### GET /api/v1/economic/{ibge_code}/employment
### GET /api/v1/economic/{ibge_code}/businesses
Sem dados reais: retornam `status: "unavailable"` com os indicadores
ausentes e as fontes necessárias (CAGED/RAIS/CNPJ). O Hub planeja a
integração CAGED/RAIS na Fase 08 dele.

## Turismo (Fase 3)

Só os 4 indicadores Cadastur reais (ver `docs/TOURISM_INTELLIGENCE.md`).
Demanda, perfil e sustentabilidade não têm fonte — retornam `unavailable`.

### GET /api/v1/tourism/{ibge_code}/overview
Total de prestadores, prestadores por 1.000 habitantes, participação por
categoria, nº de prestadores detalhados (`silver.tourism_providers`) e a
lista `unavailable` (ocupação, demanda, perfil, sustentabilidade...).

### GET /api/v1/tourism/{ibge_code}/supply
Oferta por categoria: hospedagem, alimentação e agências de viagem, com
participação no total e por 1.000 habitantes.

### GET /api/v1/tourism/{ibge_code}/demand
Sempre `status: "unavailable"`: demanda observada, interesse digital e fluxo
registrado são `null`. A oferta não é usada como proxy de demanda e
buscas/cliques nunca são tratados como visitas.

### GET /api/v1/tourism/{ibge_code}/seasonality
Sazonalidade do total de prestadores — só com série mensal elegível (≥ 12
meses distintos). Com série anual, retorna `unavailable` com o critério.

### GET /api/v1/tourism/{ibge_code}/visitor-profile
### GET /api/v1/tourism/{ibge_code}/sustainability
Sem dados reais: retornam `status: "unavailable"` com os indicadores
ausentes e as fontes necessárias (pesquisas via QR Code, Ribeira Sustain...).

### GET /api/v1/tourism/{ibge_code}/accommodation
Prestadores de hospedagem, participação e por 1.000 habitantes. Capacidade
(leitos) e ocupação: `unavailable`.

### GET /api/v1/tourism/{ibge_code}/opportunities
Hipóteses com evidências (ex.: densidade de oferta < 1 prestador/1.000 hab.).
Prioridade máxima `medium`; sem evidências, lista vazia com limitação.

## Empresas (Fase 3)

### GET /api/v1/business/{ibge_code}/overview
### GET /api/v1/business/{ibge_code}/segments
VAB setorial e HHI (reaproveitando a Fase 2). Segmentos = setores do VAB,
**não** empresas por CNAE — a limitação está explícita na resposta.
Empresas/CNAE, digital e formalização: `unavailable`.

### GET /api/v1/business/{ibge_code}/digital-maturity
### GET /api/v1/business/{ibge_code}/training-needs
Sem dados reais: retornam `status: "unavailable"`. Maturidade digital e
capacitação dependem do Ribeira Readiness (contrato em
`docs/TOURISM_INTELLIGENCE.md`).

### GET /api/v1/business/{ibge_code}/market-gaps
### GET /api/v1/business/{ibge_code}/opportunities
Lacunas de mercado como hipóteses com evidências (ex.: HHI > 2500 =>
concentração setorial). Sem CNAE, mercados pouco atendidos não podem ser
medidos — a limitação está registrada.

## Lacunas (Fase 3, ampliada na Fase 5)

### GET /api/v1/gaps/{ibge_code}
Por dimensão (turismo, empresas, economia, educação, ambiental):
indicadores com dados, os ausentes e as fontes prioritárias para integrar.
Cobertura = fração de indicadores da dimensão com dados. Educação e
ambiental têm cobertura 0 até INEP/INMET serem publicados ou MapBiomas/
SNUC/ANA/SNIS integrados.

## Educação (Fase 5)

Nenhum indicador educacional no catálogo do Hub (ver
`docs/EDUCATION_INTELLIGENCE.md`): os endpoints retornam disponibilidade,
cobertura e fontes — nunca valor inventado.

### GET /api/v1/education/{ibge_code}/overview
`status: "unavailable"`, cobertura 0, população estimada como contexto e o
contrato esperado da Rota Universitária. Com o Hub fora: 502.

### GET /api/v1/education/{ibge_code}/institutions
### GET /api/v1/education/{ibge_code}/courses
Sempre `status: "unavailable"` com os indicadores ausentes e as fontes
necessárias (INEP, e-MEC).

### GET /api/v1/education/{ibge_code}/opportunities
Lista vazia + limitações: sem instituições, cursos ou prazos, nenhuma
oportunidade pode ser formulada.

### GET /api/v1/education/{ibge_code}/skills-gap
Sempre `status: "unavailable"`: oferta (`supply_side`) e demanda
(`demand_side`) são `null` com os motivos — o gap nunca é estimado a partir
de um lado só.

## Meio ambiente (Fase 5)

Nenhum indicador ambiental no catálogo do Hub (ver
`docs/ENVIRONMENTAL_INTELLIGENCE.md`). O overview traz contexto territorial
real do router geospatial do Hub (geometria, área, centróide, bbox,
vizinhos) — que não é diagnóstico ambiental.

### GET /api/v1/environmental/{ibge_code}/overview
`status: "partial"`: área (km²), centróide, bbox, vizinhos e indicadores
espaciais (`gold.spatial_indicators`, geralmente vazios) + os 8 indicadores
ambientais ausentes. Tolera falha do Hub na geometria (área `null`, sem 502).

### GET /api/v1/environmental/{ibge_code}/land-use
### GET /api/v1/environmental/{ibge_code}/protected-areas
### GET /api/v1/environmental/{ibge_code}/water
### GET /api/v1/environmental/{ibge_code}/sustainability
Sempre `status: "unavailable"` com os indicadores ausentes e as fontes
necessárias (MapBiomas, SNUC/ICMBio, ANA, SNIS, INMET, Ribeira Sustain).
Nenhum diagnóstico ambiental conclusivo sem dados.

## Insights (Fase 4)

Insights gerados por regras determinísticas versionadas (`2026-12-05-v1` —
ver `docs/INSIGHTS_METHODOLOGY.md`). Cada insight tem evidências, metodologia
e limitações. Leitura no banco próprio: sem geração prévia, a lista vem vazia
com uma nota indicando o generate.

### GET /api/v1/insights
Filtros: `municipality_code`, `category` (economic | tourism | territorial |
business | education | environmental), `type` (growth | decline | trend |
opportunity | attention | concentration | significant_change |
information_gap | stability | anomaly), `severity` (low | medium | high),
`status` (active | superseded | expired — padrão: active). Ordenado por
severidade, depois mais recente.

### GET /api/v1/insights/municipalities/{ibge_code}
Insights ativos de um município.

### GET /api/v1/insights/{insight_id}
Um insight pelo UUID. 404 se inexistente, 422 se o id não for UUID.

### POST /api/v1/insights/generate
Corpo: `{"municipalities": ["3542602"]}` (padrão: Registro e Eldorado).
Protegido por `X-API-Key` quando `API_KEY` está configurada (401 sem ela).
Regenera os insights: conteúdo igual não duplica; conteúdo diferente cria
nova versão e marca a anterior como `superseded`; condição que sumiu vira
`expired`. Responde com as contagens (gerados, substituídos, expirados).
Com o Hub fora: 502 `data_hub_unavailable`.

## Oportunidades (Fase 4)

Oportunidades territoriais: hipóteses com evidências, recomendações (passos
de investigação), entidades potencialmente beneficiadas e critérios. Prioridade
máxima `medium` — nunca ordem de investimento. Categorias sem evidência
(educação, qualificação, transformação digital, infraestrutura,
sustentabilidade) aparecem em `unavailable` na listagem.

### GET /api/v1/opportunities
Filtros: `municipality_code`, `category` (tourism | economic_development |
entrepreneurship | education | qualification | digital_transformation |
infrastructure | sustainability), `priority`, `status` (padrão: active).

### GET /api/v1/opportunities/municipalities/{ibge_code}
Oportunidades ativas de um município.

### GET /api/v1/opportunities/{opportunity_id}
Uma oportunidade pelo UUID. 404 se inexistente, 422 se o id não for UUID.

### POST /api/v1/opportunities/generate
Mesmo padrão do generate de insights (corpo, API key, contagens).

## Scoring (Fase 6)

Índices compostos 0–100, relativos à região de referência (Vale do Ribeira,
22 municípios), metodologia versionada `2026-12-05-v1`, pesos EXPERIMENTAIS
(ver `docs/SCORING_METHODOLOGY.md`). Leitura (GET) calcula ao vivo a partir
do Hub; `POST /calculate` persiste em `score_results` (upsert por
município+índice). Cobertura mínima ponderada de 60%: abaixo dela o índice
não é calculado (`score: null`, `status: "unavailable"`).

Hoje são calculáveis: Economic e Territorial Development. Tourism depende da
ingestão Cadastur (stub no Hub). Education, Sustainability e Business têm
cobertura 0 (zero indicadores no catálogo) e sempre retornam `unavailable`.

### GET /api/v1/scores/catalog
Os 6 índices com componentes, pesos, direções e cobertura mínima.

### GET /api/v1/scores/{index_id}/methodology
Definição completa de um índice: fórmula de normalização, pesos
experimentais, limitações. 404 se o índice não existe.

### GET /api/v1/scores/{ibge_code}
Todos os 6 índices de um município (um único fetch da região).

### GET /api/v1/scores/{ibge_code}/{index_id}
Um índice. Resposta traz `score`, `coverage`, componentes (valor bruto,
normalizado 0–1, contribuição em pontos, período de referência) e o que
falta (`unavailable`). 404 se o índice não existe, 422 se o IBGE é inválido.

### POST /api/v1/scores/calculate
Corpo: `{"municipalities": ["3542602"], "index_ids": ["ribeira-economic-index"]}`
(padrão: Registro e Eldorado, todos os índices). Protegido por `X-API-Key`
quando `API_KEY` está configurada. Responde com `calculated` e `unavailable`
(`município:índice`). Idempotente (upsert). Com o Hub fora: 502
`data_hub_unavailable`.

## Geoespacial (Fase 6)

GeoJSON em EPSG:4326 (o Hub não declara o CRS; as coordenadas vêm de
`ST_AsGeoJSON` em longitude/latitude e são validadas por intervalo). O
backend **não renderiza mapas** — devolve dados estruturados para o
frontend. Sem PostGIS próprio nesta fase (modelagem futura em
`docs/GEOSPATIAL.md`).

### GET /api/v1/geo/{ibge_code}/boundaries?simplified=
`FeatureCollection` com 1 Feature (Polygon/MultiPolygon) + área. 502
`geometry_unavailable` sem geometria no Hub; 502 `invalid_geometry` com
coordenada fora do intervalo.

### GET /api/v1/geo/{ibge_code}/points-of-interest
Prestadores Cadastur (nome/categoria) + GeoJSON dos georreferenciados.
Hoje `georeferenced_count` é 0: `silver.tourism_providers` não tem
latitude/longitude no Hub — nenhum ponto é inventado.

### GET /api/v1/geo/{ibge_code}/density
Área, população, densidade calculada (população/área), indicador
`population_density` do Hub (reportado separadamente) e prestadores/km².

### GET /api/v1/geo/{ibge_code}/services
Prestadores por categoria (Cadastur) + por km².

### GET /api/v1/geo/{ibge_code}/heatmap?weight=providers_per_1000|population_density
Pontos (centróide + peso) por município da região, prontos para mapa de
calor. Municípios sem centróide ou sem o indicador ficam em
`municipalities_without_data`. Peso inválido: 422.

### GET /api/v1/geo/{ibge_code}/coverage
Cobertura de geometria na região: quantos dos 22 municípios têm geometria
carregada, com a lista por município.

## Projeções — Forecast (Fase 7, experimental)

Projeção não é dado observado: toda resposta separa `observed` de
`predicted`. Métodos: `naive`, `moving_average`, `linear`,
`exponential_smoothing`; `arima` só por elegibilidade (sempre inelegível com
as séries atuais). Ver `docs/FORECAST_METHODOLOGY.md`.

### POST /api/v1/forecasts/generate
Body: `{"municipalities": ["3542602"], "indicator_id": "population_estimate", "horizon": 3, "method": null}`.
`method` omitido => melhor por backtest (menor RMSE). Protegido por API key
quando `API_KEY` está configurada. Hub fora: 502 `data_hub_unavailable`.
Retorna um item por município, com `status` (`completed` | `ineligible`) e
`ineligibility_reason` quando inelegível.

### GET /api/v1/forecasts?municipality_code=&indicator_id=
Lista de projeções geradas, com `forecastable_indicators` (o que é projetável
hoje e com quais métodos). Lista vazia antes de gerar, com nota.

### GET /api/v1/forecasts/municipalities/{ibge_code}?indicator_id=
Projeções de um município.

### GET /api/v1/forecasts/{forecast_id}
Uma projeção: `observed` (série limpa), `predicted` (período, valor,
intervalo inferior/superior, `kind: "predicted"`), `backtest` (MAE/RMSE/MAPE),
`methodology` e `limitations`. 404 quando inexistente; 422 com UUID inválido.

## Relatórios — Reports (Fase 7)

Relatórios em JSON estruturado (CSV/PDF depois). Ver `docs/REPORTS.md`.

### GET /api/v1/reports/templates
Os 10 templates, com dimensões e `requires_data` (false = sai como relatório
de lacunas sem dados).

### POST /api/v1/reports/generate
Body: `{"template_id": "diagnostico-municipal", "municipality_code": "3542602"}`.
`municipality_code` obrigatório, exceto `comparativo-regional` (usa os 22
municípios do Vale do Ribeira por padrão). Protegido por API key quando
configurada. Cria o relatório como `pending` e agenda a geração em
background — a resposta é imediata.

### GET /api/v1/reports/{report_id}
Relatório com `content` (só quando `completed`): resumo executivo, seções com
indicadores/séries, insights, oportunidades, metodologia, fontes, limitações
e `coverage` (fração de seções com dados).

### GET /api/v1/reports/{report_id}/status
`pending | processing | completed | failed` (+ `error` quando falhou).

### GET /api/v1/reports/{report_id}/download
Download do JSON estruturado (`Content-Disposition: attachment`,
`X-Report-Format: json`). 409 enquanto o relatório não estiver pronto.
