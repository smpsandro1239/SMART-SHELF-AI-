# PROGRESS — SMART SHELF AI

## EDGE-ACTION-AUTHORIZATION-01 — validação CI concluída (2026-11-29)

- Branch avaliada: `main`.
- SHA de código validado: `22f287319d7508e8f86d55e2013ae1350a6fa841`.
- API CI / PostgreSQL 16 — SUCCESS (Run `46294005159`).
- Smart Shelf quality gates — SUCCESS (Run `46294005196`).
- Smart Shelf security scans — SUCCESS (Run `46294005141`).
- Demo Docker Compose Smoke — SUCCESS (Run `46294005163`).
- Os quatro runs foram consultados individualmente: estado `completed`, conclusão `success` e `head_sha` correspondente ao SHA acima.
- A validação confirma os controlos executados pela CI nesse commit. Não representa certificação nem validação operacional numa loja física.
- Salvaguardas mantidas: capacidades físicas fora do âmbito; `COMPLETED` continua a produzir apenas `REVIEW_REQUIRED`; `TASK_ACKNOWLEDGED` permanece opt-in/desactivado por omissão.

## EDGE-ACTION-AUTHORIZATION-01 — correcção das fixtures (registo histórico)

- HEAD anterior avaliado: `98f98e0803c18430dc66250d3c826ee0095790a4`.
- API CI e Quality Gates falharam por fixtures de review/worker sem `ack.completed`, e por perda do override de base de dados usado em `test_observations.py`.
- Commit `728cafa6ac00219cea3188db007c988979dd3186`: concessão explícita adicionada às três fixtures ACK/review.
- A fixture de observações passou a reaplicar o override correcto antes de cada teste, restaurando o override anterior no teardown.
- As pendências desse registo histórico foram resolvidas e a validação posterior está documentada na secção actual acima.

## EDGE-ACTION-AUTHORIZATION-01 — estado de validação inicial (registo histórico)

- HEAD avaliado: `98f98e0803c18430dc66250d3c826ee0095790a4`.
- Security Scans: SUCCESS.
- Docker Compose smoke: SUCCESS.
- API CI: FAILURE — 1805 passed, 1 skipped, 8 failed, 6 errors.
- Quality Gates: FAILURE — job API tests; Web TypeScript/production build SUCCESS.
- Falhas identificadas: fixtures de review/worker sem concessão explícita de `ack.completed`; falhas adicionais em `test_observations.py` que requeriam diagnóstico independente.
- Este resultado é histórico e foi ultrapassado pela validação posterior no SHA registado no topo.

## EDGE-ACTION-AUTHORIZATION-01 — incremento 1 implementado (registo histórico)

- Branch: `main`
- SHA de implementação inicial: `d17b704e07146e581f488aae9c9351d3a3dedfa6`
- Migration `0106_edge_action_authorization`: classificação de tarefas existentes como `REPLENISHMENT`; concessões e eventos auditáveis de capacidades ACK; triggers de imutabilidade/revogação.
- Serviço server-side de concessão/revogação: actor ADMIN/SUPERVISOR, escopo de loja, dispositivo activo, chaves ACK allowlisted e versionamento por dispositivo.
- Associações: snapshot dos IDs e versões de grants autorizados; pedidos acima das capacidades concedidas são recusados.
- ACK: revalida o mesmo grant activo do snapshot, tipo `REPLENISHMENT`, loja, validade, task_version e allowlist; grant revogado ou reemitido não reautoriza associação antiga.
- Capacidades físicas não são aceites nem concedidas. `COMPLETED` permanece `REVIEW_REQUIRED`; registry ACK continua opt-in.
- PostgreSQL migration smoke: SUCCESS. O smoke de ACK foi actualizado para conceder explicitamente as capacidades necessárias.
- A validação completa foi concluída posteriormente, conforme evidência CI no topo.

## Validação histórica anterior

- SHA de código validado: `b5f5ead573350d916d7c0b9fd7f2c1ff3dc21a7f`
- API CI: 1815 passed, 1 skipped.
- Runs históricos: API CI `46222439383`; Quality Gates `46222439356`; Security Scans `46222439352`; Docker Compose `46222439335` — SUCCESS nesse SHA, não nesta implementação.
