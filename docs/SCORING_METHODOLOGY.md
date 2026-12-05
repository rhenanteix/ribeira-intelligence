# Metodologia de Scoring — índices compostos (Fase 6)

Versão de metodologia: **2026-12-05-v1**. Qualquer mudança de peso,
componente, cobertura mínima ou região de referência exige uma NOVA versão
— é o que preserva a comparabilidade temporal dos índices.

## Ideia

Um índice composto resume várias dimensões em um número 0–100, sempre
RELATIVO a uma região de referência. 0 é o pior município da região naquele
componente, 100 é o melhor — nunca um absoluto. Dois municípios só são
comparáveis no mesmo índice, mesma versão de metodologia e mesma região.

## Região de referência

**Vale do Ribeira** — lista explícita de 22 códigos IBGE
(`modules/territorial/regions.py`). A normalização min-max usa os valores
mais recentes de cada município da região. Municípios sem dados ficam fora
da normalização e são contados nas limitações da resposta.

## Fórmula

Para cada componente *i* do índice:

```
normalizado_i = (valor − mínimo_da_região) / (máximo_da_região − mínimo_da_região)
```

- Direção `higher_is_better`: usa o valor direto.
- Direção `lower_is_better`: usa `1 − normalizado` (nenhum componente da
  v1 usa essa direção; o motor suporta).
- Sem variação na região (todos os valores iguais): o componente não
  discrimina — fica `unavailable` com motivo `no_variation_in_reference_region`.
- Menos de 3 municípios da região com valor: componente indisponível
  (`insufficient_reference_data`) — com 2 valores o min-max degenera em
  0 e 100 triviais.

Score final (só sobre os componentes disponíveis, com pesos renormalizados):

```
score = 100 × Σ(peso_i × normalizado_i) / Σ(pesos disponíveis)
contribuição_i (em pontos) = 100 × peso_i × normalizado_i / Σ(pesos disponíveis)
```

## Cobertura mínima — 60% (ponderada)

```
cobertura = Σ(pesos dos componentes com dados) / Σ(todos os pesos)
```

Se `cobertura < 0,60`, o índice **não é calculado**: a resposta traz
`score: null`, `status: "unavailable"` e a lista do que falta. Justificativa:
abaixo de 60% o número deixaria de representar o índice definido e passaria
a representar só o subconjunto disponível. O limiar é arbitrário e
documentado como tal — pode ser revisado em nova versão de metodologia.

## Índices e pesos (EXPERIMENTAIS)

Os pesos abaixo são uma primeira proposta, documentada como experimental.
Não são verdades científicas nem resultado de calibração estatística — são
escolhas de desenho, explícitas e alteráveis em nova versão.

### Ribeira Economic Index

| Componente | Indicador | Peso | Direção | Fonte |
|---|---|---|---|---|
| PIB per capita | `municipality_gdp_per_capita` | 0,50 | maior é melhor | IBGE 5938 |
| PIB municipal | `municipality_gdp` | 0,20 | maior é melhor | IBGE 5938 |
| Diversificação setorial | derivado: `1 − HHI/10000` sobre o VAB | 0,30 | maior é melhor | IBGE 5938 |

HHI = soma dos quadrados das participações setoriais no VAB (0–10000).
Diversificação alta significa economia menos dependente de um setor.

### Ribeira Territorial Development Index

| Componente | Indicador | Peso | Direção | Fonte |
|---|---|---|---|---|
| PIB per capita | `municipality_gdp_per_capita` | 0,40 | maior é melhor | IBGE 5938 |
| Densidade demográfica | `population_density` | 0,30 | maior é melhor | IBGE 4714 |
| População estimada | `population_estimate` | 0,30 | maior é melhor | IBGE 6579 |

Atenção: densidade como "proxy de aglomeração urbana" e população como
"escala" são hipóteses de desenho, não fatos — estão marcadas como
experimentais. Se a leitura for "município maior = mais desenvolvido", o
índice favorece municípios grandes; isso é uma escolha, não uma lei.

### Ribeira Tourism Index

| Componente | Indicador | Peso | Direção | Fonte |
|---|---|---|---|---|
| Prestadores turísticos / 1.000 hab. | derivado de `registered_tourism_providers` | 0,50 | maior é melhor | MTUR Cadastur |
| Hospedagem / 1.000 hab. | derivado de `registered_accommodation_providers` | 0,25 | maior é melhor | MTUR Cadastur |
| Alimentação / 1.000 hab. | derivado de `registered_food_service_providers` | 0,25 | maior é melhor | MTUR Cadastur |

Mede SÓ a oferta registrada por habitante — não é demanda, ocupação nem
satisfação. Depende da ingestão Cadastur do Hub, cujo `collect()` é stub:
na prática, deve ficar indisponível até a ingestão existir.

### Ribeira Education Index — sempre indisponível hoje

Matrículas (0,30), IDEB (0,40), ensino superior (0,30). Zero indicadores
educacionais no catálogo do Hub — cobertura 0, score `null`.

### Ribeira Sustainability Index — sempre indisponível hoje

Cobertura vegetal (0,30), saneamento (0,35), recursos hídricos (0,35).
Zero indicadores ambientais no catálogo — cobertura 0, score `null`.

### Ribeira Business Index — sempre indisponível hoje

Nº de empresas (0,40), formalização (0,30), maturidade digital (0,30).
Nenhuma fonte empresarial no catálogo — cobertura 0, score `null`.

## O que é calculável hoje (com o Hub no ar e dados carregados)

| Índice | Calculável? | Condição |
|---|---|---|
| Economic | sim | PIB/VAB no catálogo |
| Territorial Development | sim | PIB + demografia no catálogo |
| Tourism | talvez | depende da ingestão Cadastur (stub hoje) |
| Education | não | INEP não publicado no catálogo |
| Sustainability | não | nenhuma fonte ambiental no catálogo |
| Business | não | CNPJ/RAIS/Readiness fora do catálogo |

## Comparabilidade temporal

Um score só é comparável com outro se: mesmo índice, mesma versão de
metodologia e mesma região de referência. A resposta e a tabela
`score_results` registram os três. Períodos de referência diferentes por
componente são registrados por componente (ex.: PIB de 2021 com população
de 2024) e entram nas limitações.

## Limitações

- Índices relativos à região: mudar a região muda todos os scores.
- Valores monetários nominais, sem deflação.
- Componentes derivados (diversificação, por 1.000 hab.) herdam as
  limitações dos indicadores de origem (ex.: HHI é sobre VAB setorial,
  não sobre empresas).
- Pesos experimentais: a ordenação de municípios pode mudar com outra
  ponderação — por isso cada resposta traz as contribuições por componente.
