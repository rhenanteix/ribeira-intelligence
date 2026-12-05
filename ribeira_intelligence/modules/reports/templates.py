"""Templates de relatórios estratégicos (Fase 7).

10 tipos do spec, seção 20. ``requires_data=False`` significa que o relatório
sai como relatório de LACUNAS da dimensão quando não há dados — nunca como
panorama inventado. ``requires_municipality=False`` só para o comparativo
regional (que usa uma lista de municípios).
"""

from __future__ import annotations

REPORT_TEMPLATES: dict[str, dict] = {
    "diagnostico-municipal": {
        "title": "Diagnóstico municipal",
        "description": "Perfil consolidado do município: demografia, economia, turismo, insights e lacunas.",
        "dimensions": ["territorial", "economic", "tourism", "gaps"],
        "requires_data": True,
        "requires_municipality": True,
    },
    "panorama-economico": {
        "title": "Panorama econômico",
        "description": "PIB, PIB per capita, VAB setorial, concentração (HHI) e tendências.",
        "dimensions": ["economic"],
        "requires_data": True,
        "requires_municipality": True,
    },
    "panorama-turistico": {
        "title": "Panorama turístico",
        "description": "Oferta turística Cadastur, sazonalidade e lacunas de demanda.",
        "dimensions": ["tourism"],
        "requires_data": True,
        "requires_municipality": True,
    },
    "panorama-empresarial": {
        "title": "Panorama empresarial",
        "description": "Distribuição setorial (proxy VAB/HHI) e lacunas de dados empresariais.",
        "dimensions": ["business"],
        "requires_data": False,
        "requires_municipality": True,
    },
    "panorama-educacional": {
        "title": "Panorama educacional",
        "description": "Relatório de lacunas educacionais: sem indicador no catálogo do Hub.",
        "dimensions": ["education"],
        "requires_data": False,
        "requires_municipality": True,
    },
    "panorama-ambiental": {
        "title": "Panorama ambiental",
        "description": "Contexto territorial real e lacunas ambientais (sem diagnóstico conclusivo).",
        "dimensions": ["environmental"],
        "requires_data": False,
        "requires_municipality": True,
    },
    "comparativo-regional": {
        "title": "Comparativo regional",
        "description": "População e PIB dos municípios do Vale do Ribeira, com ranking.",
        "dimensions": ["territorial", "economic"],
        "requires_data": True,
        "requires_municipality": False,
    },
    "oportunidades": {
        "title": "Relatório de oportunidades",
        "description": "Oportunidades geradas (Fase 4) com evidências, por município.",
        "dimensions": ["opportunities"],
        "requires_data": True,
        "requires_municipality": True,
    },
    "maturidade-digital": {
        "title": "Relatório de maturidade digital",
        "description": "Relatório de lacunas: maturidade digital depende do Ribeira Readiness.",
        "dimensions": ["business", "digital"],
        "requires_data": False,
        "requires_municipality": True,
    },
    "executivo-institucional": {
        "title": "Relatório executivo institucional",
        "description": "Resumo executivo por dimensão, com cobertura e limitações.",
        "dimensions": ["territorial", "economic", "tourism", "business", "education", "environmental"],
        "requires_data": True,
        "requires_municipality": True,
    },
}

METHODOLOGY_REPORTS = (
    "Reports Engine v1 (2026-12-05-v1): relatório em JSON estruturado montado a "
    "partir das séries do Data Hub, dos insights/oportunidades/scores do banco "
    "próprio e das lacunas documentadas. Resumo executivo gerado a partir dos "
    "números — quando não há dados, o resumo diz isso. CSV/PDF: exportação "
    "prevista para etapa posterior; o download devolve o JSON estruturado. "
    "Ver docs/REPORTS.md."
)
