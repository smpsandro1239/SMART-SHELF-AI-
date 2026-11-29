# PROGRESS — SMART SHELF AI

## EDGE-ACTION-AUTHORIZATION-01 — correcção das fixtures (2026-11-29)

- HEAD anterior avaliado: `98f98e0803c18430dc66250d3c826ee0095790a4`.
- API CI e Quality Gates falharam por fixtures de review/worker sem `ack.completed`, e por perda do override de base de dados usado em `test_observations.py`.
- Commit `728cafa6ac00219cea3188db007c988979dd3186`: concessão explícita adicionada às três fixtures ACK/review; workflows desse SHA ainda em execução no momento desta actualização.
- A fixture de observações passa agora a reaplicar o override correcto antes de cada teste, restaurando o override anterior no teardown.
- Nova execução necessária; ainda não declarar validação.

## EDGE-ACTION-AUTHORIZATION-01 — estado de validação (2026-11-29)

- HEAD avaliado: `98f98e0803c18430dc66250d3c826ee0095790a4`.
- Security Scans: SUCCESS.
- Docker Compose smoke: SUCCESS.
- API CI: FAILURE — 1805 passed, 1 skipped, 8 failed, 6 errors.
- Quality Gates: FAILURE — job API tests; Web TypeScript/production build SUCCESS.
- Falhas identificadas: fixtures de review/worker sem concessão explícita de `ack.completed`; falhas adicionais em `test_observations.py` que requerem diagnóstico independente.
- A fase permanece NÃO VALIDADA; não alterar políticas de autorização para contornar os testes.

## EDGE-ACTION-AUTHORIZATION-01 — incremento 1 implementado; validação em curso (2026-11-29)

- Branch: `main`
- SHA de implementação: `d17b704e07146e581f488aae9c9351d3a3dedfa6`
- Migration `0106_edge_action_authorization`: classificação de tarefas existentes como `REPLENISHMENT`; concessões e eventos auditáveis de capacidades ACK; triggers de imutabilidade/revogação.
- Serviço server-side de concessão/revogação: actor ADMIN/SUPERVISOR, escopo de loja, dispositivo activo, chaves ACK allowlisted e versionamento por dispositivo.
- Associações: snapshot dos IDs e versões de grants autorizados; pedidos acima das capacidades concedidas são recusados.
- ACK: revalida o mesmo grant activo do snapshot, tipo `REPLENISHMENT`, loja, validade, task_version e allowlist; grant revogado ou reemitido não reautoriza associação antiga.
- Capacidades físicas não são aceites nem concedidas. `COMPLETED` permanece `REVIEW_REQUIRED`; registry ACK continua opt-in.
- PostgreSQL migration smoke: SUCCESS. O smoke PostgreSQL de ACK revelou que o cenário de integração ainda criava associações sem concessões explícitas; script actualizado para conceder apenas `ack.accepted`/`ack.completed` de forma explícita antes da associação.
- Testes completos e restantes workflows ainda pendentes; não declarar fase validada.

## Validação histórica anterior

- SHA de código validado: `b5f5ead573350d916d7c0b9fd7f2c1ff3dc21a7f`
- API CI: 1815 passed, 1 skipped.
- Runs históricos: API CI `46222439383`; Quality Gates `46222439356`; Security Scans `46222439352`; Docker Compose `46222439335` — SUCCESS nesse SHA, não nesta implementação.

