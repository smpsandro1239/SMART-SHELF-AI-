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
