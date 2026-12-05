# Metodologia de Insights e Oportunidades — Fase 4

> Regras determinísticas e transparentes. Nenhum insight ou oportunidade é
> gerado sem evidência; nenhum valor é inventado. Versão das regras:
> `2026-12-05-v1` (ver `modules/insights/rules.py` e
> `modules/opportunities/rules.py`).

## 1. Princípios

1. **Determinístico**: as mesmas evidências produzem sempre os mesmos
   insights. Não há LLM, sorteio ou heurística oculta.
2. **Evidência obrigatória**: cada insight/oportunidade cita os valores
   observados, o indicador, o período e a fonte. Sem evidência, não há
   geração — há lacuna documentada.
3. **Sem causalidade por correlação**: tendências e correlações descrevem
   séries; nunca afirmam causa.
4. **Sem recomendação categórica de investimento**: oportunidades são
   hipóteses com recomendações de investigação; prioridade máxima `medium`.
5. **Ausência não é zero**: indicador ausente vira lacuna de informação,
   nunca valor 0.

## 2. Fontes de evidência

> **Fase 5:** as lacunas passaram a cobrir também as dimensões
> educacional e ambiental (`GET /api/v1/gaps/{ibge}` com 5 dimensões). Os
> insights de `information_gap` gerados a partir delas usam a mesma regra
> (`information_gap`, severidades medium para `school_enrollment`, `ideb`,
> `water_resources` e `sanitation_coverage`; low para as demais). As regras
> e os limiares NÃO mudaram — a versão continua `2026-12-05-v1`. Com dados
> sintéticos de Registro, a geração passa de 29 para 46 insights (24 → 41
> lacunas: +9 educação + 8 ambiental).

A geração reaproveita as análises das Fases 1–3 (não recalcula do zero):

| Evidência | Origem |
|---|---|
| Séries históricas analisadas (variação %, CAGR, tendência, outliers) | Analytics Engine (Fase 2) sobre o Data Hub |
| HHI e participação setorial do VAB | Economic Intelligence (Fase 2) |
| Oferta turística Cadastur (total, por 1.000 hab., hospedagem) | Tourism Intelligence (Fase 3) |
| Hipóteses de oportunidade (econômico, turístico, mercado) | Fases 2–3 |
| Indicadores ausentes por dimensão | Gaps transversais (Fase 3) |

## 3. Regras de insights

Limiares configuráveis em `modules/insights/rules.py` (mudar um limiar exige
nova versão das regras, para rastreabilidade do histórico).

| Regra | Condição | Tipo | Severidade |
|---|---|---|---|
| `series_significant_change` | \|variação %\| ≥ 20% na série | `significant_change` | high |
| `series_growth_decline` | variação % ≥ 10% (ou ≤ −10%) | `growth` / `decline` | medium |
| `series_trend` | direção crescente/decrescente (regressão linear) e 2% ≤ \|variação\| < 10% | `trend` | low |
| `series_stability` | \|variação\| < 2%, direção estável, ≥ 3 observações | `stability` | low |
| `series_anomaly` | ponto fora de 1,5 × IQR (critério de Tukey) | `anomaly` | medium |
| `series_stale_data` | último período ≥ 5 anos atrás | `attention` | medium |
| `sector_concentration` | HHI > 2500 (alta) ou 1500–2500 (moderada) | `concentration` | high / medium |
| `tourism_growth_low_supply` | PIB cresceu ≥ 10% e < 1 prestador turístico / 1.000 hab. | `opportunity` | medium |
| `tourism_low_supply_density` | < 1 prestador turístico / 1.000 hab. | `opportunity` | low |
| `tourism_low_accommodation_share` | hospedagem < 20% da oferta registrada | `opportunity` | low |
| `information_gap` | indicador previsto sem fonte no catálogo | `information_gap` | medium (emprego, empresas, CNAE, maturidade digital) / low (demais) |

Detalhes:

- **Séries com menos de 2 observações** não geram insight de evolução — não
  há o que afirmar.
- **Valores monetários são nominais** (sem deflação — sem índice de preços no
  catálogo); a limitação consta no insight.
- **Anomalia não é erro por si só**: pode ser erro de dado, revisão
  metodológica ou evento real — a limitação pede verificação na fonte.
- **Dado desatualizado**: o insight de atenção é gerado junto com os demais
  insights da série (que usam o dado defasado, com a limitação registrada).
- **Lacuna de informação**: um insight por indicador ausente; a evidência é a
  lista de fontes necessárias. A ausência é documentada, não medida.

## 4. Regras de oportunidades

As oportunidades partem das hipóteses das Fases 2–3 (enriquecidas com
recomendações, entidades potencialmente beneficiadas e critérios) mais uma
regra transversal:

| Regra | Critério | Categoria | Prioridade |
|---|---|---|---|
| `diversificacao-setorial` | HHI > 2500 | economic_development | medium |
| `valor-agropecuaria` | agropecuária > 40% do VAB | economic_development | low |
| `oferta-formal-ausente` | prestadores Cadastur = 0 | tourism | medium |
| `densidade-oferta-baixa` | < 1 prestador / 1.000 hab. | tourism | low |
| `hospedagem-proporcao-baixa` | hospedagem < 20% da oferta | tourism | low |
| `mercado-concentrado` | HHI > 2500 | entrepreneurship | medium |
| `hospedagem-ausente` | hospedagem = 0 com outros prestadores | entrepreneurship | low |
| `turismo-vetor-crescimento` | PIB ≥ +10% e < 1 prestador / 1.000 hab. | tourism | medium |

Categorias **sem** evidência suficiente — educação, qualificação
profissional, transformação digital, infraestrutura e sustentabilidade —
não geram oportunidades. Aparecem como `unavailable` na listagem, com as
fontes necessárias. Quando as fontes existirem (Fase 5 para educação e
ambiental; Ribeira Readiness para maturidade digital; CAGED/RAIS para
emprego), as regras correspondentes poderão ser adicionadas — com nova
versão das regras.

## 5. Deduplicação, versionamento e expiração

- **Deduplicação**: chave natural do insight = (município, regra,
  indicador, período); da oportunidade = (município, regra). Uma regra não
  dispara duas vezes para a mesma chave.
- **Versionamento**: ao regenerar, se o conteúdo (título, descrição,
  severidade, evidências, limitações) é igual, só o carimbo temporal é
  renovado — sem nova versão. Se mudou, o registro ativo anterior vira
  `superseded` e um novo é criado com `version` incrementada.
- **Expiração**: se a condição deixou de existir na regeneração, o insight
  vira `expired`. O histórico (`superseded`/`expired`) é consultável pelo
  filtro `status`.
- **TTL informativo**: `expires_at` = `generated_at` + 90 dias. A expiração
  por condição (acima) é o mecanismo principal; o TTL indica até quando o
  insight deve ser revalidado.

## 6. Geração e autorização

- `POST /api/v1/insights/generate` e `POST /api/v1/opportunities/generate`:
  corpo `{"municipalities": ["3542602", ...]}` (padrão: Registro e Eldorado).
  Protegidos por `X-API-Key` **quando `API_KEY` está configurada**; sem chave
  configurada, permitem a operação (ambiente local de desenvolvimento) — o
  mesmo padrão do refresh manual da Fase 1. Sem a chave correta: 401.
  Rate limit global (padrão 300/min por IP) também se aplica.
- Flow Prefect `refresh-insights-opportunities`: gera insights e
  oportunidades para os municípios-piloto; idempotente; cada execução é
  registrada em `analysis_runs`.
- Leitura (`GET /api/v1/insights`, `/opportunities`) consulta o banco
  próprio — sem geração prévia, a lista vem vazia com uma nota indicando
  para rodar o generate. A leitura não consulta o Hub.

## 7. Limitações conhecidas

- As regras só enxergam o que o catálogo do Hub tem: sem emprego, empresas,
  CNAE, renda, educação ou ambiente, não há insights sobre essas dimensões —
  só lacunas.
- O limiar de 1 prestador por 1.000 habitantes é **heurístico**, não
  científico; está documentado como tal nas limitações.
- O HHI é calculado sobre o VAB setorial (4 setores do IBGE), não sobre
  empresas: mede concentração da produção, não do mercado.
- Séries anuais curtas (3 observações, típico do catálogo atual) limitam a
  robustez de tendências e CAGR — as limitações de cada análise registram isso.
