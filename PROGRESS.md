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

## Estado de validação anterior

- SHA de código validado: `b5f5ead573350d916d7c0b9fd7f2c1ff3dc21a7f`
- API CI: 1815 passed, 1 skipped.
- API CI run: `46222439383`; Quality Gates: `46222439356`; Security Scans: `46222439352`; Docker Compose: `46222439335` — todos SUCCESS nesse SHA.
- Estes resultados não representam validação dos commits documentais nem da fase EDGE-ACTION-AUTHORIZATION-01.

