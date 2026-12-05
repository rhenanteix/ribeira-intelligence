# Operações — runbook do Ribeira Intelligence (Fase 8)

Como operar a API em produção: o que monitorar, o que fazer quando algo cai,
como rodar migrations e como rotacionar chaves. Ver também `docs/SECURITY.md`
e `docs/DEPLOYMENT.md`.

## Endpoints operacionais

| Endpoint | Para que serve | O que significa |
|---|---|---|
| `GET /health` | Liveness (não depende de nada) | 200 = processo no ar |
| `GET /ready` | Readiness | `ready` (banco + migrations + Hub ok), `degraded` (banco ok, Hub ou migrations com problema), `not_ready` (banco fora) |
| `GET /api/v1/system/readiness` | Mesmo que `/ready` | Idem |
| `GET /api/v1/system/integrations/status` | Saúde do Data Hub | `reachable`, `latency_ms`, `total_calls`, `error_count`, `recent_error_rate` |
| `GET /metrics` | Métricas Prometheus | Contadores por rota/status, histograma de latência, chamadas ao Hub, operações de escrita |

## O que monitorar (alertas sugeridos)

- **`/health` != 200 por 2 min** → processo caiu; reiniciar o serviço.
- **`/ready` = `not_ready`** → banco fora (ver abaixo).
- **`/ready` = `degraded` por mais de 15 min** → Hub fora ou migrations
  pendentes; verificar `components` no corpo da resposta.
- **`recent_error_rate` do Hub > 20% em 5 min** → o Hub está instável;
  o circuit-breaker do cliente abre após 5 falhas consecutivas (60 s) e os
  endpoints passam a responder 502 `data_hub_unavailable` rápido.
- **`ribeira_http_requests_total{status="5xx"}` subindo** → erro interno;
  ver logs com o `X-Request-ID` da resposta.
- **Latência p95 (`ribeira_http_request_duration_seconds`) acima de 5 s**
  nas rotas de região (`/regions/.../overview`, `/scores`, `/geo/.../coverage`)
  → o Hub está lento; as chamadas têm timeout de 30 s e retry com backoff.

## Quando o Data Hub cai

Sintoma: endpoints retornam 502 `data_hub_unavailable`, `/ready` fica
`degraded`, `integrations/status` mostra `reachable: false`.

1. Confirme no Hub (`GET <DATA_HUB_BASE_URL>/health/live`).
2. Não há nada a "consertar" no Intelligence: leituras do banco próprio
   (insights, oportunidades, forecasts e relatórios já gerados) continuam
   funcionando — só as consultas ao vivo falham.
3. O circuit-breaker evita sobrecarregar o Hub quando ele voltar: após 60 s
   ele tenta de novo. Não reinicie a API por causa do Hub.
4. Quando o Hub voltar, o próximo `/ready` volta a `ready` sozinho.

## Quando o banco cai

Sintoma: `/ready` = `not_ready`, `components.database.status = "unavailable"`.

1. Verifique o Postgres (`pg_isready`, logs do container/serviço).
2. Endpoints de leitura ao Hub que não usam o banco (perfil, indicadores,
   benchmark) continuam respondendo; os que leem o banco próprio (insights,
   relatórios, forecasts) retornam 500.
3. Recupere o Postgres e reinicie a API se necessário (o pool usa
   `pool_pre_ping`, então conexões mortas são descartadas).

## Migrations pendentes

Sintoma: `/ready` = `degraded`, `components.migrations.status = "unavailable"`,
detalhe "rode alembic upgrade head".

```bash
alembic upgrade head        # aplica até o head (0007_phase7)
alembic current             # revisão aplicada
alembic history             # cadeia de revisões
```

Nunca edite uma migration já aplicada em produção — crie uma nova revisão.
O `downgrade base` existe, mas em produção prefira corrigir para frente.

## Rotação da API key

Ver `docs/SECURITY.md` (seção "Rotação de chaves"). Resumo: configure a nova
chave no ambiente, confirme um generate com ela, remova a antiga e reinicie.

## Limpeza de dados

- **Insights/oportunidades**: expiram por status (`expired` após 90 dias de
  TTL informativo); a limpeza física é manual (`DELETE FROM insights WHERE
  status = 'expired'` — faça backup antes).
- **Forecasts/reports**: histórico rastreável, sem apagamento automático.
- **Cache do Data Hub**: em memória por processo, TTL 300 s; reiniciar a API
  limpa o cache. Não há invalidação manual.
- **Logs**: JSON em stdout — retenção é do agregador de logs, não da API.

## Deploy e rollback

Ver `docs/DEPLOYMENT.md`. Rollback: volte a imagem/branch anterior e rode
`alembic upgrade head` (as migrations são aditivas; não há `downgrade`
automático no deploy).

## Limites conhecidos (não são bugs)

- Rate limit: 300 req/min por IP, em memória **por processo** (cada réplica
  conta separado).
- Timeout do Hub: 30 s por chamada; retry até 3 vezes com backoff.
- Circuit-breaker: abre após 5 falhas consecutivas, por 60 s.
- `/metrics` é em memória por processo — some as réplicas no Prometheus.
- Flows Prefect existem, mas **sem deployment/agendamento** — ver
  `docs/DEPLOYMENT.md` para agendar.
