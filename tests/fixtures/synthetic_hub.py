"""Fixtures SINTÉTICAS — dados fictícios usados SOMENTE em testes, nunca como dados reais.

Município-piloto sintético: Registro/SP 3542602 (código real, valores inventados
apenas para exercitar o código).
"""

SYNTHETIC_MUNICIPALITIES = [
    {"ibge_code": "3542602", "name": "Registro", "uf": "SP", "population": 60000},
    {"ibge_code": "3514809", "name": "Eldorado", "uf": "SP"},
]

SYNTHETIC_INDICATORS = [
    {
        "indicator": "population",
        "value": 60000,
        "unit": "habitantes",
        "reference_period": "2024",
        "updated_at": "2025-01-15",
        "source": "ibge",
    },
    {
        "indicator": "gdp_per_capita",
        "value": 35000.5,
        "unit": "BRL",
        "reference_period": "2023",
        "source": "ibge",
    },
    # Indicador sem valor: deve virar status unavailable, nunca 0.
    {"indicator": "hotel_occupancy_rate", "value": None, "source": "cadastur"},
]

SYNTHETIC_CATALOG = [
    {"code": "population"},
    {"code": "gdp_per_capita"},
    {"code": "hotel_occupancy_rate"},
    {"code": "formal_employment"},  # ausente no município -> unavailable
]

SYNTHETIC_HISTORY = [
    {"period": "2022", "value": 58000},
    {"period": "2023", "value": 59000},
    {"period": "2024", "value": 60000},
]

# Séries sintéticas por (indicador, município) — só para os testes da Fase 2.
# Valores inventados, identificados como sintéticos (nunca dados reais).
SYNTHETIC_HISTORY_BY_KEY = {
    ("population_estimate", "3542602"): [
        {"period": "2022", "value": 58000},
        {"period": "2023", "value": 59000},
        {"period": "2024", "value": 60000},
    ],
    ("population_estimate", "3514809"): [
        {"period": "2022", "value": 15000},
        {"period": "2023", "value": 15500},
        {"period": "2024", "value": 16000},
    ],
    ("municipality_gdp", "3542602"): [
        {"period": "2022", "value": 1_000_000_000},
        {"period": "2023", "value": 1_100_000_000},
        {"period": "2024", "value": 1_210_000_000},
    ],
    ("municipality_gdp", "3514809"): [
        {"period": "2022", "value": 300_000_000},
        {"period": "2023", "value": 330_000_000},
        {"period": "2024", "value": 363_000_000},
    ],
    ("municipality_gdp_per_capita", "3542602"): [
        {"period": "2022", "value": 17000},
        {"period": "2023", "value": 18500},
        {"period": "2024", "value": 20000},
    ],
    ("municipality_gdp_per_capita", "3514809"): [
        {"period": "2022", "value": 19000},
        {"period": "2023", "value": 20000},
        {"period": "2024", "value": 21000},
    ],
    # Períodos disjuntos de propósito: sem período comum entre os municípios.
    ("census_population", "3542602"): [
        {"period": "2022", "value": 60000},
    ],
    ("census_population", "3514809"): [
        {"period": "2010", "value": 15000},
    ],
}

# Indicadores turísticos sintéticos (Cadastur) para Registro — Fase 3.
# Total (50) maior que a soma das 3 categorias (40): o total agregado inclui
# outras categorias (guias, etc.) sem desagregação no catálogo.
SYNTHETIC_TOURISM_INDICATORS = [
    {"indicator": "registered_tourism_providers", "value": 50, "unit": "providers", "reference_period": "2024-12", "source": "mtur"},
    {"indicator": "registered_accommodation_providers", "value": 10, "unit": "providers", "reference_period": "2024-12", "source": "mtur"},
    {"indicator": "registered_food_service_providers", "value": 25, "unit": "providers", "reference_period": "2024-12", "source": "mtur"},
    {"indicator": "registered_travel_agencies", "value": 5, "unit": "providers", "reference_period": "2024-12", "source": "mtur"},
]

# Prestadores detalhados sintéticos (silver.tourism_providers) — Fase 3.
SYNTHETIC_TOURISM_PROVIDERS = [
    {"municipality_code": "3542602", "name": "Hotel Sintético", "category": "accommodation"},
    {"municipality_code": "3542602", "name": "Restaurante Sintético", "category": "food_service"},
    {"municipality_code": "3542602", "name": "Agência Sintética", "category": "travel_agency"},
]

# Série MENSAL sintética (12 meses) para testar a elegibilidade de sazonalidade.
SYNTHETIC_MONTHLY_HISTORY = [
    {"period": f"2024-{m:02d}", "value": 40 + m} for m in range(1, 13)
]

SYNTHETIC_HISTORY_BY_KEY.update(
    {
        ("registered_tourism_providers", "3542602"): SYNTHETIC_MONTHLY_HISTORY,
    }
)

# Indicadores econômicos sintéticos completos (VAB setorial) para Registro e Eldorado.
# Geometria sintética (router geospatial do Hub) — Fase 5. Valores coerentes
# com Registro/SP de mentirinha: área ~722 km², centróide aproximado.
SYNTHETIC_GEOMETRY = {
    "territory_code": "3542602",
    "territory_name": "Registro",
    "uf": "SP",
    "geometry": {"type": "Polygon", "coordinates": [[[-48.0, -24.5], [-47.8, -24.5], [-47.8, -24.6], [-48.0, -24.6], [-48.0, -24.5]]]},
    "geometry_simplified": None,
    "area_km2": 722.0,
    "centroid": {"type": "Point", "coordinates": [-47.9, -24.55]},
    "bbox": {"type": "Polygon", "coordinates": [[[-48.0, -24.6], [-47.8, -24.6], [-47.8, -24.5], [-48.0, -24.5], [-48.0, -24.6]]]},
}

SYNTHETIC_NEIGHBORS = [
    {"neighbor_code": "3514809", "neighbor_name": "Eldorado", "shared_border_length_km": 12.5},
    {"neighbor_code": "3542603", "neighbor_name": "Vizinho Sintético", "shared_border_length_km": 8.0},
]

SYNTHETIC_ECONOMIC_INDICATORS = {
    "3542602": [
        {"indicator": "population_estimate", "value": 60000, "unit": "persons", "reference_period": "2024", "source": "ibge"},
        {"indicator": "municipality_gdp", "value": 1_210_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "municipality_gdp_per_capita", "value": 20000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "agriculture_gva", "value": 200_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "industry_gva", "value": 300_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "services_gva", "value": 600_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "public_administration_gva", "value": 100_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "census_territorial_area", "value": 600, "unit": "km2", "reference_period": "2022", "source": "ibge"},
    ],
    "3514809": [
        {"indicator": "population_estimate", "value": 16000, "unit": "persons", "reference_period": "2024", "source": "ibge"},
        {"indicator": "municipality_gdp", "value": 363_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "municipality_gdp_per_capita", "value": 21000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "agriculture_gva", "value": 150_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "industry_gva", "value": 20_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "services_gva", "value": 100_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
        {"indicator": "public_administration_gva", "value": 80_000_000, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
    ],
}
