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


## EDGE-CAPABILITY-SERVICE-TESTS-01 — extensão PostgreSQL e atomicidade da revogação (2026-11-29)

- A suite dedicada anterior foi validada no SHA `e61e156054cdf75445999b6ce0bdd6a25ecd6cc8`: API CI `46307042820`, Quality Gates `46307042622`, Security Scans `46307042659` e Docker Compose Smoke `46307042681` — os quatro com conclusão SUCCESS e `head_sha` correspondente.
- Commit `558a38373ab5fb2fb39023be8618ea39986bed71`: criado `apps/api/scripts/postgres_edge_device_capability_smoke.py`. O ensaio usa duas sessões independentes e uma barreira concorrente para tentar conceder `ack.accepted` ao mesmo dispositivo; exige um único grant activo, um evento GRANTED e conflito 409 para o concorrente.
- Commit `a5aee8e94169815ceef54f4733e47ca6e5ce7022`: integrado o smoke no API CI.
- Commit `5ba732eebb76b6538df53dea1c376a2d88bd5c14`: acrescentado teste de rollback da revogação quando `commit()` falha.
- Commit `e5873195ec5c78986d2a981717d0980b22624a5e`: corrigido o estado histórico da secção 11 do contrato Edge ACK.
- **Validação CI concluída no SHA `b8a5f22681e45efba6149c009f9a11bfc1117bd8`:** API CI `46312298756`, Quality Gates `46312298798`, Security Scans `46312298688` e Docker Compose `46312298657` — os quatro com estado `completed`, conclusão `success` e `head_sha` correspondente.
- No API CI, o passo `Verify PostgreSQL concurrent Edge device capability grants`, a auditoria estrita de rotas e a suite API terminaram com SUCCESS. O Quality Gates confirmou os testes API/compilação e o build Web; Security Scans confirmou ZAP, Gitleaks e auditorias de dependências; Docker Compose confirmou a stack e os perfis de demonstração.
- Não foram executados testes localmente nesta sessão; a evidência apresentada é exclusivamente da CI.
- A fase global `EDGE-OPERATIONAL-RBAC-01` continua aberta. Provisionamento administrativo e semântica de dispositivos DISABLED/reactivados não foram alterados; a registry ACK permanece opt-in/desactivada por omissão.


## EDGE-CAPABILITY-SERVICE-TESTS-01 — validação final concluída (2026-11-29)

- SHA de código validado: `b8a5f22681e45efba6149c009f9a11bfc1117bd8`.
- API CI / PostgreSQL 16 — SUCCESS (Run `46312298756`).
- Smart Shelf quality gates — SUCCESS (Run `46312298798`).
- Smart Shelf security scans — SUCCESS (Run `46312298688`).
- Demo Docker Compose Smoke — SUCCESS (Run `46312298657`).
- Os quatro runs foram consultados individualmente e todos reportam `head_sha` igual ao SHA validado.
- O smoke concorrente confirmou uma única concessão activa `ack.accepted`, um evento de auditoria `GRANTED` e conflito 409 para a chamada concorrente. O passo do smoke terminou com SUCCESS.
- O teste de rollback da revogação foi incluído na suite API, que terminou com SUCCESS.
- O contrato, TODO e PROGRESS foram actualizados em commits documentais posteriores ao SHA testado; estes commits não alteraram código ou workflows. O SHA de código validado mantém-se `b8a5f22681e45efba6149c009f9a11bfc1117bd8`.
- `EDGE-OPERATIONAL-RBAC-01` continua aberta: a conclusão destes testes não fecha a auditoria integral dos call sites, a matriz HTTP RBAC/isolation, nem as decisões operacionais de provisionamento e reactivação de dispositivos.
