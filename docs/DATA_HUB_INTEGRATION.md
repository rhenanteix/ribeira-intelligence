# Integração com o Ribeira Data Hub

Fonte primária de dados territoriais: `rhenanteix/data-hub-ribeira`
(Python >= 3.12, FastAPI, SQLAlchemy asyncio, Prefect 2.x).
O Intelligence **nunca** acessa o banco do Hub diretamente — só via API.

## Endpoints VERIFICADOS no código do Data Hub

Verificação feita por leitura do código-fonte do Hub (routers em
`src/ribeira_data_hub/api/routers/`). O README do Hub diverge do código em
pelo menos um ponto (ver abaixo) — **o código é a fonte de verdade**.

| Método | Endpoint (código) | Uso no Intelligence |
|---|---|---|
| GET | `/health/live` | `DataHubClient.health_check()` |
| GET | `/health/ready` | (não usado na Fase 1; `/health/live` basta) |
| GET | `/api/v1/municipalities?uf=&name=` | `list_municipalities()` |
| GET | `/api/v1/municipalities/{code}` | `get_municipality()` |
| GET | `/api/v1/municipalities/{code}/indicators?indicator=&period=` | `get_municipality_indicators()` |
| GET | `/api/v1/municipalities/compare?municipalities=3542602,3514809&indicators=&period=&period_policy=latest_common` | `compare_municipalities()` |
| GET | `/api/v1/municipalities/compare/metadata?municipalities=` | (não usado na Fase 1) |
| GET | `/api/v1/indicators` | `list_indicators()` (catálogo p/ cobertura) |
| GET | `/api/v1/indicators/{code}/observations` | `get_indicator_observations()` |
| GET | `/api/v1/indicators/{code}/history?territory=&limit=` (1–1000) | `get_indicator_history()` |
| GET | `/api/v1/indicators/{code}/metadata` | `get_indicator_metadata()` |
| GET | `/api/v1/indicators/{code}/derived?territory=` | (não usado na Fase 1) |
| GET | `/api/v1/municipalities/{code}/summary` | `get_municipality_summary()` (Fase 3) |
| GET | `/api/v1/municipalities/{code}/tourism/summary` | `get_tourism_summary()` (Fase 3) |
| GET | `/api/v1/municipalities/{code}/tourism-profile` | `get_tourism_profile()` (Fase 3) |
| GET | `/api/v1/municipalities/{code}/economy/summary` | `get_economy_summary()` (Fase 3) |
| GET | `/api/v1/municipalities/{code}/demography/summary` | `get_demography_summary()` (Fase 3) |
| GET | `/api/v1/municipalities/{code}/derived-indicators` | `get_derived_indicators()` (Fase 3) |
| GET | `/api/v1/municipalities/{code}/economic-profile` | (verificado na Fase 3, ainda não usado) |
| GET | `/api/v1/geo/municipalities/{code}/geometry?simplified=` | `get_municipality_geometry()` (Fase 5) |
| GET | `/api/v1/geo/municipalities/{code}/neighbors` | `get_municipality_neighbors()` (Fase 5) |
| GET | `/api/v1/geo/municipalities/{code}/spatial-indicators?indicator=&period=` | `get_spatial_indicators()` (Fase 5) |
| GET | `/api/v1/geo/municipalities/{code}/centroid` e `/bbox` | (verificados na Fase 5, não usados — já vêm na geometria) |
| GET | `/api/v1/geo/regional-groups` | (verificado na Fase 5, não usado) |

## Conectores que existem no código, mas NÃO estão publicados (Fase 5)

Verificado em 2026-12-05, em `src/ribeira_data_hub/connectors/domain/`:

- **INEP** (`inep_education`, CKAN `dadosabertos.inep.gov.br`): datasets
  `school_census`, `enem_microdata`, `ideb`, `higher_education_census`,
  `basic_education_assessment`, `school_infrastructure`, `teacher_census`;
  `collect()` implementado; destino `domain.education_inep`. NÃO está no
  catálogo `DATASETS` nem é exposto por nenhum endpoint da API — por isso o
  Intelligence não consome nenhum indicador educacional via contrato.
- **INMET** (`inmet_weather`, `apitempo.inmet.gov.br`): estações, histórico
  diário/horário, previsão, alertas; `collect()` implementado; destino
  `domain.weather_inmet`. Também NÃO está no catálogo nem na API.
- Consequência: publicar INEP/INMET no catálogo (e nas rotas de
  indicadores/resumo) é o que desbloquearia educação e clima — não escrever
  conector novo. Detalhes em `docs/EDUCATION_INTELLIGENCE.md` e
  `docs/ENVIRONMENTAL_INTELLIGENCE.md`.

## Geoespacial e pontos de interesse (Fase 6)

Verificado em 2026-12-05, no código do Hub:

- Router `geospatial` (`src/ribeira_data_hub/api/routers/geospatial.py`):
  `GET /api/v1/geo/municipalities/{code}/geometry?simplified=` (retorna
  `territory_code`, `territory_name`, `uf`, `geometry`/`geometry_simplified`
  via `ST_AsGeoJSON`, `area_km2`, `centroid`, `bbox`),
  `/neighbors`, `/spatial-indicators`, `/centroid`, `/bbox`,
  `/regional-groups`. O router **não declara o CRS**: as coordenadas vêm de
  `ST_AsGeoJSON` em longitude/latitude (padrão da malha do IBGE) — o
  Intelligence as trata como EPSG:4326 e valida os intervalos.
- `silver.tourism_providers` (migração 0002 do Hub): colunas `provider_key`,
  `name`, `category`, `municipality_code`, `status`, `reference_date`,
  `run_id` — **nenhuma coluna de latitude/longitude**. Por isso nenhum
  prestador é georreferenciável pelo contrato atual; o endpoint
  `/geo/{ibge}/points-of-interest` retorna nome/categoria sem geometria.

## Divergência README x código do Hub (compare)

O README do Hub diz `?codes=`, mas o código usa **`?municipalities=`**. O
cliente usa `municipalities=` (há teste que trava esse comportamento:
`tests/unit/test_client.py::test_compare_uses_municipalities_param_not_codes`).

## Correção de auditoria (Fase 3)

As Fases 1–2 verificaram só o router `municipalities` do Hub e registraram
incorretamente que `/derived-indicators`, `/economic-profile` e
`/tourism-profile` não existiam. Na auditoria da Fase 3, o router `summary`
(`src/ribeira_data_hub/api/routers/summary.py`) foi lido e **esses endpoints
existem** — leem `silver.tourism_providers`, `silver.observations` e
`gold.derived_indicators`. O cliente passou a usá-los (tabela acima).

## Cadastur: catálogo sim, ingestão ainda não

O catálogo tem as 4 contagens Cadastur (ver `docs/TOURISM_INTELLIGENCE.md`),
mas o conector Cadastur do Hub (`connectors/cadastur.py`) tem `collect()`
retornando `[]` (stub): só `health()` e `discover_metadata()` (CKAN
`dados.turismo.gov.br`) estão implementados. Por isso `silver.tourism_providers`
pode estar vazia mesmo com o endpoint existindo — lista vazia é tratada como
dado indisponível, nunca como zero prestadores.

## Routers não verificados em detalhe

Os routers `summary` e `datasets` foram verificados na Fase 3 (o primeiro é
usado pelo cliente; o segundo, lido, mas ainda sem uso). Seguem sem verificação
detalhada: `sources`, `geospatial`, `quality`, `governance`, `access`,
`integration`, `auth` e `v2`. Se forem usados no futuro, verificar o código
antes de escrever o contrato (mesmo procedimento desta tabela).

## Comportamento do cliente (`clients/data_hub/client.py`)

- **Timeout**: configurável, padrão 30 s (`DATA_HUB_TIMEOUT`).
- **Retry**: backoff exponencial (1 s, 2 s, 4 s…) **só** para 429 e 5xx;
  máximo `DATA_HUB_MAX_RETRIES` (padrão 3). 404 não é retentado.
- **Rate limit**: 429 respeita o header `Retry-After` quando presente; após
  esgotar os retries, vira `DataHubRateLimited` (HTTP 502 no Intelligence).
- **Erros de rede/timeout**: viram `DataHubUnavailable` (HTTP 502).
- **404 do Hub**: vira `DataHubNotFound` (HTTP 404 no Intelligence).
- **Resposta não-JSON**: vira `DataHubError` (HTTP 502).
- **Cache**: em memória, TTL configurável (`DATA_HUB_CACHE_TTL_SECONDS`,
  padrão 300 s), só para GETs bem-sucedidos.
- **Circuit-breaker**: após 5 falhas consecutivas, o circuito abre por 60 s e
  as chamadas falham rápido com `DataHubUnavailable`.
- **Logging**: estruturado em JSON, com request-id; a API key nunca é logada.
- **`trust_env=False`**: o cliente httpx não herda proxy do ambiente (o
  `NO_PROXY` da infra continha IPv6 entre colchetes que quebrava o parse do
  httpx — descoberto nos testes).

## Configuração

```env
DATA_HUB_BASE_URL=http://localhost:8000
DATA_HUB_API_KEY=
DATA_HUB_TIMEOUT=30
DATA_HUB_MAX_RETRIES=3
DATA_HUB_CACHE_TTL_SECONDS=300
```

## Checklist de validação contra o Hub real (Fase 8)

Quando houver um servidor do Hub no ar, validar nesta ordem (apontar
`DATA_HUB_BASE_URL` para ele e rodar o checklist — nada disso foi possível
neste ambiente, sem Hub rodando):

1. `GET /health/live` do Hub responde `{"status": "ok"}`.
2. `GET /api/v1/system/integrations/status` do Intelligence mostra
   `reachable: true` e `recent_error_rate: 0`.
3. `GET /api/v1/territorial/3542602/profile` devolve população e PIB reais
   (comparar com o valor que o Hub devolve em
   `GET /api/v1/municipalities/3542602/indicators`).
4. `GET /api/v1/indicators` do Hub lista os 19 códigos do catálogo
   (`docs/INDICATORS.md`) — qualquer código novo ou ausente deve ser
   registrado aqui antes de mudar o cliente.
5. `GET /api/v1/territorial/regions/vale-do-ribeira/overview` retorna os 22
   municípios (a lista do Hub diz 23 no cabeçalho — conferir).
6. Turismo: `GET /api/v1/tourism/3542602/overview` — se `total_providers`
   vier `null`, verificar se `silver.tourism_providers` tem linhas no Hub
   (o `collect()` Cadastur é stub; sem ingestão, a tabela fica vazia).
7. `POST /api/v1/insights/generate` com `{"municipalities": ["3542602"]}`
   gera insights com evidências reais; conferir um insight de crescimento
   contra a série do Hub (`GET /api/v1/indicators/{code}/history`).
8. `GET /api/v1/scores/3542602` calcula Economic e Territorial Development
   com cobertura ≥ 60% (os demais continuam `unavailable` até as fontes).
9. Rodar a suíte de contrato: `pytest tests/integration/test_hub_contract.py`
   — ela cobre **todos** os métodos do cliente contra o stub; contra o Hub
   real, o equivalente é o checklist acima (o stub não substitui o Hub).

## Sem servidor do Hub durante a Fase 1

Não havia servidor do Data Hub rodando neste ambiente, então **nenhum dado
real foi consumido** nesta fase. O comportamento com o Hub fora foi verificado
de duas formas:

1. Testes com `httpx.MockTransport` (cliente) e cliente falso (API).
2. Smoke com uvicorn apontando para um Hub inalcançável: `/health` 200,
   `/ready` `not_ready` (banco fora + Hub fora), `/api/v1/system/integrations/status`
   `reachable: false`, `/api/v1/territorial/3542602/profile` 502
   `data_hub_unavailable` — sem inventar dados.

Quando o Hub estiver no ar, basta apontar `DATA_HUB_BASE_URL` para ele; os
endpoints de territorial/data-quality passam a devolver dados reais.
