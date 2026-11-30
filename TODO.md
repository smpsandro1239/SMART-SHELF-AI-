## EDGE-OPERATIONAL-RBAC-03-B — validação do deadlock de três vias (2026-11-30)

- [x] Implementar `apps/api/scripts/postgres_task_creation_assignment_revocation_reconciliation_deadlock_smoke.py`, sem alterar código de produção.
- [x] Preparar uma tarefa COMPLETED com associação Edge activa, observação LOW_STOCK e snapshot WMS válido partilhado pelos percursos T1/T3.
- [x] Coordenar três pedidos HTTP reais em sessões PostgreSQL independentes; pausar após a aquisição efectiva do primeiro row lock.
- [x] Confirmar a posse inicial de Product, Store e Task através de probes independentes `FOR UPDATE NOWAIT`.
- [x] Integrar o smoke no `api-ci.yml`.
- [x] Reproduzir no PostgreSQL 16 o ciclo completo T1(Product→Store) → T2(Store→Task) → T3(Task→Product) → T1.
- [x] Confirmar SQLSTATE `40P01` e exactamente uma vítima.
- [x] Verificar atomicidade e auditoria persistida de T1 (criação/aprovação), T2 (revogação Edge) e T3 (movimento/reconciliação).
- [x] Executar API CI, Quality Gates, Security Scans e Demo Docker Compose Smoke no mesmo SHA.

**Evidência:** SHA `4f68b716708e16a43f84e2d62c9f1ab8a8e27b04`. API CI run `46385870172` — SUCCESS; Quality Gates `46385870222` — SUCCESS; Security Scans `46385870079` — SUCCESS; Demo Docker Compose Smoke `46385870134` — SUCCESS. Os quatro runs foram consultados individualmente e todos reportam `head_sha` igual ao SHA validado.

**Resultado PostgreSQL 16:** T1 PID `167` aguardou T2 PID `168`; T2 PID `168` aguardou T3 PID `169`; T3 PID `169` aguardou T1 PID `167`. O PostgreSQL abortou T3 com `40P01`. T1 sobreviveu e persistiu a nova tarefa e os eventos CREATED/APPROVED; T2 sobreviveu e persistiu a revogação e o evento REVOKED; T3 não deixou movimento nem evento INVENTORY_RECONCILED parcial. O smoke terminou com SUCCESS.

**Estado:** cenário de deadlock de três vias reproduzido e validado. Não foram alterados handlers, serviços, helpers, triggers ou ordem de locks em produção. A confirmação do deadlock não constitui uma correcção: a auditoria da ordem global de locks e a definição de um protocolo consistente continuam pendentes na fase EDGE-OPERATIONAL-RBAC-03.

---

## EDGE-OPERATIONAL-RBAC-02 — Cenário A: concorrência helper/reconciliação (2026-11-30)

- [x] Criar `apps/api/scripts/postgres_reconciliation_shelf_lock_interaction_smoke.py`, sem alterar código de produção.
- [x] Instrumentar apenas o smoke para pausar o helper entre o lock da Zone e o lock da Shelf; executar a rota HTTP real `POST /api/v1/inventory/reconciliations` numa segunda sessão PostgreSQL.
- [x] Observar PID, `pg_stat_activity`, `pg_blocking_pids()` e lock incompatível na Shelf com `FOR UPDATE NOWAIT`; aplicar `lock_timeout` e `statement_timeout`.
- [x] Integrar o smoke no API CI imediatamente após `alembic upgrade head`.
- [x] Validar no PostgreSQL 16 pela API CI: o smoke observou a API a manter o lock da Shelf enquanto aguardava pela transacção helper, e o helper a manter o lock da Zone enquanto aguardava pela Shelf. PostgreSQL detectou deadlock `40P01` e escolheu a transacção API como vítima.
- [x] Confirmar que o helper sobrevivente concluiu e que não ficou reconciliação/evento parcial; a hierarquia Shelf → Zone e a associação SKU permaneceram íntegras.
- [ ] Avaliar correcção da ordem de locks sem quebrar a autorização pré-lock; mapear os restantes caminhos e desenhar uma estratégia global antes de alterar produção.

**Evidência:** código validado no SHA `fb6c071defbc761b9b3391e8336b9bfceb5606ad`. API CI run `46334478332` — SUCCESS; Quality Gates `46334478307` — SUCCESS; Security Scans `46334478295` — SUCCESS. API CI: **1837 passed, 1 skipped**. O smoke reportou `deadlock detected (40P01); victim=api`. Docker Compose smoke não foi executado neste incremento, que ficou limitado ao script PostgreSQL e à configuração do API CI.

**Estado:** Cenário A confirmado como deadlock reproduzível no PostgreSQL 16. Nenhuma alteração foi feita nos helpers, triggers, handlers ou restantes mecanismos de produção. A auditoria `EDGE-OPERATIONAL-RBAC-01` permanece aberta; os cenários B e C continuam por testar.

---

## EDGE-ACTION-AUTHORIZATION-01 — validada ao nível da CI (2026-11-29)

- [x] Decisão funcional opção 3 e política deny-by-default formalizadas no contrato.
- [x] Modelo persistente de concessões/revogações e auditoria append-only preparado no código.
- [x] Classificação formal `REPLENISHMENT` das tarefas existentes através da migration.
- [x] Snapshot de IDs/versões das concessões na associação, sem aumento retroactivo de permissões.
- [x] Revalidação da concessão activa no ACK; revogação invalida imediatamente a autorização.
- [x] Migration PostgreSQL 16 executada com sucesso; smoke de ACK actualizado após detectar dependência de grants explícitos.
- [x] Smoke PostgreSQL de ACK e migrações concluído; as fixtures de integração, revisão humana, worker e observações foram corrigidas.
- [x] Executar novamente a suite API completa e os quatro workflows no mesmo SHA.
- [x] Actualizar PROGRESS.md com evidência dos quatro workflows.

**Evidência CI — SHA `22f287319d7508e8f86d55e2013ae1350a6fa841`:**

| Workflow | Run ID | Resultado |
|---|---:|---|
| API CI / PostgreSQL 16 | `46294005159` | SUCCESS |
| Smart Shelf quality gates | `46294005196` | SUCCESS |
| Smart Shelf security scans | `46294005141` | SUCCESS |
| Demo Docker Compose Smoke | `46294005163` | SUCCESS |

Os quatro runs foram confirmados como concluídos com `success` e com `head_sha` igual ao SHA indicado. Esta validação comprova os workflows de CI nesse commit; não equivale a certificação, teste de aceitação ou validação operacional numa loja física.

Capacidades físicas continuam fora do âmbito e não são aceites nem concedidas. Esta fase não altera `COMPLETED → REVIEW_REQUIRED` nem activa `TASK_ACKNOWLEDGED` por omissão.


## EDGE-OPERATIONAL-RBAC-01 — capabilities Edge (2026-11-29)

- [x] Suite directa de `edge_device_capability_service.py` criada e validada pela CI no SHA `e61e156054cdf75445999b6ce0bdd6a25ecd6cc8`.
- [x] Smoke PostgreSQL 16 de concorrência de concessões criado em `apps/api/scripts/postgres_edge_device_capability_smoke.py`.
- [x] Smoke de concorrência integrado no workflow `api-ci.yml`.
- [x] Teste de rollback da revogação perante falha de commit acrescentado à suite directa.
- [x] Secção 11 do contrato Edge ACK corrigida para reflectir a implementação existente e distinguir validação anterior de validação pendente.
- [x] Validar o smoke PostgreSQL, o teste de rollback, a suite API e os quatro workflows no mesmo SHA `b8a5f22681e45efba6149c009f9a11bfc1117bd8`.
- [x] Acrescentar cobertura HTTP/JWT aos seis endpoints de workforce (shifts, skills e availability): SUPERVISOR na própria loja, bloqueio cross-store, EMPLOYEE bloqueado, ADMIN em ambas as lojas e ausência de persistência em pedidos recusados. Validado pela CI no SHA `792b3b7396bac62fa421c55bf16b6dd3d342937a`.
- [ ] Prosseguir a auditoria dos call sites/entrypoints e das restantes famílias de endpoints para fechar a matriz HTTP RBAC e o isolamento multi-store.
- [ ] Regenerar `docs/security/http-route-inventory.md`: o quadro actual é histórico (128 combinações); a auditoria estrita dinâmica no SHA `792b3b7396bac62fa421c55bf16b6dd3d342937a` reportou 158 métodos, zero `UNCLASSIFIED` e zero fallbacks legados.
- [ ] Definir percurso administrativo controlado de provisionamento e semântica de desactivação/reactivação de dispositivos, sem introduzir endpoint público por defeito.

**Estado:** `EDGE-CAPABILITY-SERVICE-TESTS-01` está concluída e validada no SHA `b8a5f22681e45efba6149c009f9a11bfc1117bd8`. A cobertura HTTP/JWT da gestão workforce também está concluída e validada no SHA `792b3b7396bac62fa421c55bf16b6dd3d342937a`. `EDGE-OPERATIONAL-RBAC-01` permanece aberta para a auditoria das restantes famílias/call sites, regeneração do inventário detalhado e decisões de provisionamento/desactivação/reactivação. A registry ACK permanece opt-in/desactivada por omissão.


**Evidência CI — SHA `b8a5f22681e45efba6149c009f9a11bfc1117bd8`:**

| Workflow | Run ID | Resultado |
|---|---:|---|
| API CI / PostgreSQL 16 | `46312298756` | SUCCESS |
| Smart Shelf quality gates | `46312298798` | SUCCESS |
| Smart Shelf security scans | `46312298688` | SUCCESS |
| Demo Docker Compose Smoke | `46312298657` | SUCCESS |

Os quatro runs foram consultados individualmente e têm `head_sha` igual ao SHA acima. No API CI, o passo **Verify PostgreSQL concurrent Edge device capability grants**, a auditoria estrita de rotas e a suite API terminaram com SUCCESS.
