# PROGRESS — SMART SHELF AI

## EDGE-ACTION-AUTHORIZATION-01 — decisão funcional fechada; implementação por iniciar (2026-11-29)

- Branch de referência: `main`
- SHA de partida confirmado: `21d7f5a024325f86e872fa2a2c4a249e6a9d3623`
- Decisão: opção 3 — arquitectura híbrida; nesta fase os dispositivos apenas comunicam ACK técnicos `ACCEPTED`, `STARTED` e `COMPLETED`.
- Capacidades físicas futuras permanecem desactivadas e fora do âmbito.
- Política: capacidades de ACK concedidas pelo servidor ∩ política do tipo de tarefa ∩ `allowed_actions`; qualquer ausência/desconhecido/revogação implica DENY.
- `device_type` não concede permissões; `required_skill_code` não será reutilizado como `task_type`.
- Associações históricas sem snapshot de autorização válido permanecem deny-by-default.
- `COMPLETED` continua exclusivamente `REVIEW_REQUIRED`; nenhum ACK altera tarefa ou inventário.
- `TASK_ACKNOWLEDGED` mantém-se desactivado por omissão.
- Nesta actualização foi formalizada a decisão no contrato e no planeamento. Não foram alterados modelos, migrations, serviços ou testes; não foi executada CI.

## Estado actual — 2026-11-29

- Branch: `main`
- SHA de código validado: `b5f5ead573350d916d7c0b9fd7f2c1ff3dc21a7f`
- EDGE-OBSERVABILITY-VALIDATION-04 e PostgreSQL Edge worker fault injection: validados pelos quatro workflows no mesmo SHA.
- API CI: 1815 passed, 1 skipped; o log confirma explicitamente `PostgreSQL 16 Edge fault-injection smoke passed`.
- API CI run: `46222439383`; Quality Gates: `46222439356`; Security Scans: `46222439352`; Docker Compose: `46222439335` — todos SUCCESS.

## EDGE-OBSERVABILITY-VALIDATION-04 — VALIDADA

- Branch: `main`
- SHA validado: `b5f5ead573350d916d7c0b9fd7f2c1ff3dc21a7f`
- Testes de chegada tardia adicionados à suite existente `apps/api/tests/test_edge_observability_worker.py` para janelas 15m e diárias.
- Os testes confirmam actualização dos agregados após inserção tardia, ausência de duplicados e estabilidade dos checkpoints.
- `apps/api/scripts/postgres_edge_observability_smoke.py` passou em PostgreSQL 16 real, incluindo chegada tardia e replay concorrente, depois de validar rollback por interrupção de transacção, isolamento multi-loja, writer assíncrono e retenção.
- `.github/workflows/demo-compose-smoke.yml` verifica running/healthy, heartbeat, estabilidade do restart count, UID/GID 65532:65532, rootfs read-only, capabilities removidas, no-new-privileges e escrita apenas em `/tmp`.
- Não foram alteradas migrations, ACK, ledgers de negócio, endpoints públicos ou regras de segurança.

### Evidência no SHA validado

| Workflow | Run | Resultado |
|---|---:|---|
| API CI / PostgreSQL 16 | [46222439383](https://github.com/smpsandro1239/SMART-SHELF-AI-/actions/runs/46222439383) | **SUCCESS** |
| Quality Gates | [46222439356](https://github.com/smpsandro1239/SMART-SHELF-AI-/actions/runs/46222439356) | **SUCCESS** |
| Security Scans / OWASP ZAP | [46222439352](https://github.com/smpsandro1239/SMART-SHELF-AI-/actions/runs/46222439352) | **SUCCESS** |
| Docker Compose Smoke | [46222439335](https://github.com/smpsandro1239/SMART-SHELF-AI-/actions/runs/46222439335) | **SUCCESS** |

API CI: **1815 passed, 1 skipped**. O passo PostgreSQL 16 Edge observability smoke confirmou rollback, replay concorrente, janelas 15m/diárias, chegada tardia sem duplicação, persistência de eventos do supervisor e retenção sem alteração dos ledgers de negócio.

---

## EDGE-OBSERVABILITY-HISTORY-01 — schema validado e agregador em implementação

- HEAD da main confirmado no início desta fase: 9bac2589727c9fe75d8a077736f9d29e616e8cea.
- Política aprovada: 90 dias para agregados de 15 minutos, agregados diários e eventos operacionais do supervisor.
- Inbox, processing, ACK, revisões humanas, auditoria de dispositivos e telemetria actual permanecem fora desta política.
- Agregador independente do Edge Worker; agregação idempotente e tenant-scoped; sem endpoint público.
- Não se pretende guardar cada transição/tentativa individual nem inferir contadores de rejeições/duplicados sem fonte durável.
- Migration 0105 publicada no SHA 8966ffdf91bf6d81437cc504f337b15cfce4db13; API CI, Quality Gates, Security Scans e Docker Compose Smoke concluíram SUCCESS. Suite API: 1803 passed, 1 skipped.
- Incremento seguinte em preparação: agregador independente, UPSERT, checkpoints, retenção em lotes e serviço Docker. Persistência assíncrona de eventos do supervisor permanece pendente.
- Não declarar a fase concluída até CI e smoke PostgreSQL 16 aprovados.


## Estado histórico
- Branch: main
- SHA validado naquele marco: f9ff01b477575b8f1ebc8534a940ffac25d1f637
- Última actualização daquele marco: 2026-11-27

O estado actual está registado no início deste ficheiro.

## EDGE-INGEST-OBSERVABILITY-01
- A instrumentação da ingestão HTTP foi validada no SHA 5f4a9a2a944ca7b41ae1206653d3e77c4211b4c8: API CI 46030149210, Quality Gates 46030149206, Security Scans 46030149185 e Docker Compose Smoke 46030149183 — todos SUCCESS.
- Os contadores são process-local; não constituem retenção histórica.

## EDGE-HUMAN-ACK-REVIEW-01 — IMPLEMENTADO E VALIDADO
- Ledger edge_task_acknowledgement_reviews append-only, com FKs compostas para loja/tarefa/ACK, actor autenticado, decisão, motivo, referência de evidência, idempotency key e timestamp UTC.
- Serviço transaccional e endpoints POST/GET autenticados.
- ADMIN/SUPERVISOR activos; supervisor limitado à própria loja. Utilizadores EMPLOYEE e contas inactivas são recusados.
- Idempotência por store/ACK/actor; replay idêntico devolve o registo (HTTP 200), reutilização com conteúdo diferente gera conflito.
- Locks PostgreSQL da tarefa e ACK serializam pedidos concorrentes. Triggers PostgreSQL e SQLite impedem UPDATE/DELETE.
- O ledger é o próprio registo de auditoria atómico. A revisão não altera tarefa, ACK, snapshots, movimentos ou inventário.
- Testes de serviço, API e migration: 1802 passed, 1 skipped.
- Smoke PostgreSQL 16: dois POST concorrentes com a mesma chave aguardaram o lock da mesma tarefa; foi persistida uma única revisão, com respostas HTTP 201 e 200. Confirmada a ausência de mutação de tarefa, ACK e inventário.

## Validação final no SHA f9ff01b477575b8f1ebc8534a940ffac25d1f637

| Workflow | Run | Resultado |
|---|---:|---|
| API CI / PostgreSQL 16 | 46033847401 | **SUCCESS** |
| Quality Gates | 46033847516 | **SUCCESS** |
| Security Scans / OWASP ZAP | 46033847557 | **SUCCESS** |
| Docker Compose Smoke | 46033847475 | **SUCCESS** |

A API CI confirmou a migration 0104 em PostgreSQL 16, o smoke de concorrência/idempotência da revisão humana e a suite completa de testes.

## Próximas tarefas
- [ ] Avaliar agregação durável e retenção histórica das métricas operacionais Edge.
- [ ] Manter TASK_ACKNOWLEDGED desactivado por omissão e sem autorização de produção até existir aprovação operacional explícita.
- [ ] Definir eventual fluxo de reconciliação posterior, separado da revisão humana, sem efeitos automáticos de inventário.

## Limites de validação
- Não foram executados testes localmente nesta sessão; a validação foi efectuada pelos workflows GitHub Actions indicados.
- A revisão humana aprova ou rejeita a declaração do dispositivo; não comprova fisicamente a reposição.

## EDGE-OBSERVABILITY-HISTORY-01 — incremento 1

- Migration `0105_edge_observability_history` encadeada depois de 0104; cria agregados por loja/janela, checkpoints e eventos do supervisor com campos allowlisted.
- Modelos SQLAlchemy adicionados sem alterar inbox, processing, ACK, revisões humanas ou telemetria actual.
- Teste SQLite cobre unicidade, constraints de granularidade/métrica, FK de loja, allowlist de eventos e chave idempotente.
- Validação pendente: execução da suite e PostgreSQL 16 pela CI.
