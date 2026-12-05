# Qualidade de dados

A Fase 1 verifica **disponibilidade e cobertura** do que o Intelligence
consegue consumir do Data Hub. Não julga a qualidade intrínseca do dado
(completude metodológica, consistência interna) — isso é papel do Hub.

## Status

| Status | Significado |
|---|---|
| `available` | O Hub devolveu valor para o indicador no município |
| `unavailable` | Sem valor (`value: null`) ou indicador do catálogo ausente no município |
| `stale` | Disponível, mas com período de referência >= 5 anos atrás (limiar documentado; indicadores oficiais têm defasagem legítima de 2–3 anos) |
| `partial` | Reservado para quando o Hub sinalizar cobertura parcial (ainda não observado) |

## Regras

- **Valor ausente nunca vira 0.** Vira `value: null`, `status: "unavailable"`,
  `reason: "insufficient_source_data"` (ou o motivo que o Hub devolver).
- **Cobertura** = disponíveis / total do catálogo. Se o catálogo estiver vazio,
  `coverage` é `null` (não 0, não 1 — é "não sei").
- **Origem**: todo indicador carrega `source` (e `dataset`, `reference_period`,
  `updated_at` quando o Hub devolver). Nada é apresentado sem fonte.
- **Sem imputação silenciosa**: séries incompletas são devolvidas como estão;
  pontos sem valor são mantidos na série para transparência.

## Onde ver

- `GET /api/v1/data-quality/municipalities/{ibge_code}`
- `GET /api/v1/system/data-availability?ibge_code={code}`
- Tabela própria `data_availability` (snapshot por município+indicador,
  atualizado pelo flow Prefect `refresh-data-availability`).

## Limitações (Fase 1)

- Não há verificação de consistência, unicidade ou validade dos valores —
  isso depende de metadados que o Hub ainda não expõe de forma verificada.
- O critério de `stale` é heurístico (ano do período de referência) e está
  documentado como tal; pode ser refinado quando o Hub expuser `updated_at`
  de forma consistente.
