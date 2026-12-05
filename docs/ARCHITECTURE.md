# Arquitetura — Ribeira Intelligence (Fase 1, atualizada até a Fase 5)

> Nota: este documento nasceu na Fase 1; o diagrama abaixo mostra a
> estrutura inicial. Os módulos cresceram nas Fases 2–5: analytics,
> benchmarking, economic, tourism, business, gaps, insights, opportunities,
> education e environmental (ver `docs/DEVELOPMENT_STATUS.md`).

## Visão

Backend FastAPI (Python >= 3.12) que consome o Ribeira Data Hub via HTTP e
expõe inteligência territorial. Sem frontend, sem Commercial API.

```
                         ┌─────────────────────┐
                         │  Ribeira Data Hub   │  (fonte primária, API HTTP)
                         │  FastAPI + Postgres │
                         └──────────┬──────────┘
                                    │ httpx (retry, cache, circuit-breaker)
                         ┌──────────▼──────────┐
                         │ Ribeira Intelligence│
                         │  FastAPI            │
                         │  ├─ clients/data_hub│  DataHubClient
                         │  ├─ modules/        │  territorial, data_quality, system
                         │  ├─ domain/         │  entidades + validação IBGE
                         │  ├─ infrastructure/ │  Postgres próprio (analysis_runs,
                         │  │                    data_availability)
                         │  └─ workflows/      │  Prefect refresh-data-availability
                         └──────────┬──────────┘
                                    │ JSON / OpenAPI
                         ┌──────────▼──────────┐
                         │  Plataforma Ribeira │  (frontend, fora deste repo)
                         │  Connect            │
                         └─────────────────────┘
```

## Camadas

| Camada | Papel | Regra |
|---|---|---|
| `core/` | config (pydantic-settings), logging JSON, exceções, segurança | Nada de segredo em log |
| `clients/data_hub/` | `DataHubClient` (httpx async) | Único ponto de contato com o Hub |
| `domain/` | Entidades (`Municipality`, `Indicator`, `IndicatorObservation`) | Valor ausente = `None` + status, nunca 0 |
| `modules/territorial/` | Perfil, indicadores, histórico | Só dados que o Hub devolver |
| `modules/data_quality/` | Disponibilidade/cobertura | Catálogo x município; stale se período >= 5 anos |
| `modules/system/` | Health/ready, status da integração, refresh manual | Hub degradado não bloqueia readiness |
| `infrastructure/database/` | SQLAlchemy async 2.0, modelos próprios | Nunca o banco do Hub; nunca Bronze/Silver/Gold |
| `workflows/` | Flow Prefect `refresh-data-availability` | Idempotente (delete+insert por município) |
| `schemas/` | Pydantic v2 (contratos de API) | Envelope de erro único `{error: {code, message}}` |

## Decisões

1. **Pacote `ribeira_intelligence` na raiz** (em vez de `app/` genérico) — imports
   explícitos (`ribeira_intelligence.main:app`) e sem colisão de nome.
2. **Normalização tolerante** (`modules/normalize.py`): o Hub pode devolver lista
   nua ou envelope (`{"items": [...]}`); campos desconhecidos vão para
   `attributes` e são devolvidos como vieram — sem inventar semântica.
3. **Territorial não depende do banco**: perfil/indicadores/histórico são proxy
   do Hub + normalização. O banco só guarda análises processadas (runs e
   snapshots de disponibilidade). Assim, a API continua útil mesmo com o
   Postgres fora (só `/ready` e o refresh precisam dele).
4. **`/ready`**: banco é obrigatório (`not_ready` se fora); Hub é reportado
   como componente (`degraded` se fora, sem bloquear). Justificativa: o Hub é
   dependência externa e a API ainda serve cache/disponibilidade sem ele.
5. **Cache em memória com TTL** no cliente (padrão 300 s), só para GETs
   bem-sucedidos. Redis fica para a Fase 8, se necessário.
6. **Circuit-breaker simples**: 5 falhas consecutivas abrem o circuito por 60 s.
7. **Rate limit em memória** por IP (padrão 300/min), exceto `/health`, `/ready`,
   `/docs` e `/openapi.json`.
8. **API key opcional**: se `API_KEY` não está definida, o refresh manual é
   permitido (desenvolvimento local); em produção, defina-a.
9. **Alembic async** (`env.py` com `async_engine_from_config`); `DATABASE_URL`
   via variável de ambiente tem precedência sobre o `alembic.ini`.
10. **UUID portátil**: o tipo `GUID` usa UUID nativo no Postgres e CHAR(36) no
    SQLite — isso permitiu o smoke de migration sem Postgres. Em produção o
    alvo continua sendo o Postgres.

## O que NÃO foi feito (de propósito, Fase 1)

- Sem módulos economic/tourism/business/education/environmental, insights,
  scoring, forecast, reports ou geo — são as Fases 2–7.
- Sem Commercial API.
- Sem `.github/workflows/ci.yml` — o GitHub App não tem permissão Workflows
  (adicionar manualmente depois; ver `docs/DEVELOPMENT_STATUS.md`).

## Integrações futuras (Fase 3, ampliada na Fase 5)

- **Ribeira Readiness**: o Intelligence analisa resultados consolidados de
  maturidade digital; o Readiness aplica os diagnósticos por empresa. O
  contrato esperado está em `docs/TOURISM_INTELLIGENCE.md` — sem
  implementação até haver fonte de resultados consolidados.
- **Ribeira Explore / Events / Business / Sustain**: fontes futuras de
  demanda, eventos e sustentabilidade turística — hoje, só o catálogo do
  Hub alimenta o Intelligence. O contrato esperado do Ribeira Sustain está
  em `docs/ENVIRONMENTAL_INTELLIGENCE.md`.
- **Rota Universitária** (Fase 5): o Intelligence leria oportunidades
  educacionais (vestibulares, ENEM, SISU, ProUni, FIES, editais) por
  município/instituição/prazo — só leitura, sem escrever na agenda. O
  contrato esperado está em `docs/EDUCATION_INTELLIGENCE.md` — sem dados
  consumidos até haver API e autorização.
