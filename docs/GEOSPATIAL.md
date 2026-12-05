# Geo Intelligence — geoespacial (Fase 6)

## Fonte

Router geospatial do Data Hub, verificado no código
(`src/ribeira_data_hub/api/routers/geospatial.py`):

| Endpoint do Hub | Uso no Intelligence |
|---|---|
| `GET /api/v1/geo/municipalities/{code}/geometry?simplified=` | boundaries, density (área), heatmap (centróide), coverage |
| `GET /api/v1/geo/municipalities/{code}/neighbors` | contexto (overview ambiental, Fase 5) |
| `GET /api/v1/geo/municipalities/{code}/spatial-indicators` | contexto (overview ambiental, Fase 5) |
| `GET /api/v1/geo/municipalities/{code}/centroid` e `/bbox` | já vêm embutidos na geometria; não chamados separadamente |
| `GET /api/v1/geo/regional-groups` | verificado, não usado nesta fase |

## CRS

O router do Hub **não declara o CRS explicitamente**. As coordenadas vêm de
`ST_AsGeoJSON` em ordem longitude/latitude, padrão da malha municipal do
IBGE — o Intelligence as trata como **EPSG:4326** e valida os intervalos
(lon −180..180, lat −90..90). Coordenada fora do intervalo invalida a
geometria inteira (nunca plotada com valor errado). Se o Hub declarar outro
CRS no futuro, a validação deve ser revista — está registrado como
limitação nos endpoints.

## Endpoints

| Endpoint | O que devolve |
|---|---|
| `GET /api/v1/geo/{ibge}/boundaries` | GeoJSON `FeatureCollection` com 1 Feature (Polygon/MultiPolygon), área, CRS |
| `GET /api/v1/geo/{ibge}/points-of-interest` | Prestadores Cadastur (nome/categoria) + GeoJSON com os georreferenciados |
| `GET /api/v1/geo/{ibge}/density` | Área, população, densidade calculada, indicador de densidade do Hub, prestadores/km² |
| `GET /api/v1/geo/{ibge}/services` | Prestadores por categoria + por km² |
| `GET /api/v1/geo/{ibge}/heatmap?weight=` | Pontos (centróide + peso) por município da região, prontos para mapa de calor |
| `GET /api/v1/geo/{ibge}/coverage` | Cobertura de geometria na região (quantos dos 22 municípios têm geometria) |

O backend **não renderiza mapas**: devolve GeoJSON/JSON estruturado; a
renderização é do frontend da Ribeira Connect.

## Pontos de interesse — por que não há coordenadas

`silver.tourism_providers` no Hub (migração 0002) tem só `provider_key`,
`name`, `category`, `municipality_code`, `status`, `reference_date` e
`run_id` — **nenhuma coluna de latitude/longitude**. Por isso o endpoint
retorna os prestadores sem coordenadas (`has_coordinates: false`,
`georeferenced_count: 0`) e o GeoJSON vazio, com o motivo e as fontes
necessárias (Cadastur detalhado com coordenadas, inventários municipais).
O parser aceita `latitude`/`longitude` (ou geometria Point) se o Hub passar
a expor — sem mudar o contrato.

## Densidade — dois números, sem esconder a diferença

- **Calculada**: população estimada / área da geometria.
- **Indicador do Hub**: `population_density` (censo, IBGE 4714).

Os dois são reportados lado a lado com os períodos de referência. Podem
divergir (períodos e fontes diferentes) — a divergência é informação, não
erro a ser escondido.

## Heatmap — dados preparados, não renderizados

Cada ponto é o centróide do município + um peso:

- `weight=providers_per_1000` (padrão): prestadores Cadastur por 1.000 hab.
- `weight=population_density`: densidade demográfica do Hub.

Municípios sem centróide ou sem o indicador do peso ficam fora e são
listados em `municipalities_without_data`. O peso é uma agregação municipal
— não é densidade kernel nem interpolação: o frontend decide a renderização.

## Cobertura

`coverage` = fração dos 22 municípios do Vale do Ribeira com geometria
carregada em `silver.municipality_geometries`. Sem geometria, o município
fica fora de boundaries, density (área) e heatmap (centróide).

## PostGIS — preparação (não implementado nesta fase)

Não há PostGIS próprio na Fase 6: não havia banco geoespacial validado
neste ambiente (o Postgres nem o Docker estavam disponíveis — a migration
foi validada só como smoke em SQLite, como nas fases anteriores). O que
ficou pronto para quando houver Postgres+PostGIS:

```sql
-- Modelagem futura (não aplicada): geometrias próprias do Intelligence,
-- espelhando o que hoje só vem via API do Hub.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE TABLE geo.municipality_boundaries (
    ibge_code VARCHAR(7) PRIMARY KEY,
    name VARCHAR(200),
    uf VARCHAR(2),
    area_km2 DOUBLE PRECISION,
    geometry geometry(MultiPolygon, 4326) NOT NULL,
    centroid geometry(Point, 4326),
    source VARCHAR(128) NOT NULL DEFAULT 'ribeira-data-hub',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_municipality_boundaries_geom
    ON geo.municipality_boundaries USING GIST (geometry);
```

Com isso, as consultas que hoje são "por município, via API do Hub"
viram consultas espaciais no próprio banco: `ST_Within`,
`ST_Distance`, `ST_Contains`, agregações por região e densidade de
serviços por área — sem tocar no banco do Hub. A validação contra
Postgres 16 + PostGIS é pendência da Fase 7/8 (junto com a validação da
migration contra Postgres real). Nada no código da Fase 6 depende de
PostGIS: os endpoints continuam funcionando via API do Hub.

## Licenças das fontes

- Geometrias: IBGE (malha municipal) — dados públicos, via Data Hub.
- Prestadores: MTUR/Cadastur — dados públicos, via Data Hub.
- O Intelligence não redistribui geometria de terceiros além do que o
  próprio Hub já expõe; não há dado licenciado de mobilidade nesta fase.
