# Segurança — Ribeira Intelligence (Fase 8)

## Modelo de autenticação: chaves de API por escopo

O Intelligence não tem usuários nem login — a autenticação é por chave de API
no header `X-API-Key`, com três chaves configuráveis por ambiente:

| Chave (variável) | Escopo | Pode |
|---|---|---|
| `API_KEY` (legada) | `legacy` — acesso total | ler e escrever (compatível com as Fases 1–7) |
| `API_WRITE_KEY` | `write` | só escrever: generate/refresh/calculate |
| `API_READ_KEY` | `read` | só ler (opt-in, ver abaixo) |

Regras:

- **Sem nenhuma chave configurada, o modo é aberto** (desenvolvimento local).
  Em produção, configure ao menos `API_WRITE_KEY` (ou `API_KEY`). Sem chave
  de escrita, qualquer um pode disparar generates — que são custosos (chamadas
  ao Hub) e escrevem no banco.
- **Escrita** (`POST .../generate`, `POST /system/refresh-availability`,
  `POST /scores/calculate`): exige `API_KEY` ou `API_WRITE_KEY`. Chave de
  leitura recebe 401. Comparação em tempo constante (`hmac.compare_digest`).
- **Leitura**: pública por padrão — os dados são territoriais agregados e não
  contêm dado pessoal. Se `API_READ_KEY` estiver configurada, as leituras
  passam a exigir chave (`require_read_key`, escopos read/write/legacy).
  A decisão de manter as leituras públicas por padrão está registrada aqui
  de propósito: fechar a leitura por padrão quebraria o consumo pelo
  frontend da Ribeira Connect sem aviso.
- **Relatórios**: um relatório gerado contém só dados agregados (nunca
  microdados nem dado pessoal), então a leitura de `GET /reports/{id}` é
  pública por padrão, como as demais leituras. Não há "dono" de relatório —
  o `report_id` (UUID) é o identificador. Se a implantação exigir, configure
  `API_READ_KEY` para fechar todas as leituras.

## Autorização por perfil

Não há perfis de usuário neste backend (não há identidade de usuário). Os
"perfis" são os escopos de chave acima: leitura vs escrita. A integração com
o mecanismo de identidade da Ribeira Connect (quando existir) deve acontecer
na camada do frontend/plataforma, não aqui — o Intelligence valida só a chave
de serviço. Documentado como decisão, não como lacuna esquecida.

## Validação de entradas (revisão da Fase 8)

- Código IBGE: 7 dígitos numéricos em todos os endpoints (`validate_ibge_code`).
- Listas em corpos de requisição: máx. 50 itens (`BenchmarkRequest`,
  `GenerateRequest`, `ReportGenerateRequest` — validação Pydantic, 422).
- `GET /benchmark/rankings`: máx. 50 municípios (422 acima disso).
- Status de ciclo de vida (`GET /insights`, `/opportunities`): só
  `active | superseded | expired` — valor inválido dá 422 em vez de lista
  vazia silenciosa.
- `limit` de histórico: 1–1000 (já existia).
- Template de relatório desconhecido: 422 `unknown_report_template`.
- Erros de validação seguem o envelope único `{"error": {"code", "message"}}`
  e nunca vazam detalhe interno.

## Segredos: o que nunca vai para log

- `API_KEY`, `API_READ_KEY`, `API_WRITE_KEY` e `DATA_HUB_API_KEY` **nunca**
  são registradas em log. O `JsonFormatter` (`core/logging.py`) substitui
  valores de `api_key`, `token`, `password`, `secret` e `Authorization:
  Bearer ...` por `[REDACTED]` — em mensagens e em campos extras.
- O cliente do Data Hub envia a chave do Hub como `Authorization: Bearer`
  e não a registra (testado: `tests/unit/test_security.py`).
- Regra para quem for mexer no código: **nunca** passe segredo em
  `logger.info(..., extra={...})` nem em `f-string` de mensagem de log.

## Log de auditoria

Toda operação de escrita (`POST .../generate`, `/refresh-availability`,
`/calculate`) gera um evento no logger `ribeira_intelligence.audit` com:
`audit_action` (método + caminho), `actor_scope` (open/read/write/legacy),
`request_id`, `status_code`. O **valor** da chave nunca é registrado.
Os eventos vão para o mesmo log JSON estruturado; em produção, direcione-os
para o agregador de logs e alerte em 401 repetidos no mesmo IP.

## Rate limit

300 requisições/minuto por IP por padrão (`RATE_LIMIT_PER_MINUTE`; 0 desativa).
`/health`, `/ready`, `/docs`, `/openapi.json`, `/redoc` e `/metrics` são
isentos. A resposta de limite é 429 com envelope de erro. O limitador é em
memória por processo — com mais de uma réplica, cada uma tem seu próprio
contador (documentado como limitação; Redis centralizaria, sem mudar a
interface — ver `core/security.py:RateLimiter`).

## /metrics sem autenticação — decisão

`GET /metrics` não exige chave (métricas operacionais, sem dado de negócio
nem segredo). Em produção, **restrinja o acesso na rede**: exponha só para o
Prometheus (regra de firewall/reverse proxy), nunca para a internet aberta.

## LGPD e retenção

- O Intelligence **não trata dado pessoal**: só indicadores territoriais
  agregados (população, PIB, prestadores Cadastur) e metadados de análises.
  Não há cadastro de usuário, CPF, e-mail, telefone ou localização de pessoa.
- Minimização: as tabelas próprias guardam só análises processadas
  (resultados, metodologia, cobertura) e runs de processamento.
- Retenção: insights/oportunidades têm TTL informativo de 90 dias
  (status `expired` após o prazo; ver `docs/INSIGHTS_METHODOLOGY.md`).
  Forecasts e reports são histórico rastreável e não são apagados
  automaticamente — a limpeza é operacional (ver `docs/OPERATIONS.md`).
- Logs: estruturados em JSON, sem dado pessoal e sem segredo (acima).

## Rotação de chaves

1. Gere a nova chave (segredo forte, aleatório, sem relação com a antiga).
2. Configure a nova chave no ambiente (secret do deploy — nunca no repo).
3. Confirme que os generates respondem com a nova chave.
4. Revogue a antiga removendo-a do ambiente e reiniciando a API.
5. Não há rotação automática nem lista de revogação — a chave é validada
   contra o ambiente em cada requisição, então remover do ambiente revoga
   imediatamente (após reinício do processo).

## Checklist de segurança antes de expor a API

- [ ] `API_WRITE_KEY` (ou `API_KEY`) definida, forte e fora do repo.
- [ ] `DATA_HUB_API_KEY` definida como secret, se o Hub exigir.
- [ ] `APP_ENV=production`, `LOG_LEVEL=INFO`.
- [ ] `/metrics` restrito na rede (só Prometheus).
- [ ] TLS no reverse proxy (a API em si não termina TLS).
- [ ] Logs de auditoria sendo coletados (alerta em 401 repetidos).
