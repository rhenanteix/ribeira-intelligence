# Catálogo de indicadores — Ribeira Intelligence (Fase 2)

Fonte verificada: `data-hub-ribeira/src/ribeira_data_hub/catalog/datasets.py`
(lido via API do GitHub em 2026-12-05). **Nenhum código aqui foi inventado.**
O catálogo em código do Intelligence (`domain/indicators.py`) espelha esta
lista; se o Hub mudar, é ele que precisa ser atualizado.

## Indicadores reais (19)

| Código | Nome | Fonte | Unidade | Frequência | Categoria |
|---|---|---|---|---|---|
| `population_estimate` | Estimativa populacional | IBGE (6579) | persons | anual | demográfico |
| `census_population` | População censitária | IBGE (4714) | persons | decenal | demográfico |
| `census_territorial_area` | Área territorial (censo) | IBGE (4714) | km2 | decenal | demográfico |
| `population_density` | Densidade demográfica | IBGE (4714) | persons/km2 | decenal | demográfico |
| `municipality_gdp` | PIB municipal | IBGE (5938) | BRL | anual | econômico |
| `municipality_gdp_per_capita` | PIB per capita | IBGE (5938) | BRL | anual | econômico |
| `agriculture_gva` | VAB — agropecuária | IBGE (5938) | BRL | anual | econômico |
| `industry_gva` | VAB — indústria | IBGE (5938) | BRL | anual | econômico |
| `services_gva` | VAB — serviços | IBGE (5938) | BRL | anual | econômico |
| `public_administration_gva` | VAB — administração pública | IBGE (5938) | BRL | anual | econômico |
| `registered_accommodation_providers` | Prestadores de hospedagem cadastrados | MTUR (Cadastur) | providers | mensal | turismo |
| `registered_food_service_providers` | Prestadores de alimentação cadastrados | MTUR (Cadastur) | providers | mensal | turismo |
| `registered_travel_agencies` | Agências de viagem cadastradas | MTUR (Cadastur) | providers | mensal | turismo |
| `registered_tourism_providers` | Prestadores turísticos cadastrados | MTUR (Cadastur) | providers | mensal | turismo |
| `municipality_geometries` | Geometrias municipais | IBGE | geometry | anual | geoespacial |
| `immediate_regions` | Regiões imediatas | IBGE | geometry | anual | geoespacial |
| `intermediate_regions` | Regiões intermediárias | IBGE | geometry | anual | geoespacial |
| `microregions` | Microrregiões | IBGE | geometry | anual | geoespacial |
| `mesoregions` | Mesorregiões | IBGE | geometry | anual | geoespacial |

O que a Fase 2 usa de fato: os 4 demográficos e os 6 econômicos. Os 4 de
turismo (Cadastur) são base da Fase 3; as geometrias, da Fase 6.

## Indicadores previstos no spec, INDISPONÍVEIS no catálogo

Cada um retorna `value: null`, `status: "unavailable"` e as fontes necessárias
— nunca valor inventado ou 0.

| Código | Nome | Fontes necessárias | Observação |
|---|---|---|---|
| `formal_employment` | Empregos formais | CAGED, RAIS | Integração CAGED/RAIS é a Fase 08 planejada do Hub |
| `admissions` | Admissões | CAGED | idem |
| `dismissals` | Desligamentos | CAGED | idem |
| `employment_balance` | Saldo de empregos | CAGED | derivado de admissões − desligamentos |
| `number_of_businesses` | Quantidade de empresas | Receita Federal (CNPJ), RAIS | sem fonte empresarial no catálogo |
| `business_openings` | Abertura de empresas | Receita Federal (CNPJ) | idem |
| `business_closures` | Encerramento de empresas | Receita Federal (CNPJ) | idem |
| `cnae_distribution` | Distribuição por CNAE | Receita Federal (CNPJ), RAIS | idem |
| `age_distribution` | Distribuição etária | IBGE (Censo) | catálogo tem população total, não faixas etárias |
| `income` | Renda | IBGE (Censo/PNAD) | sem indicador de renda no catálogo |

Consequência direta: os endpoints `/economic/{ibge}/employment` e
`/economic/{ibge}/businesses` devolvem `unavailable` com essa tabela, e o
quociente locacional não é calculado (sem referência estado/país).

## Indicadores previstos no spec, INDISPONÍVEIS — Turismo e empresas (Fase 3)

Verificado em 2026-12-05 (Fase 3): o catálogo tem as 4 contagens Cadastur,
mas **nenhum** indicador de demanda, perfil, ocupação ou sustentabilidade —
e nenhum indicador empresarial. Detalhes em `docs/TOURISM_INTELLIGENCE.md`.

| Código | Nome | Fontes necessárias |
|---|---|---|
| `hotel_occupancy_rate` | Ocupação hoteleira | Parceiros de hospedagem, pesquisas municipais de turismo |
| `accommodation_capacity` | Capacidade instalada (leitos/quartos) | Cadastur (detalhado), inventários municipais |
| `visitor_count` | Visitantes registrados (fluxo efetivo) | Registros de visitação, Ribeira Explore, Ribeira Events |
| `digital_interest` | Interesse digital (buscas/cliques) | Ribeira Explore (analytics) — interesse ≠ visita |
| `visitor_origin` | Origem dos visitantes | Pesquisas próprias via QR Code, registros de visitação |
| `visitor_profile` | Perfil dos visitantes | Pesquisas próprias via QR Code |
| `average_stay` | Tempo médio de permanência | Pesquisas próprias via QR Code, sistemas de reservas |
| `visitor_spending` | Gastos turísticos | Pesquisas próprias via QR Code, parceiros |
| `visitor_satisfaction` | Satisfação dos visitantes | Pesquisas próprias via QR Code |
| `tourism_events` | Eventos turísticos | Ribeira Events, inventários municipais |
| `attractions_inventory` | Inventário de atrativos naturais e culturais | Inventários municipais, Ribeira Explore |
| `tour_guides` | Guias de turismo (desagregado) | Cadastur (detalhado) — o total agregado existe |
| `tourism_sustainability` | Sustentabilidade turística | Ribeira Sustain, inventários municipais |
| `digital_presence` | Presença digital das empresas | Ribeira Readiness |
| `digital_maturity_index` | Maturidade digital agregada | Ribeira Readiness |
| `formalization_rate` | Indicadores de formalização | Receita Federal (CNPJ), RAIS |
| `training_needs_index` | Necessidades de capacitação | Ribeira Readiness, CAGED/RAIS |

Consequência direta: `/tourism/{ibge}/demand`, `/visitor-profile` e
`/sustainability` retornam `unavailable`; `/business/{ibge}/digital-maturity`
e `/training-needs` também. A sazonalidade só é calculada com série mensal
elegível (≥ 12 meses distintos) — ver `docs/TOURISM_INTELLIGENCE.md`.

## Indicadores previstos no spec, INDISPONÍVEIS — Educação (Fase 5)

Verificado em 2026-12-05 (Fase 5): ZERO indicadores educacionais no
catálogo do Hub. O conector INEP existe no código do Hub
(`inep_education`, CKAN, datasets school_census/enem_microdata/ideb/
higher_education_census/basic_education_assessment/school_infrastructure/
teacher_census, tabela `domain.education_inep`), mas NÃO está no catálogo
DATASETS nem é exposto por nenhum endpoint da API — não há contrato
consumível. Detalhes em `docs/EDUCATION_INTELLIGENCE.md`.

| Código | Nome | Fontes necessárias |
|---|---|---|
| `school_enrollment` | Matrículas (educação básica) | INEP (Censo Escolar) |
| `ideb` | IDEB | INEP (IDEB) |
| `higher_education_enrollment` | Matrículas (educação superior) | INEP (Censo da Educação Superior), e-MEC |
| `technical_courses` | Cursos técnicos | INEP (Censo Escolar), e-MEC |
| `institutions_count` | Instituições de ensino | INEP (Censo Escolar), e-MEC |
| `courses_offered` | Cursos ofertados | INEP, e-MEC, Censo da Educação Superior |
| `teacher_count` | Docentes | INEP (Censo Escolar) |
| `school_infrastructure` | Infraestrutura escolar | INEP (Censo Escolar) |
| `literacy_rate` | Taxa de alfabetização | IBGE (Censo) |

Consequência direta: `/education/{ibge}/overview`, `/institutions` e
`/courses` retornam `unavailable`; `/opportunities` vem com lista vazia; o
skills-gap tem oferta e demanda `null` (o lado da demanda também depende de
CAGED/RAIS). A Rota Universitária é a integração prevista para
oportunidades e prazos (contrato em `docs/EDUCATION_INTELLIGENCE.md`).

## Indicadores previstos no spec, INDISPONÍVEIS — Ambiental (Fase 5)

Verificado em 2026-12-05 (Fase 5): ZERO indicadores ambientais no catálogo
do Hub. O conector INMET existe no código do Hub (`inmet_weather`, estações
e histórico, tabela `domain.weather_inmet`), mas NÃO está no catálogo
DATASETS nem é exposto por nenhum endpoint da API. O router geospatial do
Hub EXISTE (geometria, vizinhos, indicadores espaciais) e é usado como
contexto territorial — não como indicador ambiental. Detalhes em
`docs/ENVIRONMENTAL_INTELLIGENCE.md`.

| Código | Nome | Fontes necessárias |
|---|---|---|
| `vegetation_cover` | Cobertura vegetal | MapBiomas |
| `land_use` | Uso e ocupação do solo | MapBiomas |
| `protected_areas` | Áreas protegidas / unidades de conservação | SNUC, ICMBio |
| `water_resources` | Recursos hídricos | ANA, SNIS |
| `sanitation_coverage` | Saneamento (água e esgoto) | SNIS |
| `solid_waste` | Resíduos sólidos | SNIS, municípios |
| `climate_indicators` | Indicadores climáticos | INMET (conector existe, sem publicação) |
| `territorial_sustainability` | Sustentabilidade territorial | Ribeira Sustain, MapBiomas, SNIS |

Consequência direta: `/environmental/{ibge}/land-use`,
`/protected-areas`, `/water` e `/sustainability` retornam `unavailable`;
o overview é `partial` (geometria real + indicadores ausentes). Nenhum
diagnóstico ambiental conclusivo é produzido sem dados.

## Atenção: CSVs mock do Hub não são dados reais

O repo do Hub tem `data/mock/vale_do_ribeira/` (education_inep,
employment_caged, finance_siconfi, labor_rais, tourism_turismo,
weather_inmet), mas esses arquivos **não fazem parte do catálogo nem da API**
— são mocks de desenvolvimento do Hub. O Intelligence não os consome.

## Região Vale do Ribeira (lista explícita)

`modules/territorial/regions.py` copia a lista de
`data-hub-ribeira/src/ribeira_data_hub/config/vale_do_ribeira.py`: **22
municípios** (o cabeçalho do arquivo do Hub diz 23, mas só 22 estão listados).
Região é sempre uma lista explícita de códigos IBGE — sem ambiguidade.
