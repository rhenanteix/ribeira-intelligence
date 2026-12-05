# Inteligência turística e empresarial — Ribeira Intelligence (Fase 3)

## Auditoria Cadastur (feita antes de codificar)

Fonte verificada: `data-hub-ribeira/src/ribeira_data_hub/catalog/datasets.py`
e `src/ribeira_data_hub/connectors/cadastur.py` (lidos via API do GitHub em
2026-12-05). O que o Hub tem de turismo, de verdade:

| Código | Nome | Fonte | Unidade | Frequência |
|---|---|---|---|---|
| `registered_accommodation_providers` | Prestadores de hospedagem cadastrados | MTUR (Cadastur) | providers | mensal |
| `registered_food_service_providers` | Prestadores de alimentação cadastrados | MTUR (Cadastur) | providers | mensal |
| `registered_travel_agencies` | Agências de viagem cadastradas | MTUR (Cadastur) | providers | mensal |
| `registered_tourism_providers` | Prestadores turísticos cadastrados (total) | MTUR (Cadastur) | providers | mensal |

Detalhes que importam:

- **Só contagens, por município.** Não há desagregação por guias de turismo,
  nem capacidade (leitos/quartos), nem ocupação, nem qualquer dado de demanda.
  O total agregado inclui categorias além das 3 desagregadas (ex.: guias),
  por isso total ≠ soma das 3 categorias.
- **O conector Cadastur do Hub é um stub parcial**: `health()` e
  `discover_metadata()` consultam o CKAN de dados.turismo.gov.br, mas
  `collect()` retorna `[]` — a ingestão Cadastur ainda não está implementada
  no Hub. Consequência: a tabela `silver.tourism_providers` pode estar vazia
  mesmo com os endpoints existindo; lista vazia é tratada como dado
  indisponível, nunca como zero prestadores.
- **Correção de auditoria das Fases 1–2**: o router `summary` do Hub EXISTE
  e traz `/municipalities/{code}/summary`, `/tourism/summary`,
  `/economy/summary`, `/demography/summary`, `/derived-indicators`,
  `/economic-profile` e `/tourism-profile` (leem `silver.tourism_providers`
  e `gold.derived_indicators`). As Fases 1–2 haviam verificado só o router
  `municipalities` e registrado, incorretamente, que esses endpoints não
  existiam. O cliente passa a usá-los na Fase 3
  (`get_tourism_summary()`, `get_tourism_profile()` etc.) — ver
  `docs/DATA_HUB_INTEGRATION.md`.
- Os CSVs mock do Hub (`data/mock/vale_do_ribeira/tourism_turismo.csv`) NÃO
  fazem parte do catálogo nem da API e não são usados.

## Regras de turismo (spec §9)

1. **Demanda observada, interesse digital e fluxo registrado são três medidas
   diferentes** — e nenhuma tem fonte no catálogo. Todas retornam `null` +
   `unavailable` com as fontes necessárias. A oferta (prestadores) **não** é
   usada como proxy de demanda.
2. **Buscas/cliques nunca são visitas.** Mesmo com fonte de interesse digital
   integrada no futuro, o valor seria reportado separadamente, nunca somado
   ao fluxo registrado.
3. **Sazonalidade** só com série mensal elegível: pelo menos 12 observações
   em meses distintos (um ciclo anual completo). Séries anuais não permitem
   falar de sazonalidade (`SEASONALITY_MIN_MONTHLY_POINTS = 12`).
4. **Perfil do visitante, gastos, ocupação e satisfação**: indisponíveis até
   haver fonte (pesquisas próprias via QR Code, parceiros, sistemas de
   reservas). Nada é estimado.
5. **Oportunidades turísticas são hipóteses** (prioridade máx. `medium`),
   com evidências e limitações — nunca recomendação de investimento. Limiar
   de densidade de oferta (1 prestador/1.000 hab.) é heurístico, documentado
   como tal.
6. **Sustentabilidade turística**: sem indicador no catálogo; depende do
   Ribeira Sustain. Nenhum diagnóstico ambiental conclusivo sem dados e
   metodologia compatíveis.

## Métricas implementadas (só com dados reais)

- Prestadores por 1.000 habitantes = total de prestadores / população estimada × 1000.
- Participação por categoria = categoria / total de prestadores registrados.
- Sazonalidade: análise de série (`analyze_series`) sobre a série mensal do
  total de prestadores + pico/vale (maior/menor mês).

## O que é indisponível (turismo)

Ocupação hoteleira, capacidade instalada, visitantes registrados, interesse
digital, origem/perfil dos visitantes, permanência média, gastos,
satisfação, eventos, inventário de atrativos, guias desagregados e
sustentabilidade turística. Fontes necessárias: Cadastur detalhado,
inventários municipais, pesquisas via QR Code, Ribeira Explore, Ribeira
Events, Ribeira Sustain, parceiros e sistemas de reservas
(`domain/indicators.py`, lista `UNAVAILABLE_INDICATORS`).

## Inteligência empresarial — o que existe e o que falta

Existe: distribuição setorial do VAB (proxy da estrutura econômica — **não**
é distribuição de empresas por CNAE), HHI de concentração, evolução do PIB
e oferta turística registrada. Falta: nº de empresas, aberturas/
encerramentos, CNAE, presença e maturidade digital, formalização e
necessidades de capacitação. Dados empresariais são sempre agregados, sem
identificação de participantes (não há dado por empresa no catálogo).

## Integração futura com o Ribeira Readiness — contrato esperado

O Ribeira Intelligence **analisa resultados consolidados**; o Readiness
**aplica os diagnósticos** de maturidade digital por empresa. Contrato
esperado (ainda não implementado — o Readiness não existe como fonte):

- O Readiness expõe, por município, resultados **agregados** (ex.: distribuição
  de maturidade por faixa, % de empresas com presença digital, necessidades de
  capacitação por tema) — nunca diagnósticos individuais nem dados que
  identifiquem uma empresa.
- O Intelligence consome esses agregados como indicadores (com fonte,
  metodologia, período de referência e cobertura) e os cruza com VAB/HHI —
  sem re-aplicar diagnósticos e sem expor microdados.
- Até a integração existir, `/business/{ibge}/digital-maturity` e
  `/business/{ibge}/training-needs` retornam `unavailable` com o Readiness
  como fonte necessária.

## Lacunas transversais

`GET /api/v1/gaps/{ibge_code}` lista, por dimensão (turismo, empresas,
economia), os indicadores com dados, os ausentes e as fontes prioritárias
para integrar — ordenadas pelo que desbloqueia mais análises (Cadastur
detalhado e inventários municipais; CNPJ/RAIS; CAGED/RAIS; Readiness).

## Endpoints (Fase 3)

Turismo: `/api/v1/tourism/{ibge}/overview|supply|demand|seasonality|
visitor-profile|accommodation|opportunities|sustainability`.
Empresas: `/api/v1/business/{ibge}/overview|segments|digital-maturity|
market-gaps|opportunities|training-needs`. Lacunas: `/api/v1/gaps/{ibge}`.
Persistência: Alembic 0003 (`tourism_analyses`, `business_analyses`) e flow
Prefect `refresh-tourism-business-analyses` (idempotente).
