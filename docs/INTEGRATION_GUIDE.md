# Guia de integração — consumindo o Ribeira Intelligence (Fase 8)

Contrato para a plataforma Ribeira Connect (frontend) e outros consumidores.
A API é versionada em `/api/v1`; mudanças incompatíveis ganham `/api/v2`.

## Base e autenticação

- Base URL: a do deploy (local: `http://localhost:8001`).
- Leituras (`GET`): públicas por padrão, sem chave. Se o deploy configurar
  `API_READ_KEY`, passe `X-API-Key: <chave>` em todas as leituras.
- Escritas (`POST .../generate`, `POST /system/refresh-availability`,
  `POST /scores/calculate`): exigem `X-API-Key` com escopo de escrita
  (`API_WRITE_KEY` ou `API_KEY` legada). Sem chave configurada no servidor,
  o modo é aberto (só em desenvolvimento).
- Respostas de auth: 401 `API key ausente ou sem escopo para esta operação.`
- Rate limit: 300 req/min por IP (429 com envelope de erro).

## Envelope de resposta

Sucesso: o corpo é o recurso pedido, sempre com `source` (origem dos dados)
e, nas análises, `methodology` + `limitations`.

Erro (sempre o mesmo formato):

```json
{"error": {"code": "data_hub_unavailable", "message": "Ribeira Data Hub indisponível no momento"}}
```

Códigos que o frontend deve tratar:

| Código | HTTP | Significado / o que fazer |
|---|---|---|
| `invalid_ibge_code` | 422 | IBGE deve ter 7 dígitos — validar no formulário |
| `data_hub_unavailable` | 502 | Hub fora — mostrar "dados temporariamente indisponíveis" e tentar de novo |
| `data_hub_not_found` | 404 | Recurso inexistente no Hub |
| `data_hub_rate_limited` | 502 | Limite do Hub — aguardar e tentar de novo |
| `rate_limited` | 429 | Limite do Intelligence — aguardar |
| `internal_error` | 500 | Erro inesperado — registrar o `X-Request-ID` da resposta |

Toda resposta traz o header `X-Request-ID` — inclua-o em relatórios de bug.

## Dado ausente: como ler

Um indicador sem dados **nunca** vem como 0. Vem como:

```json
{"indicator": "formal_employment", "value": null, "status": "unavailable",
 "reason": "not_in_data_hub_catalog",
 "required_sources": ["CAGED", "RAIS"]}
```

Regra do frontend: `value === null` + `status === "unavailable"` → mostrar
"indisponível" com o motivo e as fontes necessárias — nunca 0, nunca gráfico
vazio sem explicação. `GET /api/v1/gaps/{ibge}` resume, por dimensão, o que
existe e o que falta.

## Principais recursos (resumo — ver `docs/API_REFERENCE.md`)

- **Territorial**: `GET /api/v1/territorial/municipalities`,
  `/{ibge}/profile`, `/{ibge}/indicators`, `/{ibge}/history?indicator=`,
  `/{ibge}/diagnosis`, `/regions/vale-do-ribeira/overview` (22 municípios).
- **Benchmark**: `POST /api/v1/benchmark/compare` (máx. 50 municípios e
  50 indicadores por requisição), `GET /api/v1/benchmark/rankings`.
- **Econômico / turismo / empresas / educação / ambiental**: um módulo por
  dimensão, com os mesmos padrões de disponibilidade.
- **Scores**: `GET /api/v1/scores/catalog`, `/{ibge}`, `/{ibge}/{index_id}`,
  `/{index_id}/methodology` — escala 0–100, relativa à região; índice sem
  cobertura mínima (60%) vem `unavailable`.
- **Geo**: `GET /api/v1/geo/{ibge}/boundaries` (GeoJSON, EPSG:4326),
  `/points-of-interest`, `/density`, `/services`, `/heatmap`, `/coverage`.
- **Insights / oportunidades**: `GET /api/v1/insights` (filtros
  municipality/category/type/severity/status), `/{id}`,
  `/municipalities/{ibge}` — e os equivalentes em `/opportunities`.
  A geração é `POST .../generate` (com chave de escrita).
- **Forecasts**: `GET /api/v1/forecasts`, `/municipalities/{ibge}`,
  `/{id}` — pontos previstos trazem `kind: "predicted"`; observados,
  `kind: "observed"`. Nunca misture os dois num gráfico sem distinguir.
- **Reports**: `GET /api/v1/reports/templates`, `POST /generate` (assíncrono:
  crie e consulte `GET /{id}/status` até `completed`), `GET /{id}`,
  `GET /{id}/download` (JSON por enquanto; CSV/PDF depois).

## Versionamento e compatibilidade

- A API é `/api/v1`. Campos novos podem ser adicionados sem aviso; campos
  existentes não são removidos nem renomeados dentro de `/api/v1`.
- Metodologias de índices e insights são versionadas
  (`2026-12-05-v1`); mudar pesos ou limiares exige nova versão — o frontend
  deve exibir a versão da metodologia junto ao número.
- Paginação: os endpoints de lista atuais não paginam (listas pequenas:
  municípios, insights por município). Se um dia paginarem, o contrato será
  `?limit=&offset=` com `count` no corpo — documentado aqui antes de mudar.

## Operação (para quem integra)

- Saúde: `GET /health` (liveness) e `GET /ready` (`ready`/`degraded`/
  `not_ready` com componentes). `GET /metrics` é Prometheus (restrito na rede).
- O frontend **não** deve chamar o Data Hub diretamente — o Intelligence é
  a única porta de entrada de inteligência; o Hub é fonte primária do
  Intelligence, não do frontend.
