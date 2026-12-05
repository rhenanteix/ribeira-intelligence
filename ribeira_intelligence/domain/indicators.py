"""Catálogo de indicadores — SÓ o que existe de verdade no Data Hub.

Fonte verificada: ``data-hub-ribeira/src/ribeira_data_hub/catalog/datasets.py``
(lido via API do GitHub em 2026-12-05; 19 datasets). Nenhum código aqui foi
inventado: se um indicador não está nesta lista, o Intelligence o trata como
indisponível, com as fontes necessárias — nunca com valor inventado ou 0.

Observação: o repo do Hub tem CSVs mock (``data/mock/vale_do_ribeira/``:
education_inep, employment_caged, finance_siconfi, labor_rais, tourism,
weather), mas eles NÃO fazem parte do catálogo nem da API — são mocks de
desenvolvimento do Hub e não são usados como dados reais aqui.
"""

from __future__ import annotations

# Indicadores reais, com os metadados do catálogo do Hub.
REAL_INDICATORS: list[dict[str, str]] = [
    {"code": "population_estimate", "name": "Estimativa populacional", "source": "IBGE", "unit": "persons", "frequency": "annual", "external_id": "6579", "category": "demographic"},
    {"code": "census_population", "name": "População censitária", "source": "IBGE", "unit": "persons", "frequency": "decennial", "external_id": "4714", "category": "demographic"},
    {"code": "census_territorial_area", "name": "Área territorial (censo)", "source": "IBGE", "unit": "km2", "frequency": "decennial", "external_id": "4714", "category": "demographic"},
    {"code": "population_density", "name": "Densidade demográfica", "source": "IBGE", "unit": "persons/km2", "frequency": "decennial", "external_id": "4714", "category": "demographic"},
    {"code": "municipality_gdp", "name": "PIB municipal", "source": "IBGE", "unit": "BRL", "frequency": "annual", "external_id": "5938", "category": "economic"},
    {"code": "municipality_gdp_per_capita", "name": "PIB per capita", "source": "IBGE", "unit": "BRL", "frequency": "annual", "external_id": "5938", "category": "economic"},
    {"code": "agriculture_gva", "name": "Valor adicionado bruto — agropecuária", "source": "IBGE", "unit": "BRL", "frequency": "annual", "external_id": "5938", "category": "economic"},
    {"code": "industry_gva", "name": "Valor adicionado bruto — indústria", "source": "IBGE", "unit": "BRL", "frequency": "annual", "external_id": "5938", "category": "economic"},
    {"code": "services_gva", "name": "Valor adicionado bruto — serviços", "source": "IBGE", "unit": "BRL", "frequency": "annual", "external_id": "5938", "category": "economic"},
    {"code": "public_administration_gva", "name": "Valor adicionado bruto — administração pública", "source": "IBGE", "unit": "BRL", "frequency": "annual", "external_id": "5938", "category": "economic"},
    {"code": "registered_accommodation_providers", "name": "Prestadores de hospedagem cadastrados", "source": "MTUR", "unit": "providers", "frequency": "monthly", "external_id": "cadastur", "category": "tourism"},
    {"code": "registered_food_service_providers", "name": "Prestadores de alimentação cadastrados", "source": "MTUR", "unit": "providers", "frequency": "monthly", "external_id": "cadastur", "category": "tourism"},
    {"code": "registered_travel_agencies", "name": "Agências de viagem cadastradas", "source": "MTUR", "unit": "providers", "frequency": "monthly", "external_id": "cadastur", "category": "tourism"},
    {"code": "registered_tourism_providers", "name": "Prestadores turísticos cadastrados", "source": "MTUR", "unit": "providers", "frequency": "monthly", "external_id": "cadastur", "category": "tourism"},
    {"code": "municipality_geometries", "name": "Geometrias municipais", "source": "IBGE", "unit": "geometry", "frequency": "annual", "external_id": "ibge_malha_municipios", "category": "geospatial"},
    {"code": "immediate_regions", "name": "Regiões imediatas", "source": "IBGE", "unit": "geometry", "frequency": "annual", "external_id": "ibge_regioes_imediatas", "category": "geospatial"},
    {"code": "intermediate_regions", "name": "Regiões intermediárias", "source": "IBGE", "unit": "geometry", "frequency": "annual", "external_id": "ibge_regioes_intermediarias", "category": "geospatial"},
    {"code": "microregions", "name": "Microrregiões", "source": "IBGE", "unit": "geometry", "frequency": "annual", "external_id": "ibge_microrregioes", "category": "geospatial"},
    {"code": "mesoregions", "name": "Mesorregiões", "source": "IBGE", "unit": "geometry", "frequency": "annual", "external_id": "ibge_mesorregioes", "category": "geospatial"},
]

REAL_INDICATOR_CODES: set[str] = {item["code"] for item in REAL_INDICATORS}

# Indicadores numéricos (séries analisáveis; geometrias não entram em cálculos).
NUMERIC_INDICATOR_CODES: set[str] = {
    item["code"] for item in REAL_INDICATORS if item["unit"] not in ("geometry",)
}

# Indicadores projetáveis (Fase 7): séries numéricas com frequência anual ou
# mensal. Decenais (censo) e geometrias não são projetáveis.
FORECASTABLE_INDICATORS: list[str] = [
    "population_estimate",
    "municipality_gdp",
    "municipality_gdp_per_capita",
    "agriculture_gva",
    "industry_gva",
    "services_gva",
    "public_administration_gva",
    "registered_accommodation_providers",
    "registered_food_service_providers",
    "registered_travel_agencies",
    "registered_tourism_providers",
]

ECONOMIC_INDICATORS: list[str] = [
    "municipality_gdp",
    "municipality_gdp_per_capita",
    "agriculture_gva",
    "industry_gva",
    "services_gva",
    "public_administration_gva",
]

GVA_INDICATORS: list[str] = [
    "agriculture_gva",
    "industry_gva",
    "services_gva",
    "public_administration_gva",
]

DEMOGRAPHIC_INDICATORS: list[str] = [
    "population_estimate",
    "census_population",
    "census_territorial_area",
    "population_density",
]

# Indicadores Cadastur (MTUR) — a única oferta turística real no catálogo.
# Unidade: prestadores cadastrados; frequência mensal; granularidade: município.
# Não há desagregação por guias, nem capacidade (leitos/quartos), nem ocupação:
# o conector Cadastur do Hub tem collect() vazio (stub) e o catálogo só traz
# estas 4 contagens. Ver docs/TOURISM_INTELLIGENCE.md (Fase 3).
TOURISM_INDICATORS: list[str] = [
    "registered_accommodation_providers",
    "registered_food_service_providers",
    "registered_travel_agencies",
    "registered_tourism_providers",
]

TOURISM_CATEGORY_INDICATORS: list[str] = [
    "registered_accommodation_providers",
    "registered_food_service_providers",
    "registered_travel_agencies",
]

# Indicadores previstos no spec que NÃO existem no catálogo do Hub.
# Cada um vira "unavailable" com as fontes necessárias — nunca valor inventado.
UNAVAILABLE_INDICATORS: list[dict[str, object]] = [
    {"code": "formal_employment", "name": "Empregos formais", "required_sources": ["CAGED", "RAIS"], "reason": "not_in_data_hub_catalog", "note": "Integração CAGED/RAIS é a Fase 08 planejada do Hub."},
    {"code": "admissions", "name": "Admissões", "required_sources": ["CAGED"], "reason": "not_in_data_hub_catalog", "note": "Integração CAGED/RAIS é a Fase 08 planejada do Hub."},
    {"code": "dismissals", "name": "Desligamentos", "required_sources": ["CAGED"], "reason": "not_in_data_hub_catalog", "note": "Integração CAGED/RAIS é a Fase 08 planejada do Hub."},
    {"code": "employment_balance", "name": "Saldo de empregos", "required_sources": ["CAGED"], "reason": "not_in_data_hub_catalog", "note": "Derivado de admissões menos desligamentos; depende do CAGED."},
    {"code": "number_of_businesses", "name": "Quantidade de empresas", "required_sources": ["Receita Federal (CNPJ)", "RAIS"], "reason": "not_in_data_hub_catalog", "note": "Sem fonte empresarial no catálogo atual."},
    {"code": "business_openings", "name": "Abertura de empresas", "required_sources": ["Receita Federal (CNPJ)"], "reason": "not_in_data_hub_catalog", "note": "Sem fonte empresarial no catálogo atual."},
    {"code": "business_closures", "name": "Encerramento de empresas", "required_sources": ["Receita Federal (CNPJ)"], "reason": "not_in_data_hub_catalog", "note": "Sem fonte empresarial no catálogo atual."},
    {"code": "cnae_distribution", "name": "Distribuição por CNAE", "required_sources": ["Receita Federal (CNPJ)", "RAIS"], "reason": "not_in_data_hub_catalog", "note": "Sem fonte empresarial no catálogo atual."},
    {"code": "age_distribution", "name": "Distribuição etária", "required_sources": ["IBGE (Censo)"], "reason": "not_in_data_hub_catalog", "note": "O catálogo tem população total, mas não faixas etárias."},
    {"code": "income", "name": "Renda", "required_sources": ["IBGE (Censo/PNAD)"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de renda no catálogo atual."},
    # --- Turismo (Fase 3): demanda, perfil e sustentabilidade não existem no catálogo.
    {"code": "hotel_occupancy_rate", "name": "Ocupação hoteleira", "required_sources": ["Parceiros de hospedagem", "Pesquisas municipais de turismo"], "reason": "not_in_data_hub_catalog", "note": "Cadastur conta prestadores, não ocupação nem leitos."},
    {"code": "accommodation_capacity", "name": "Capacidade instalada (leitos/quartos)", "required_sources": ["Cadastur (detalhado)", "Inventários municipais"], "reason": "not_in_data_hub_catalog", "note": "Cadastur conta prestadores, não capacidade."},
    {"code": "visitor_count", "name": "Visitantes registrados (fluxo efetivo)", "required_sources": ["Registros de visitação", "Ribeira Explore", "Ribeira Events"], "reason": "not_in_data_hub_catalog", "note": "Fluxo efetivamente registrado; nunca inferido de buscas ou cliques."},
    {"code": "digital_interest", "name": "Interesse digital (buscas/cliques)", "required_sources": ["Ribeira Explore (analytics)"], "reason": "not_in_data_hub_catalog", "note": "Interesse digital NÃO é visita realizada; sem fonte integrada."},
    {"code": "visitor_origin", "name": "Origem dos visitantes", "required_sources": ["Pesquisas próprias via QR Code", "Registros de visitação"], "reason": "not_in_data_hub_catalog", "note": "Sem pesquisa de perfil integrada."},
    {"code": "visitor_profile", "name": "Perfil dos visitantes", "required_sources": ["Pesquisas próprias via QR Code"], "reason": "not_in_data_hub_catalog", "note": "Motivação, idade e perfil dependem de pesquisa própria."},
    {"code": "average_stay", "name": "Tempo médio de permanência", "required_sources": ["Pesquisas próprias via QR Code", "Sistemas de reservas"], "reason": "not_in_data_hub_catalog", "note": "Sem fonte de permanência integrada."},
    {"code": "visitor_spending", "name": "Gastos turísticos", "required_sources": ["Pesquisas próprias via QR Code", "Parceiros"], "reason": "not_in_data_hub_catalog", "note": "Sem fonte de gasto integrada."},
    {"code": "visitor_satisfaction", "name": "Satisfação dos visitantes", "required_sources": ["Pesquisas próprias via QR Code"], "reason": "not_in_data_hub_catalog", "note": "Sem pesquisa de satisfação integrada."},
    {"code": "tourism_events", "name": "Eventos turísticos", "required_sources": ["Ribeira Events", "Inventários municipais"], "reason": "not_in_data_hub_catalog", "note": "Sem inventário de eventos no catálogo."},
    {"code": "attractions_inventory", "name": "Inventário de atrativos naturais e culturais", "required_sources": ["Inventários municipais", "Ribeira Explore"], "reason": "not_in_data_hub_catalog", "note": "Sem inventário de atrativos no catálogo."},
    {"code": "tour_guides", "name": "Guias de turismo (desagregado)", "required_sources": ["Cadastur (detalhado)"], "reason": "not_in_data_hub_catalog", "note": "O total agregado existe (registered_tourism_providers), mas sem desagregação por guias."},
    {"code": "tourism_sustainability", "name": "Indicadores de sustentabilidade turística", "required_sources": ["Ribeira Sustain", "Inventários municipais"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de sustentabilidade no catálogo."},
    # --- Empresas / maturidade digital (Fase 3): sem fonte empresarial no catálogo.
    {"code": "digital_presence", "name": "Presença digital das empresas", "required_sources": ["Ribeira Readiness"], "reason": "not_in_data_hub_catalog", "note": "Depende de diagnóstico de maturidade digital por empresa (Readiness)."},
    {"code": "digital_maturity_index", "name": "Maturidade digital agregada", "required_sources": ["Ribeira Readiness"], "reason": "not_in_data_hub_catalog", "note": "O Intelligence analisa resultados consolidados; o Readiness aplica os diagnósticos."},
    {"code": "formalization_rate", "name": "Indicadores de formalização", "required_sources": ["Receita Federal (CNPJ)", "RAIS"], "reason": "not_in_data_hub_catalog", "note": "Sem fonte empresarial no catálogo atual."},
    {"code": "training_needs_index", "name": "Necessidades de capacitação", "required_sources": ["Ribeira Readiness", "CAGED/RAIS"], "reason": "not_in_data_hub_catalog", "note": "Depende de diagnóstico por empresa e de dados de emprego."},
    # --- Educação (Fase 5): ZERO indicadores educacionais no catálogo do Hub.
    # O conector INEP existe no código do Hub (inep_education, CKAN, datasets
    # school_census/enem_microdata/ideb/higher_education_census/
    # basic_education_assessment/school_infrastructure/teacher_census, tabela
    # domain.education_inep), mas NÃO está no catálogo DATASETS nem é exposto
    # por nenhum endpoint da API — por isso nada aqui é consumível via contrato.
    # Ver docs/EDUCATION_INTELLIGENCE.md.
    {"code": "school_enrollment", "name": "Matrículas (educação básica)", "required_sources": ["INEP (Censo Escolar)"], "reason": "not_in_data_hub_catalog", "note": "Conector INEP existe no código do Hub, mas não está publicado no catálogo nem na API."},
    {"code": "ideb", "name": "IDEB", "required_sources": ["INEP (IDEB)"], "reason": "not_in_data_hub_catalog", "note": "Conector INEP existe no código do Hub, mas não está publicado no catálogo nem na API."},
    {"code": "higher_education_enrollment", "name": "Matrículas (educação superior)", "required_sources": ["INEP (Censo da Educação Superior)", "e-MEC"], "reason": "not_in_data_hub_catalog", "note": "Conector INEP existe no código do Hub, mas não está publicado no catálogo nem na API."},
    {"code": "technical_courses", "name": "Cursos técnicos", "required_sources": ["INEP (Censo Escolar)", "e-MEC"], "reason": "not_in_data_hub_catalog", "note": "Oferta de qualificação profissional por município."},
    {"code": "institutions_count", "name": "Instituições de ensino", "required_sources": ["INEP (Censo Escolar)", "e-MEC"], "reason": "not_in_data_hub_catalog", "note": "Sem contagem de instituições no catálogo atual."},
    {"code": "courses_offered", "name": "Cursos ofertados", "required_sources": ["INEP (Censo Escolar)", "e-MEC", "Censo da Educação Superior"], "reason": "not_in_data_hub_catalog", "note": "Distribuição territorial dos cursos por município."},
    {"code": "teacher_count", "name": "Docentes", "required_sources": ["INEP (Censo Escolar)"], "reason": "not_in_data_hub_catalog", "note": "Conector INEP prevê teacher_census, mas não publicado."},
    {"code": "school_infrastructure", "name": "Infraestrutura escolar", "required_sources": ["INEP (Censo Escolar)"], "reason": "not_in_data_hub_catalog", "note": "Conector INEP prevê school_infrastructure, mas não publicado."},
    {"code": "literacy_rate", "name": "Taxa de alfabetização", "required_sources": ["IBGE (Censo)"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de alfabetização no catálogo atual."},
    # --- Ambiental (Fase 5): ZERO indicadores ambientais no catálogo do Hub.
    # O conector INMET existe no código do Hub (inmet_weather, estações e
    # histórico diário/horário, tabela domain.weather_inmet), mas NÃO está no
    # catálogo DATASETS nem é exposto por nenhum endpoint da API. O router
    # geospatial do Hub existe e é real (geometria, vizinhos, indicadores
    # espaciais) — é contexto territorial, não indicador ambiental.
    # Ver docs/ENVIRONMENTAL_INTELLIGENCE.md.
    {"code": "vegetation_cover", "name": "Cobertura vegetal", "required_sources": ["MapBiomas"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de cobertura vegetal no catálogo atual."},
    {"code": "land_use", "name": "Uso e ocupação do solo", "required_sources": ["MapBiomas"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de uso do solo no catálogo atual."},
    {"code": "protected_areas", "name": "Áreas protegidas / unidades de conservação", "required_sources": ["SNUC", "ICMBio"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de áreas protegidas no catálogo atual."},
    {"code": "water_resources", "name": "Recursos hídricos", "required_sources": ["ANA", "SNIS"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de recursos hídricos no catálogo atual."},
    {"code": "sanitation_coverage", "name": "Saneamento (água e esgoto)", "required_sources": ["SNIS"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de saneamento no catálogo atual."},
    {"code": "solid_waste", "name": "Resíduos sólidos", "required_sources": ["SNIS", "Municípios"], "reason": "not_in_data_hub_catalog", "note": "Sem indicador de resíduos sólidos no catálogo atual."},
    {"code": "climate_indicators", "name": "Indicadores climáticos", "required_sources": ["INMET"], "reason": "not_in_data_hub_catalog", "note": "Conector INMET existe no código do Hub, mas não está publicado no catálogo nem na API."},
    {"code": "territorial_sustainability", "name": "Sustentabilidade territorial", "required_sources": ["Ribeira Sustain", "MapBiomas", "SNIS"], "reason": "not_in_data_hub_catalog", "note": "Depende do Ribeira Sustain e de fontes ambientais."},
]

# Indicadores previstos de educação/ambiental que NÃO existem no catálogo.
# Nenhum dos dois tem indicador real — as dimensões existem só como lacuna
# documentada até as fontes serem publicadas no Hub. Ver Fase 5.
EDUCATION_UNAVAILABLE_CODES: list[str] = [
    "school_enrollment",
    "ideb",
    "higher_education_enrollment",
    "technical_courses",
    "institutions_count",
    "courses_offered",
    "teacher_count",
    "school_infrastructure",
    "literacy_rate",
]

ENVIRONMENTAL_UNAVAILABLE_CODES: list[str] = [
    "vegetation_cover",
    "land_use",
    "protected_areas",
    "water_resources",
    "sanitation_coverage",
    "solid_waste",
    "climate_indicators",
    "territorial_sustainability",
]

UNAVAILABLE_INDICATOR_CODES: set[str] = {item["code"] for item in UNAVAILABLE_INDICATORS}


def get_indicator_meta(code: str) -> dict[str, str] | None:
    for item in REAL_INDICATORS:
        if item["code"] == code:
            return item
    return None


def get_unavailable_meta(code: str) -> dict[str, object] | None:
    for item in UNAVAILABLE_INDICATORS:
        if item["code"] == code:
            return item
    return None
