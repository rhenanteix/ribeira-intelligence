"""Regiões territoriais — definição explícita por lista de códigos IBGE.

Uma região é SEMPRE uma lista explícita de códigos IBGE, sem ambiguidade sobre
a composição territorial (exigência do spec, seção 7).

Vale do Ribeira: copiado de ``data-hub-ribeira/src/ribeira_data_hub/config/
vale_do_ribeira.py`` (verificado via API do GitHub em 2026-12-05). ATENÇÃO: o
arquivo do Hub diz "23 Municípios" no cabeçalho, mas a lista contém 22
municípios — a lista explícita abaixo é a fonte de verdade aqui (22 códigos).
"""

from __future__ import annotations

VALE_DO_RIBEIRA_MUNICIPALITIES: list[dict[str, str]] = [
    {"code": "3502705", "name": "Apiaí", "uf": "SP"},
    {"code": "3505351", "name": "Barra do Chapéu", "uf": "SP"},
    {"code": "3505401", "name": "Barra do Turvo", "uf": "SP"},
    {"code": "3509254", "name": "Cajati", "uf": "SP"},
    {"code": "3509908", "name": "Cananéia", "uf": "SP"},
    {"code": "3514809", "name": "Eldorado", "uf": "SP"},
    {"code": "3520301", "name": "Iguape", "uf": "SP"},
    {"code": "3520426", "name": "Ilha Comprida", "uf": "SP"},
    {"code": "3521200", "name": "Iporanga", "uf": "SP"},
    {"code": "3522158", "name": "Itaóca", "uf": "SP"},
    {"code": "3522653", "name": "Itapirapuã Paulista", "uf": "SP"},
    {"code": "3523305", "name": "Itariri", "uf": "SP"},
    {"code": "3524600", "name": "Jacupiranga", "uf": "SP"},
    {"code": "3526100", "name": "Juquiá", "uf": "SP"},
    {"code": "3526209", "name": "Juquitiba", "uf": "SP"},
    {"code": "3529906", "name": "Miracatu", "uf": "SP"},
    {"code": "3536208", "name": "Pariquera-Açu", "uf": "SP"},
    {"code": "3537206", "name": "Pedro de Toledo", "uf": "SP"},
    {"code": "3542602", "name": "Registro", "uf": "SP"},
    {"code": "3542800", "name": "Ribeira", "uf": "SP"},
    {"code": "3549953", "name": "São Lourenço da Serra", "uf": "SP"},
    {"code": "3551801", "name": "Sete Barras", "uf": "SP"},
]

REGIONS: dict[str, dict] = {
    "vale-do-ribeira": {
        "id": "vale-do-ribeira",
        "name": "Vale do Ribeira",
        "uf": "SP",
        "municipalities": VALE_DO_RIBEIRA_MUNICIPALITIES,
        "source": "ribeira-data-hub/config/vale_do_ribeira.py",
        "note": "Lista explícita de 22 municípios; o cabeçalho do arquivo do Hub diz 23, mas só 22 estão listados.",
    },
}

PILOT_MUNICIPALITIES = ["3542602", "3514809"]  # Registro/SP e Eldorado/SP


def get_region(region_id: str) -> dict | None:
    return REGIONS.get(region_id)


def region_codes(region_id: str) -> list[str]:
    region = get_region(region_id)
    if region is None:
        return []
    return [m["code"] for m in region["municipalities"]]
