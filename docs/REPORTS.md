# Reports Engine — Fase 7

## Visão geral

Relatórios estratégicos em **JSON estruturado**. Exportação CSV/PDF fica
para etapa posterior — a estrutura já está preparada (o `download` devolve o
JSON com `Content-Disposition: attachment` e header `X-Report-Format: json`).

## Templates (10)

| Template | Conteúdo | Sem dados |
|---|---|---|
| `diagnostico-municipal` | Demografia, economia, turismo, insights, lacunas | seções de lacuna |
| `panorama-economico` | PIB, PIB per capita, VAB setorial, séries | — |
| `panorama-turistico` | Oferta Cadastur, séries mensais, lacunas de demanda | seções de lacuna |
| `panorama-empresarial` | Lacunas de empresas/emprego + economia (proxy VAB) | relatório de lacunas |
| `panorama-educacional` | Lacunas educacionais (INEP não publicado no Hub) | relatório de lacunas |
| `panorama-ambiental` | Contexto territorial real + lacunas ambientais | relatório de lacunas |
| `comparativo-regional` | População e PIB dos 22 municípios do Vale do Ribeira | linhas indisponíveis |
| `oportunidades` | Oportunidades (Fase 4) + economia e turismo | — |
| `maturidade-digital` | Lacunas (depende do Ribeira Readiness) | relatório de lacunas |
| `executivo-institucional` | Resumo por dimensão, cobertura e limitações | seções de lacuna |

## Estrutura do conteúdo

```json
{
  "template_id": "diagnostico-municipal",
  "title": "Diagnóstico municipal",
  "municipality_code": "3542602",
  "municipalities": ["3542602"],
  "issued_at": "2026-12-05T...",
  "executive_summary": "Texto montado a partir dos números...",
  "sections": [
    {
      "id": "economia",
      "title": "Economia",
      "status": "available | partial | unavailable",
      "summary": "...",
      "indicators": [{"indicator": "municipality_gdp", "value": 1210000000,
                      "unit": "BRL", "reference_period": "2024",
                      "source": "IBGE", "status": "available"}],
      "series": {"municipality_gdp": [{"period": "2022", "value": ..., "kind": "observed"}]},
      "limitations": ["Valores monetários nominais..."]
    }
  ],
  "insights": [{"id": "...", "title": "...", "severity": "medium"}],
  "opportunities": [{"id": "...", "title": "...", "priority": "medium"}],
  "methodology": "Reports Engine v1 (2026-12-05-v1)...",
  "sources": ["ribeira-data-hub", "ribeira-intelligence (banco próprio)"],
  "limitations": ["..."],
  "coverage": 0.75
}
```

Regras de honestidade:

- **Resumo executivo montado a partir dos números.** Quando não há dados, o
  resumo diz isso (`"Sem dados para: ..."`). Nenhum texto inventado.
- **Seção sem dados** sai com `status: "unavailable"`, valores `null` e as
  fontes necessárias — nunca panorama inventado.
- **Cobertura** = fração de seções com dados (`available` = 1, `partial` = 0,5,
  `unavailable` = 0).
- **Comparativo regional**: só o endpoint de indicadores é fonte de valor
  atual (sem fallback para série histórica, que devolveria a mesma série
  para todos os municípios). Municípios sem dado aparecem como
  `unavailable`, não somem da tabela. Ranking só entre municípios com o
  mesmo período de referência.
- Séries históricas dentro do relatório são sempre `kind: "observed"` —
  projeções não entram em relatórios (ver `docs/FORECAST_METHODOLOGY.md`).

## Geração assíncrona

`POST /api/v1/reports/generate` cria o relatório como `pending` e agenda a
geração em `BackgroundTasks` (FastAPI). Status em
`GET /api/v1/reports/{id}/status` (`pending | processing | completed | failed`);
conteúdo em `GET /api/v1/reports/{id}`; download em
`GET /api/v1/reports/{id}/download` (409 enquanto não estiver pronto).
Falha de geração (ex.: Hub fora) marca o relatório como `failed` com o erro
registrado — o registro não se perde.

Não há fila externa (Redis/Celery) nesta fase: `BackgroundTasks` do FastAPI é
suficiente para relatórios que são montagem de séries + leitura do banco
próprio. Se um relatório passar a exigir processamento pesado, a fila deve
ser introduzida antes — documentado aqui como decisão explícita.

## Persistência

Tabela `reports` (Alembic 0007): template, município(s), status, conteúdo
JSON, cobertura, limitações, erro, datas de criação e conclusão. Não há
flow Prefect de relatórios: são gerados sob demanda.
