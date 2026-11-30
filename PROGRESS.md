## EDGE-OPERATIONAL-RBAC-03-B — deadlock de três vias reproduzido (2026-11-30)

- SHA de código validado: `4f68b716708e16a43f84e2d62c9f1ab8a8e27b04`.
- Smoke: `apps/api/scripts/postgres_task_creation_assignment_revocation_reconciliation_deadlock_smoke.py`; integrado no `api-ci.yml`, depois do smoke de concorrência das associações Edge.
- Fixture isolada: Store, SUPERVISOR, Zone, Shelf, Product, ShelfProduct (target 10/minimum 2), EdgeDevice, tarefa inicialmente PENDING, associação Edge criada antes das transições, tarefa concluída com actual_quantity=1, observação LOW_STOCK (quantidade 1/confiança 0.95), política WMS BACKROOM-CI (240 min) e snapshot WMS AVAILABLE com 10 unidades.
- Três pedidos HTTP reais foram executados em threads/clientes independentes e sessões PostgreSQL independentes: T1 criação aprovada de tarefa (Product → Store); T2 revogação de associação Edge (Store → Task); T3 reconciliação de inventário (Task → Product).
- O hook SQLAlchemy `after_cursor_execute` pausa cada pedido depois de o primeiro `SELECT ... FOR UPDATE` terminar. A posse dos locks Product, Store e Task foi confirmada separadamente com probes `FOR UPDATE NOWAIT`; não se inferiu posse apenas pela detecção de SQL.
- O smoke observou em PostgreSQL 16 o grafo completo: T1 PID `167` bloqueado por T2 PID `168`; T2 PID `168` bloqueado por T3 PID `169`; T3 PID `169` bloqueado por T1 PID `167`.
- PostgreSQL detectou o deadlock e abortou exactamente T3 com SQLSTATE `40P01`. T1 respondeu HTTP 201 e persistiu a tarefa aprovada (quantidade pedida 9) e os eventos CREATED/APPROVED. T2 respondeu HTTP 200 e persistiu `revoked_at` e o evento REVOKED. T3 não persistiu InventoryMovement nem evento INVENTORY_RECONCILED. As verificações de estado persistido passaram.
- Resultado literal do smoke: `PostgreSQL three-way deadlock smoke PASSED`; `victim=T3`; ciclo e efeitos atómicos confirmados.
- API CI / PostgreSQL 16 — SUCCESS (Run `46385870172`).
- Smart Shelf quality gates — SUCCESS (Run `46385870222`).
- Smart Shelf security scans — SUCCESS (Run `46385870079`).
- Demo Docker Compose smoke — SUCCESS (Run `46385870134`).
- Os quatro runs foram consultados individualmente; todos têm estado `completed`, conclusão `success` e `head_sha=4f68b716708e16a43f84e2d62c9f1ab8a8e27b04`.
- As iterações anteriores falharam primeiro por limite VARCHAR da observação, depois por actor de teste incompleto; ambas foram corrigidas antes do SHA validado. Não foram alterados ficheiros de produção.
- **Decisão:** deadlock de três vias confirmado. Não foi aplicada correcção local/isolada. A fase de auditoria da ordem global de locks permanece necessária antes de qualquer alteração de produção.

# PROGRESS — SMART SHELF AI

## EDGE-OPERATIONAL-RBAC-02 — deadlock PostgreSQL confirmado no cenário A (2026-11-30)

- SHA de código validado: `fb6c071defbc761b9b3391e8336b9bfceb5606ad`.
- Smoke criado: `apps/api/scripts/postgres_reconciliation_shelf_lock_interaction_smoke.py`; integrado no `api-ci.yml` após as migrações.
- O ensaio usa duas sessões independentes: uma executa o helper real `_lock_store_scoped_shelf()`; a outra chama o endpoint HTTP real `POST /api/v1/inventory/reconciliations`. Um hook SQLAlchemy limitado ao thread do smoke sincroniza a execução imediatamente antes do lock da Shelf pelo helper.
- A observação PostgreSQL confirmou que a API estava bloqueada pela transacção helper e que a API já detinha um lock incompatível sobre a Shelf. Ao libertar o helper para tentar bloquear a Shelf, PostgreSQL detectou o ciclo e abortou a transacção API com SQLSTATE `40P01`.
- Resultado exacto do smoke: `deadlock detected (40P01); victim=api; API wait_event=transactionid; API held Shelf lock before helper release=True`. O helper sobrevivente concluiu; a verificação posterior confirmou zero reconciliações e zero eventos parciais, e preservação da associação ShelfProduct e da hierarquia Shelf/Zone.
- API CI / PostgreSQL 16 — SUCCESS (Run `46334478332`); o passo específico do novo smoke terminou com SUCCESS.
- Suite API: **1837 passed, 1 skipped**.
- Smart Shelf quality gates — SUCCESS (Run `46334478307`).
- Smart Shelf security scans — SUCCESS (Run `46334478295`).
- Docker Compose smoke não foi executado neste incremento.
- Alterações limitadas ao novo smoke e à integração no workflow. Não foram alterados código de produção, helpers, triggers, handlers ou ordem de locks.
- O smoke limpa as fixtures quando a transacção API é abortada; se uma execução futura persistir reconciliação, preserva o respectivo registo e dependências porque o ledger de eventos é append-only (migration 0076).
- **Decisão:** deadlock confirmado; não aplicar correcção local/isolada. Próxima tarefa: mapear os caminhos de lock concorrentes e propor uma ordem global que mantenha a autorização pré-lock. Cenários B e C permanecem pendentes. `EDGE-OPERATIONAL-RBAC-01` continua aberta.


## EDGE-OPERATIONAL-RBAC-01 — cobertura HTTP/JWT da gestão workforce validada (2026-11-30)

- SHA inicial desta ronda: `ace59f8ed3301d7c4169b56acd73a573bf99ca8b`.
- SHA de código validado: `792b3b7396bac62fa421c55bf16b6dd3d342937a`.
- Ficheiro de testes: `apps/api/tests/test_auth_middleware_jwt.py`.
- Foram acrescentados dois testes HTTP com `TestClient`, Bearer JWT assinado e fixture com `APP_ENV=production`: `test_staff_workforce_http_endpoints_enforce_supervisor_store_scope_and_employee_denial` e `test_admin_can_manage_staff_workforce_across_stores_over_http`.
- Cobertura dos seis métodos: GET/POST de `/api/v1/staff/shifts`, `/api/v1/staff/skills` e `/api/v1/staff/availability`.
- SUPERVISOR cria e consulta registos na própria loja; pedidos de leitura/escrita noutra loja recebem 403. EMPLOYEE recebe 403 em leitura e escrita. ADMIN cria e consulta registos nas duas lojas.
- As contagens das três tabelas são comparadas antes/depois dos pedidos recusados, provando ausência de persistência lateral. O teste HTTP usa SQLite isolado; não é apresentado como smoke PostgreSQL.
- **Correção da contagem RBAC:** a auditoria estrita dinâmica executada pela API CI reportou **158 métodos**, não 159: 2 PUBLIC, 25 ADMIN_ONLY, 117 SUPERVISOR_OR_ADMIN e 14 EMPLOYEE_ALLOWLIST; zero UNCLASSIFIED e zero fallbacks legados. A contagem 159 da inspecção estática anterior sobrestimou o total em um método e não deve ser usada como inventário autoritativo.
- API CI / PostgreSQL 16 — SUCCESS (Run `46329421115`).
- Smart Shelf quality gates — SUCCESS (Run `46329421233`).
- Smart Shelf security scans — SUCCESS (Run `46329421150`).
- Demo Docker Compose smoke — SUCCESS (Run `46329421182`).
- Os quatro runs foram consultados individualmente e têm `head_sha=792b3b7396bac62fa421c55bf16b6dd3d342937a`. API CI e Quality Gates: **1837 passed, 1 skipped**; compilação Python, auditoria estrita, smokes PostgreSQL, build Web, scans e Docker Compose terminaram com SUCCESS.
- Não foram executados testes localmente nesta ronda; a evidência é exclusivamente da CI.
- A fase global permanece aberta: faltam a auditoria dos restantes call sites/famílias, a regeneração do inventário detalhado (actualmente histórico com 128 entradas) e as decisões já documentadas sobre provisionamento e dispositivos DISABLED/reactivados.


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
