# Metodologia de projeções (Forecast Engine) — Fase 7

Versão: `2026-12-05-v1`. **Experimental.** Projeção não é dado observado:
toda resposta separa `observed` de `predicted`, e nenhum número previsto é
apresentado como fato.

## Métodos

Implementados em Python puro (`math`/`statistics`), sem dependência nova —
com as séries atuais (tipicamente 3 observações anuais) não há justificativa
para statsmodels/scikit-learn.

| Método | Ideia | Mín. de obs. |
|---|---|---|
| `naive` | Repete o último valor (modelo de referência, sempre calculado) | 2 |
| `moving_average` | Média dos últimos 3 valores | 4 |
| `linear` | Regressão linear (OLS) sobre o índice temporal | 4 (e ≥ 2 valores distintos) |
| `exponential_smoothing` | Suavização exponencial simples, alpha = 0,3 | 3 |
| `arima` | **Não ajustado** — só elegibilidade | 20 + estacionariedade testável |

Séries constantes não elegem `linear` (sem variância para ajustar).

## Elegibilidade

- Série com menos observações que o mínimo do método => `status: "ineligible"`,
  com o motivo em `ineligibility_reason` — nunca projeção.
- `arima` é sempre inelegível com as séries atuais: exige pelo menos 20
  observações e teste de estacionariedade. Não há caixa-preta: sem série
  longa, ARIMA não é ajustado.
- Pontos com valor null/não numérico, período inválido (`YYYY` ou `YYYY-MM`)
  ou período duplicado são descartados e contados em `limitations` — sem
  imputação silenciosa.
- Valores monetários (BRL) são **nominais** — sem deflação, pois não há índice
  de preços no catálogo do Hub.

## Backtesting e seleção do método

- Corte **temporal**: treina no início da série, testa no fim (último ponto;
  2 pontos quando a série tem 5+ observações). Nunca aleatório.
- Métricas: MAE, RMSE e MAPE. **MAPE é `null` quando algum valor real do
  teste é 0** (divisão por zero).
- Sem `method` explícito, o método automático é o de **menor RMSE** no
  backtest (desempate: o mais simples). O ingênuo é sempre a referência e o
  ganho sobre ele é implícito no RMSE reportado.
- Se nem o backtest for possível (treino insuficiente), a projeção é inelegível.

## Intervalos de previsão

Intervalo aproximado de ~95%: `previsão ± 1,96 × sigma × sqrt(h)`, onde
`sigma` é o desvio-padrão dos resíduos do ajuste e `h` o passo à frente
(o intervalo alarga com o horizonte). É uma aproximação — assume resíduos
aproximadamente normais e homocedásticos — e está documentado como tal em
cada projeção (`methodology`).

## O que é projetável hoje

Com as séries anuais do catálogo (3 observações), só `naive` e
`exponential_smoothing` são elegíveis. `linear` e `moving_average` exigem
4+ observações; `arima`, 20+.

Indicadores projetáveis (`domain/indicators.py`, `FORECASTABLE_INDICATORS`):
população estimada, PIB, PIB per capita, 4 GVAs setoriais (anuais) e os 4
Cadastur (mensais — mas o `collect()` do Hub é stub, então a série mensal
pode estar vazia mesmo com o Hub no ar). Censo (decenal) e geometrias não
são projetáveis. Demanda turística **não** é projetada a partir da oferta
Cadastur — o que se projeta é a contagem de prestadores, e o relatório deixa
isso explícito.

## Persistência e ciclo de vida

Cada geração insere um registro novo em `forecasts` (Alembic 0007): o
histórico projetado é rastreável por data de geração, nunca sobrescrito.
`POST /forecasts/generate` é protegido por API key quando `API_KEY` está
configurada. Flow Prefect `refresh-forecasts` projeta população, PIB e PIB
per capita dos municípios-piloto.
