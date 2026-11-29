## EDGE-ACTION-AUTHORIZATION-01 — incremento 1 em implementação (2026-11-29)

- [x] Decisão funcional opção 3 e política deny-by-default formalizadas no contrato.
- [x] Modelo persistente de concessões/revogações e auditoria append-only preparado no código.
- [x] Classificação formal `REPLENISHMENT` das tarefas existentes através da migration.
- [x] Snapshot de IDs/versões das concessões na associação, sem aumento retroactivo de permissões.
- [x] Revalidação da concessão activa no ACK; revogação invalida imediatamente a autorização.
- [x] Migration PostgreSQL 16 executada com sucesso; smoke de ACK actualizado após detectar dependência de grants explícitos.
- [x] Smoke PostgreSQL de ACK e migrações: concluído; o smoke de ACK passou e o smoke de revisão revelou uma segunda fixture que ainda não concedia explicitamente `ack.completed`.
- [x] Actualizar fixtures de integração PostgreSQL de ACK e revisão para conceder capacidades explicitamente.
- [x] Corrigir fixtures de revisão humana e worker ACK para conceder `ack.completed` explicitamente.
- [x] Tornar a fixture de `test_observations.py` resiliente a alterações de `app.dependency_overrides` feitas por outros módulos.
- [ ] Executar novamente a suite API completa e os quatro workflows no mesmo SHA.
- [ ] Executar os quatro workflows de CI no mesmo SHA e actualizar PROGRESS com evidência.

Capacidades físicas continuam fora do âmbito e não são aceites nem concedidas. Esta fase não altera `COMPLETED → REVIEW_REQUIRED` nem activa `TASK_ACKNOWLEDGED` por omissão.

---

undefined