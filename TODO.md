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
