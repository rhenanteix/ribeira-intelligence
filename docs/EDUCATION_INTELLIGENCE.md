# Inteligência educacional — Ribeira Intelligence (Fase 5)

## Auditoria educacional (feita antes de codificar)

Fontes verificadas: `data-hub-ribeira/src/ribeira_data_hub/catalog/datasets.py`
(19 datasets), `src/ribeira_data_hub/connectors/domain/inep.py` e
`src/ribeira_data_hub/connectors/__init__.py` (lidos via API do GitHub em
2026-12-05).

**Resultado: ZERO indicadores educacionais no catálogo do Hub.** Os 19
datasets são demográficos, econômicos (PIB/VAB), Cadastur e geometrias.
Nenhum de matrículas, instituições, cursos, IDEB ou infraestrutura escolar.

### O conector INEP existe — mas não está publicado

O Hub tem um conector INEP completo no código (`inep_education`, registrado
em `connectors/__init__.py` e carregado pelo `main.py` do Hub):

| Item | Detalhe |
|---|---|
| Base | `https://dadosabertos.inep.gov.br/api/3/action` (CKAN, sem autenticação) |
| Datasets previstos | `school_census`, `enem_microdata`, `ideb`, `higher_education_census`, `basic_education_assessment`, `school_infrastructure`, `teacher_census` |
| `collect()` | Implementado (descobre recursos, baixa, parseia CSV/XLSX/ZIP, transforma e valida) |
| Tabela de destino | `domain.education_inep` (upsert por município + ano + indicador) |
| Licença | CC-BY 4.0 |

**Mas**: ele NÃO está no catálogo `DATASETS` e NENHUM endpoint da API do Hub
expõe observações educacionais. Ou seja, existe o caminho de ingestão, mas
não existe contrato consumível — o Intelligence não consegue ler um único
indicador educacional via API. Publicar os indicadores INEP no catálogo (e
nas rotas de indicadores/resumo) é o que desbloquearia a dimensão, não
escrever um conector novo.

### O CSV mock não é dado real

O Hub tem `data/mock/vale_do_ribeira/education_inep.csv`, mas, como os
demais mocks, ele NÃO faz parte do catálogo nem da API — é mock de
desenvolvimento do Hub e não é usado.

## Indicadores educacionais previstos, INDISPONÍVEIS no catálogo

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

## Regras de educação (spec §11)

1. **Sem indicador, sem valor.** Cada endpoint retorna disponibilidade,
   cobertura, indicadores ausentes e fontes necessárias — nunca valor
   inventado ou 0. O overview traz o único contexto real disponível
   (população estimada, IBGE) e deixa claro que ele não é dado educacional.
2. **Skills-gap exige os dois lados.** Lacuna de qualificação = oferta de
   formação comparada à demanda profissional, com período e metodologia
   compatíveis. Sem oferta (cursos) e sem demanda (emprego/CNAE, também
   indisponíveis), os dois lados são `null` com os motivos — o gap nunca é
   estimado a partir de um lado só.
3. **Oportunidades educacionais: lista vazia sem evidência.** Sem
   instituições, cursos ou prazos, nenhuma oportunidade é formulada — nem
   como hipótese sem base.
4. **Nenhum diagnóstico educacional conclusivo sem dados** — nem ranking de
   municípios por educação, nem comparação de IDEB, nem nada que pressuponha
   indicador inexistente.

## Integração futura: Rota Universitária (contrato esperado)

O projeto Rota Universitária é do próprio usuário
(`agente-busca-vestibular`: crawler de vestibulares, ENEM, SISU, ProUni,
FIES, editais e oportunidades educacionais do Vale do Ribeira). Contrato
esperado — **planejado, sem dados consumidos ainda**:

- **O que o Intelligence leria**: oportunidades educacionais por município
  (`municipality_code`), instituição (`institution`), tipo
  (`opportunity_type`: vestibular, ENEM, SISU, ProUni, FIES, edital),
  título, prazo (`deadline`), link e status.
- **Direção única**: só leitura. O Intelligence nunca escreveria na agenda
  do Rota Universitária nem alteraria prazos.
- **Pré-requisitos**: API/contrato explícito no projeto Rota Universitária
  e autorização do usuário. Sem isso, nenhum dado do
  `agente-busca-vestibular` é consumido.
- Quando integrada, a fonte alimentaria `/education/{ibge}/opportunities`
  (hoje lista vazia) e o diagnóstico de lacunas de qualificação.

## Endpoints (Fase 5)

| Endpoint | Comportamento hoje |
|---|---|
| `GET /api/v1/education/{ibge}/overview` | `unavailable`; população como contexto; cobertura 0; contrato Rota Universitária |
| `GET /api/v1/education/{ibge}/institutions` | `unavailable` (`institutions_count`, `courses_offered`) |
| `GET /api/v1/education/{ibge}/courses` | `unavailable` (`technical_courses`, `courses_offered`, `higher_education_enrollment`) |
| `GET /api/v1/education/{ibge}/opportunities` | Lista vazia + limitações |
| `GET /api/v1/education/{ibge}/skills-gap` | `unavailable`; oferta e demanda `null` com motivos |

## O que desbloqueia a dimensão

1. Publicar os indicadores INEP no catálogo do Hub (e nas rotas de
   indicadores/resumo) — o conector já existe.
2. Integrar a Rota Universitária (contrato acima) para oportunidades e prazos.
3. CAGED/RAIS (Fase 08 do Hub) para o lado da demanda do skills-gap.
