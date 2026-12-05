# Metodologia analítica — Ribeira Intelligence (Fase 2)

Toda análise devolve `methodology`, nº de observações, período e `limitations`.
Nada aqui é caixa-preta: as fórmulas e os critérios estão abaixo.

## Princípios

- **Sem imputação silenciosa.** Valores ausentes são descartados e contados
  (`missing_points`); séries curtas não geram variação, CAGR ou tendência.
- **Divisão por zero => `null`**, nunca 0 ou infinito.
- **Valores monetários são nominais.** Não há índice de preços no catálogo do
  Hub, então nenhum valor é deflacionado — isso entra nas limitações de cada
  análise.
- **Correlação não implica causalidade.** Pearson/Spearman descrevem associação
  entre séries; o resultado carrega o aviso explícito.
- **Períodos e unidades diferentes não se misturam.** Comparações e rankings
  exigem o mesmo período de referência e a mesma unidade; quando não há
  período comum, o resultado é `incompatible_periods`, sem ranking.

## Estatística descritiva (`modules/analytics/engine.py`)

| Medida | Definição |
|---|---|
| Média | Média aritmética dos valores presentes |
| Mediana | Valor central (média dos dois centrais, se par) |
| Percentis (p25/p50/p75) | Quantis pelo método inclusivo (`statistics.quantiles`, n=4) |
| Desvio-padrão / variância | **Populacionais** (`pstdev`/`pvariance`) — descrevem a série, não estimam uma população maior |
| Mínimo / máximo | Extremos da série presente |

## Variação e crescimento

- Variação absoluta: `último − primeiro`.
- Variação percentual: `(último − primeiro) / primeiro × 100` (`null` se a base é 0).
- Crescimento acumulado: variação percentual em fração.
- CAGR: `(último / primeiro)^(1/n) − 1`, com `n` = anos entre o primeiro e o
  último período; exige valores positivos e `n >= 1` (senão `null`).
- Média móvel: média simples de janela 3 (padrão); posições sem janela
  completa ficam `null`.

## Normalização

- Min-max: `(v − min) / (max − min)` para [0, 1]; `null` se todos os valores
  são iguais.
- Z-score: `(v − média) / desvio-padrão`; `null` se o desvio é zero.

## Outliers

Critério de Tukey (1,5 × IQR): valores abaixo de `Q1 − 1,5×IQR` ou acima de
`Q3 + 1,5×IQR`. Exige ao menos 4 observações; a série original não é alterada
— os índices são apenas sinalizados.

## Correlação

- Pearson sobre os valores; Spearman sobre os ranks (média para empates).
- Exige ao menos 2 pares (na prática, 3+ para qualquer leitura) e variância
  não nula; senão `null`.

## Tendência

Regressão linear (mínimos quadrados) do valor sobre o índice do período.
Direção: `crescente` / `decrescente` / `estável` — estável quando
`|inclinação| < 1% da média por período`. `r_squared` acompanha o ajuste.
Série com menos de 2 observações => `insufficient_data`.

## Benchmark (`modules/benchmarking/`)

- Período de referência: o ano informado (`reference_year`) ou o **período
  comum mais recente** entre os municípios comparados.
- Ranking: ordenação decrescente pelo valor do período de referência; só é
  calculado quando **todos** os municípios têm valor nesse período.
- Percentil de um município: % de municípios com valor menor (`n >= 2`).
- Média regional: média aritmética dos valores presentes; desvio de cada
  município em % sobre essa média (`null` se a média é 0).
- Per capita: só para `municipality_gdp` — PIB dividido pela estimativa
  populacional do mesmo período.

## Econômico (`modules/economic/`)

- Participação setorial: `VAB do setor / soma dos VABs × 100` (setores:
  agropecuária, indústria, serviços, administração pública — tabela 5938/IBGE).
- HHI (Herfindahl-Hirschman): soma dos quadrados das participações (0–100),
  escala 0–10000. Limiares convencionais: **< 1500** baixa concentração,
  **1500–2500** moderada, **> 2500** alta concentração. São limiares
  descritivos usuais, não verdades científicas.
- Quociente locacional: **não calculado** — não há dado de referência
  compatível (estado/país) no catálogo do Hub.
- Oportunidades: hipóteses determinísticas com evidências (ex.: HHI > 2500 =>
  hipótese de diversificação; agropecuária > 40% do VAB => hipótese de
  agregação de valor). Prioridade máxima `medium`; nunca recomendação
  categórica de investimento.

## Limiar de desatualização (data quality, Fase 1)

Indicador com período de referência >= 5 anos atrás é marcado `stale`. O
limiar é 5 (não 3) porque indicadores oficiais legítimos têm defasagem de
2–3 anos (ex.: PIB municipal).
