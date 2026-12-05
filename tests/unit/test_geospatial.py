"""Testes unitários da Geo Intelligence (Fase 6) — validação de geometria pura."""

from ribeira_intelligence.modules.geospatial.service import (
    _extract_coordinates,
    validate_geometry,
)


def test_validate_geometry_polygon_valido():
    geometry = {
        "type": "Polygon",
        "coordinates": [[[-48.0, -24.5], [-47.8, -24.5], [-47.8, -24.6], [-48.0, -24.6], [-48.0, -24.5]]],
    }
    assert validate_geometry(geometry) is True


def test_validate_geometry_multipolygon_valido():
    geometry = {
        "type": "MultiPolygon",
        "coordinates": [[[[-48.0, -24.5], [-47.8, -24.5], [-47.8, -24.6], [-48.0, -24.5]]]],
    }
    assert validate_geometry(geometry) is True


def test_validate_geometry_rejeita_tipo_e_coordenada_invalida():
    assert validate_geometry({"type": "Point", "coordinates": [-48.0, -24.5]}) is False
    assert validate_geometry({"type": "Polygon", "coordinates": []}) is False
    assert validate_geometry(None) is False
    assert validate_geometry("não é geometria") is False
    # Longitude fora do intervalo: geometria inválida, nunca plotada.
    assert (
        validate_geometry(
            {"type": "Polygon", "coordinates": [[[999.0, -24.5], [-47.8, -24.5], [-47.8, -24.6], [999.0, -24.5]]]}
        )
        is False
    )
    assert (
        validate_geometry(
            {"type": "Polygon", "coordinates": [[[-48.0, -95.0], [-47.8, -24.5], [-47.8, -24.6], [-48.0, -95.0]]]}
        )
        is False
    )


def test_extract_coordinates_sem_coordenadas_retorna_none():
    # Prestador como vem do Hub hoje: sem latitude/longitude.
    assert _extract_coordinates({"name": "Hotel", "category": "accommodation"}) is None
    assert _extract_coordinates({}) is None


def test_extract_coordinates_quando_o_hub_exposer():
    assert _extract_coordinates({"latitude": -24.5, "longitude": -48.0}) == (-48.0, -24.5)
    assert _extract_coordinates({"lat": -24.5, "lon": -48.0}) == (-48.0, -24.5)
    # Coordenada inválida é descartada, não usada.
    assert _extract_coordinates({"latitude": -24.5, "longitude": 999.0}) is None
