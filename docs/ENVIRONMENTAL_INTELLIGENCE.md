# Inteligência ambiental — Ribeira Intelligence (Fase 5)

## Auditoria ambiental (feita antes de codificar)

Fontes verificadas: `data-hub-ribeira/src/ribeira_data_hub/catalog/datasets.py`
(19 datasets), `src/ribeira_data_hub/connectors/domain/inmet.py`,
`src/ribeira_data_hub/api/routers/geospatial.py` (lidos via API do GitHub em
2026-12-05).

**Resultado: ZERO indicadores ambientais no catálogo do Hub.** Não há
cobertura vegetal, uso do solo, áreas protegidas, recursos hídricos,
saneamento, resíduos sólidos, pressões ambientais nem indicadores climáticos
no catálogo.

### O conector INMET existe — mas não está publicado

O Hub tem um conector INMET completo no código (`inmet_weather`, registrado
em `connectors/__init__.py`):

| Item | Detalhe |
|---|---|
| Base | `https://apitempo.inmet.gov.br` (sem autenticação) |
| Datasets previstos | `automatic_stations`, `conventional_stations`, `historical_daily`, `historical_hourly`, `forecast`, `alerts` |
| `collect()` | Implementado (estações por município, histórico diário/mensal, validação) |
| Tabela de destino | `domain.weather_inmet` (upsert por município + ano + mês + dia + indicador + estação) |
| Variáveis | Temperatura, umidade, pressão, vento, radiação, chuva |

**Mas**: ele NÃO está no catálogo `DATASETS` e NENHUM endpoint da API do Hub
expõe observações climáticas. Como no INEP (Fase 5, educação), existe o
caminho de ingestão, mas não existe contrato consumível. E clima, sozinho,
não cobre vegetação, solo, água ou saneamento — a dimensão precisa de
MapBiomas, SNUC/ICMBio, ANA e SNIS de qualquer forma.

### O que existe de verdade: o router geospatial do Hub

O router `geospatial` do Hub é real e verificado (Fase 5) — e é a única
fonte ambiental-adjacente consumível:

| Endpoint do Hub | Dado | Uso no Intelligence |
|---|---|---|
| `GET /api/v1/geo/municipalities/{code}/geometry` | Geometria, área (km²), centróide, bbox | Overview ambiental (contexto) |
| `GET /api/v1/geo/municipalities/{code}/neighbors` | Municípios vizinhos + borda compartilhada | Overview ambiental (contexto) |
| `GET /api/v1/geo/municipalities/{code}/spatial-indicators` | `gold.spatial_indicators` | Overview ambiental (geralmente vazio) |
| `GET /api/v1/geo/municipalities/{code}/centroid` e `/bbox` | Centróide / bbox | Não usados diretamente (já vêm na geometria) |
| `GET /api/v1/geo/regional-groups` | Grupos regionais | Não usado nesta fase |

**Atenção**: geometria, área e vizinhos são **contexto territorial, não
diagnóstico ambiental**. A área total de um município não diz nada sobre
quanto dela é vegetação, agricultura ou área urbana — e o serviço deixa
isso explícito nas limitações. O CSV mock `weather_inmet.csv` do Hub não
faz parte do catálogo nem da API e não é usado.

## Indicadores ambientais previstos, INDISPONÍVEIS no catálogo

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

## Regras ambientais (spec §12)

1. **Sem dados e metodologia compatíveis, nenhum diagnóstico ambiental
   conclusivo.** As seções retornam disponibilidade, indicadores ausentes e
   fontes necessárias. Nenhum índice de sustentabilidade é calculado sem os
   indicadores que o compõem.
2. **Área não é uso do solo.** A área territorial (geometria) nunca é usada
   como proxy de cobertura vegetal ou de uso do solo.
3. **Clima não é ambiente.** Mesmo quando o INMET for publicado, temperatura
   e chuva não cobrem vegetação, água ou saneamento.
4. **O overview é `partial`, não `available`.** Ele traz contexto territorial
   real (geometria, área, centróide, bbox, vizinhos, indicadores espaciais)
   e, ao mesmo tempo, a lista completa de indicadores ambientais ausentes.
   Se a geometria falhar (404 no Hub), o overview tolera a falha e responde
   com área `null` — nunca dá 502 por causa de contexto.
5. **Sustentabilidade turística** (Fase 3) continua indisponível e depende
   das mesmas fontes + Ribeira Sustain.

## Integração futura: Ribeira Sustain (contrato esperado)

Contrato esperado — **planejado, sem implementação até haver fonte**:

- **O que o Intelligence leria**: indicadores consolidados de
  sustentabilidade territorial por município (cobertura vegetal, uso do
  solo, áreas protegidas, água, saneamento, resíduos, clima), com fonte,
  metodologia, período de referência e data de atualização por indicador.
- **Direção única**: só leitura de resultados consolidados. O Sustain seria
  responsável pela coleta e pelos diagnósticos; o Intelligence, pela análise
  e comparação territorial.
- **Pré-requisitos**: indicadores publicados no catálogo do Hub (ou
  endpoint do Sustain) com metodologia versionada. Sem isso, a seção
  `/environmental/{ibge}/sustainability` continua `unavailable`.

## Endpoints (Fase 5)

| Endpoint | Comportamento hoje |
|---|---|
| `GET /api/v1/environmental/{ibge}/overview` | `partial`; área/centróide/bbox/vizinhos reais + 8 indicadores ausentes |
| `GET /api/v1/environmental/{ibge}/land-use` | `unavailable` (`vegetation_cover`, `land_use`) |
| `GET /api/v1/environmental/{ibge}/protected-areas` | `unavailable` (`protected_areas`) |
| `GET /api/v1/environmental/{ibge}/water` | `unavailable` (`water_resources`, `sanitation_coverage`) |
| `GET /api/v1/environmental/{ibge}/sustainability` | `unavailable` (depende do Ribeira Sustain) |

## O que desbloqueia a dimensão

1. Publicar o INMET no catálogo do Hub (clima — o conector já existe).
2. Integrar MapBiomas (vegetação/uso do solo), SNUC/ICMBio (áreas
   protegidas), ANA (água) e SNIS (saneamento/resíduos).
3. Ribeira Sustain, para sustentabilidade territorial consolidada.
