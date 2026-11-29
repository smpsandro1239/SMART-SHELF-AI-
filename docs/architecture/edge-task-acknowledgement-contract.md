# Contrato de acknowledgements de tarefas por dispositivos Edge

Estado: **implementação técnica validada pela CI; handler disponível apenas por opt-in explícito, não activo por omissão. Autorização operacional/produção não concedida.**
Data: 2026-11-26

## 1. Objectivo e fronteira

Definir como um dispositivo Edge pode comunicar que recebeu ou observou uma tarefa sem transformar uma mensagem técnica numa decisão humana nem alterar inventário.

O envelope `TASK_ACKNOWLEDGED` já aceita `task_id`, `task_version` e uma acção (`ACCEPTED`, `STARTED`, `COMPLETED`). A existência do evento no inbox prova apenas que o dispositivo autenticado enviou a mensagem. Não prova que um funcionário executou a tarefa, que a quantidade foi reposta ou que o inventário físico mudou.

## 2. Semântica obrigatória das acções

| Acção | Significado permitido | Efeito operacional |
|---|---|---|
| `ACCEPTED` | O dispositivo recebeu e aceitou tecnicamente a mensagem de tarefa | Registar acknowledgement imutável; não atribuir utilizador nem mudar o estado da tarefa |
| `STARTED` | O dispositivo declara que iniciou a actividade | Registar declaração do dispositivo; não substituir o início confirmado por utilizador |
| `COMPLETED` | O dispositivo declara que terminou a actividade | Registar declaração pendente de validação; não concluir a tarefa nem reconciliar inventário |

Nenhuma destas acções cria movimentos, reservas, snapshots, observações de stock ou confirmações WMS.

## 3. Identidade e autorização necessárias

Antes de processar um acknowledgement, o sistema tem de provar cumulativamente:

1. O dispositivo e a credencial continuam activos e autenticados.
2. A loja do dispositivo coincide com a loja da tarefa.
3. Existe uma associação explícita e vigente entre o dispositivo e a tarefa (ou uma atribuição de dispositivo equivalente, versionada e auditável).
4. A associação contém uma allowlist explícita de acções (`allowed_actions`), registada no evento CREATED imutável. A lista vazia é deny-by-default; não inferir permissões pelo tipo de dispositivo.
5. O dispositivo está autorizado para o tipo de tarefa e para a acção declarada.
6. `task_version` corresponde à versão operacional esperada; uma mensagem atrasada para uma versão anterior não pode alterar a versão actual.
7. O evento não foi já processado com conteúdo diferente.

A pertença à mesma loja, por si só, não autoriza qualquer dispositivo a aceitar ou concluir qualquer tarefa. Não inferir associação a partir de `shelf_id`, proximidade, tipo de dispositivo ou nome declarado no payload.

## 4. Persistência e idempotência

A implementação futura deve preservar o evento original no inbox e acrescentar um registo de acknowledgement append-only, com pelo menos:

- `store_id`, `task_id`, `task_version`, `device_id`;
- `inbox_id`, `event_id`, `sequence_number` e fingerprint;
- acção declarada;
- timestamp declarado pelo dispositivo e timestamp de recepção;
- resultado de validação e razão de rejeição, sem guardar segredos;
- identidade da associação dispositivo-tarefa que autorizou a mensagem.

A chave de deduplicação impede duas aplicações do mesmo evento. Na implementação actual, qualquer repetição do mesmo par dispositivo/event_id é rejeitada como DUPLICATE_ACK_EVENT; não é devolvido um resultado idempotente positivo. A reutilização do event ID com conteúdo diferente também é rejeitada. A persistência do acknowledgement e a transição do processamento para PROCESSED têm de ser atómicas.

## 5. Concorrência e fencing

O worker só pode confirmar processamento com o lease e fencing token actuais. A transacção de aplicação deve bloquear/revalidar a associação dispositivo-tarefa e a versão da tarefa antes de inserir o acknowledgement. Se a atribuição ou versão mudar durante a execução, o evento deve terminar como rejeitado/obsoleto, sem alterar a tarefa.

Não manter locks durante chamadas externas ou I/O. Não aceitar resultados de um worker cujo lease tenha expirado.

## 6. Revisão humana e inventário

- `ACCEPTED` e `STARTED` são telemetria operacional do dispositivo.
- `COMPLETED` cria apenas evidência pendente de revisão.
- A conclusão oficial continua a exigir o fluxo autenticado de confirmação humana existente.
- A quantidade efectivamente reposta é recolhida e validada separadamente.
- O movimento de inventário continua sujeito à reconciliação WMS, à localização autorizada, à frescura, às reservas e à auditoria existentes.
- Uma captura ou observação visual posterior pode apoiar a revisão, mas não confirma automaticamente a reposição.

## 7. Estados de processamento

O acknowledgement deve distinguir pelo menos:

- `ACCEPTED`: evento autorizado e registado;
- `STALE_TASK_VERSION`: versão da tarefa já não corresponde;
- `UNASSIGNED_DEVICE`: não existe associação vigente;
- `DEVICE_NOT_ALLOWED`: dispositivo sem permissão para a acção;
- `REVIEW_REQUIRED`: declaração COMPLETED registada, aguardando validação humana;
- `DUPLICATE`: replay exacto já registado.

Rejeições de autorização não devem revelar a existência de tarefas de outras lojas.

## 8. Critérios de aceitação

- Associação dispositivo-tarefa explícita, versionada, auditável e revogável.
- Testes de loja diferente, dispositivo não associado, associação expirada/revogada e task_version obsoleta.
- Testes de replay exacto e event ID reutilizado com payload diferente.
- Teste de concorrência PostgreSQL entre alteração da associação, mudança de versão e processamento do evento.
- Prova de que `COMPLETED` não altera estado da tarefa, stock, snapshots ou movimentos.
- Prova de atomicidade entre acknowledgement e estado de processamento.
- Testes de perda/expiração de lease e fencing.
- CI completa e documentação operacional antes de activar o handler.

## 9. Estado actual (2026-11-27)

A migration 0102, o serviço/API de associação dispositivo-tarefa, a migration 0103 e o serviço de acknowledgement estão implementados. A fronteira transaccional do worker executa o handler, insere o acknowledgement e muda o processamento da inbox para PROCESSED na mesma transacção SQLAlchemy, sob validação do owner, fencing token e lease.

O handler `apply_edge_task_acknowledgement` está disponível numa registry transaccional explícita, mas permanece desactivado por omissão. A associação dispositivo-tarefa contém uma allowlist imutável `allowed_actions` no evento CREATED; a lista vazia e associações históricas sem a chave são deny-by-default. O handler valida a acção contra essa allowlist e rejeita acções não concedidas com `DEVICE_ACTION_NOT_ALLOWED`.

A configuração fail-closed existe apenas no serviço Edge dedicado: `EDGE_TASK_ACKNOWLEDGEMENT_ENABLED=false` por omissão e, para opt-in, exige também `EDGE_TASK_ACKNOWLEDGEMENT_HANDLER_REGISTRY=builtin-v1`. A flag isolada nunca activa handlers; `run_worker` exige injecção explícita de um mapa transaccional não vazio. Configuração inválida deixa o supervisor em `FAILED`, sem restart loop. A API e o vision-worker não consomem esta configuração.

A observabilidade inclui contadores de polling no heartbeat, snapshots no estado do supervisor e logs correlacionados de outcomes (PROCESSED, RETRY, DEAD_LETTER, LEASE_LOST, ACK_CLAIMED, ACK_RECORDED, ACK_REJECTED), sem payload nem texto de excepção. Estes contadores são snapshots voláteis por processo, não um ledger histórico. O supervisor independente está validado com SIGKILL, heartbeat obsoleto, backoff, singleton lock, SIGTERM e healthcheck.

A CI integral passou no SHA `4ea755b6a110bb6766748cb970db0458583444b8`: API CI 46023483063, Quality Gates 46023483050, Security Scans 46023483060 e Docker Compose 46023483209. O smoke PostgreSQL 16 cobre rollback após insert, commit conjunto, replay, claim concorrente, fencing, triggers append-only, concorrência ACK/revogação e negação de acção fora da allowlist. Isto valida os cenários automatizados, não concede autorização operacional ou de produção.

`COMPLETED` continua a produzir apenas `REVIEW_REQUIRED`, sem alterar tarefa, versão, stock ou movimentos. Ainda falta o fluxo auditável de revisão humana (actor, decisão, motivo, timestamp e evidência) e a decisão sobre exportação/consumo das métricas. A implementação não declara integração com robôs homologada.

## 10. Descoberta de implementação no código actual (2026-11-26)

A inspecção do HEAD `6159c326909fa0d6d6fd830067d6e4e243391e87` confirmou:

- `ReplenishmentTask.assigned_user_id` identifica um utilizador/funcionário. Não representa uma associação a um dispositivo Edge.
- `ReplenishmentTaskEvent` é o ledger actual do ciclo de vida da tarefa; os tipos permitidos são CREATED, APPROVED, STATUS_CHANGED e INVENTORY_RECONCILED. Não deve ser reutilizado para registar silenciosamente eventos de dispositivo.
- `replenishment_assignment.py` calcula um plano equilibrado de atribuição de tarefas a funcionários; é um planeador determinístico, não um registo persistente de atribuições de dispositivos.
- `EdgeDevice`, credenciais, inbox e processamento persistente já existem nas migrations 0071–0073. Não criar um segundo registo de dispositivos nem duplicar a inbox.
- O modelo actual `ReplenishmentTask` não expõe um campo explícito `task_version`. `updated_at` não deve ser tratado como substituto sem definir e provar a semântica concorrente.

### Consequências para a implementação

A migration `0102_edge_task_assignments` já introduz a entidade persistente com `store_id`, `device_id`, `task_id`, `task_version`, validade (`valid_from`/`valid_until`), actor de criação/revogação e timestamps. As FKs compostas ligam dispositivo e tarefa à mesma loja. Um índice parcial permite apenas uma associação não revogada por par dispositivo/tarefa. A associação só pode ser fechada uma vez; os eventos CREATED/REVOKED são append-only e únicos por tipo.

A mesma migration introduz `ReplenishmentTask.task_version`. Triggers PostgreSQL e SQLite incrementam a revisão em cada UPDATE da tarefa; a escrita directa do contador é bloqueada. Assim, qualquer mutação concorrente da tarefa invalida a versão capturada pela associação. O acknowledgement é evidência append-only e não deve actualizar a tarefa; as transições humanas continuam a alterar a revisão e tornam acknowledgements antigos obsoletos.

A implementação do serviço/API ainda deve bloquear Store → Task → Device → Assignment por esta ordem, validar a loja e persistir associação + evento na mesma transacção. O handler de acknowledgement terá de integrar o registo append-only e a conclusão do processamento do inbox numa única transacção com fencing. O worker actual separa a chamada do handler da confirmação de processamento; essa fronteira transaccional tem de ser resolvida antes de activar o handler.

A unicidade e as regras de validade são garantidas no PostgreSQL, não apenas por validação Python. SQLite mantém cobertura unitária, mas não é prova de concorrência.

**Estado:** schema e modelos implementados no commit `6ae449d883c845072127f188861be44e57dd2193`. A migration completa passou no passo `alembic upgrade head` do API CI run `45876761643`; a suite concluiu com **1747 passed, 1 skipped**. Quality Gates `45876761651`, Security Scans `45876761497` e Docker Compose `45876761707` também passaram no mesmo SHA de código. Serviço/API, handler e smoke concorrente dedicado permanecem pendentes. O worker mantém comportamento fail-closed.


### 2026-11-27 — Validação defensiva adicional do Edge ACK

A validação de `action` rejeita agora explicitamente valores que não sejam texto, incluindo listas, objectos, booleanos e números. Foram acrescentados cinco casos parametrizados para garantir `INVALID_ACK_ACTION` sem persistência. A execução dos testes e os workflows CI continuam pendentes; não activar a registry por omissão. A revisão também confirmou que o smoke PostgreSQL existente ainda não cobre concorrência entre revogação e ACK nem isolamento adversarial cross-store — estas provas permanecem em falta.


## 2026-11-27 — Regressão CI do worker Edge ACK identificada e corrigida

- A API CI `45994745435` no commit `09fc570e7032aa66fa6f8c16f4a998f988509bed` executou PostgreSQL 16 e os smokes anteriores com sucesso, mas a suite terminou com `1 failed, 1764 passed, 1 skipped`. A falha foi `test_worker_routes_task_acknowledgement_through_fenced_transaction`: `occurred_at` foi lido da inbox SQLite sem `tzinfo`, levando o serviço a rejeitar um timestamp já normalizado na ingestão.
- Corrigido em `6c4379ecc85bbe4e43d276ac97af01cce5a81520`: o timestamp persistido da inbox é normalizado com `_database_utc`, tal como os timestamps persistidos da associação. O timestamp externo continua sujeito à validação estrita no ponto de ingestão.
- Acrescentados quatro cenários parametrizados de identidade cross-store em `test_edge_task_acknowledgement_service.py` (tarefa estrangeira, dispositivo estrangeiro, loja estrangeira com tarefa local e conjunto de identidades estrangeiras sem associação). Commit dos testes: `a840fac4b12d6f324c29c6a6b0b441a58aba85a5`.
- A API CI/Quality Gates/Security Scans/Docker Compose do commit `a840fac4b12d6f324c29c6a6b0b441a58aba85a5` foi observada em execução; a validação do commit corretivo `6c4379e` ainda tem de ser confirmada. Não declarar suite aprovada.
- A prova PostgreSQL de concorrência entre revogação e processamento ainda não foi acrescentada; manter este ponto explicitamente aberto. A registry permanece opt-in e `COMPLETED` continua apenas `REVIEW_REQUIRED`.


## 12. Revisão da fronteira operacional — 2026-11-27

A inspecção do worker confirma que `BUILTIN_TRANSACTIONAL_HANDLERS` só é usado quando um chamador fornece explicitamente `transactional_handlers`; `process_one_edge_event()` não selecciona essa registry por omissão. Não foi identificada uma configuração de deployment/feature flag dedicada ao evento. O handler valida a loja, o estado ACTIVE do dispositivo, a associação vigente e a versão da tarefa, mas ainda não existe uma matriz explícita de permissões/scopes por acção (`ACCEPTED`, `STARTED`, `COMPLETED`).

O worker já dispõe de lease, heartbeat, fencing, retry exponencial limitado e dead-letter. Os logs existentes registam sucesso/falha, mas não constituem métricas/alertas operacionais específicos do ACK. O ledger conserva evidência append-only e `COMPLETED` é `REVIEW_REQUIRED`; falta formalizar o fluxo de revisão humana com actor, decisão e motivo.

**Decisão:** manter o handler desactivado por omissão. Não concluir tarefa nem alterar inventário com eventos Edge. Não autorizar produção até os gaps operacionais serem fechados, ensaiados e aprovados explicitamente.


## 13. Configuração fail-closed e injecção explícita — validada 2026-11-27

O serviço `edge-event-worker` é agora iniciado sob o supervisor independente. A configuração dedicada existe apenas nesse serviço e é herdada pelo processo filho `app.edge_event_worker`:

- `EDGE_TASK_ACKNOWLEDGEMENT_ENABLED`: ausente/false por omissão; valores diferentes de true/false são rejeitados.
- `EDGE_TASK_ACKNOWLEDGEMENT_HANDLER_REGISTRY`: vazio por omissão; quando a flag é true tem de ser exactamente `builtin-v1`.
- Flag true sem selector explícito, selector desconhecido, ou selector presente com flag false causam erro de configuração.
- `run_worker` exige simultaneamente `enable_transactional_ack=True` e um mapa `transactional_handlers` não vazio. A flag isolada nunca injecta nem activa handlers.
- O ponto de arranque resolve o selector suportado e injecta explicitamente `BUILTIN_TRANSACTIONAL_HANDLERS` em `run_worker`, que o passa explicitamente a `process_one_edge_event`.
- A configuração não é consumida pela API nem pelo `vision-worker`.
- Se o filho sair com erro de configuração (exit code 2), o supervisor publica estado `FAILED`, mantém o heartbeat de diagnóstico e não entra num ciclo de restart. O healthcheck fica unhealthy até correcção e reinício operacional.

Compose define ambos os valores de forma segura: flag `false` e registry vazio. A CI testa o default, a flag isolada, selector inválido, injecção explícita, e erro de configuração sem restart loop.

**Estado operacional:** o handler continua desactivado por omissão. O facto de existir um mecanismo opt-in não constitui aprovação para o activar em produção. A activação exige aprovação operacional, revisão humana auditável e validação no ambiente-alvo.

## 14. Autorização por acção — implementação técnica (2026-11-27)

A criação de uma associação aceita `allowed_actions` com os valores `ACCEPTED`, `STARTED` e `COMPLETED`. O valor por omissão é uma lista vazia. A allowlist é gravada no evento CREATED append-only, na mesma transacção que cria a associação. O handler de ACK consulta esse evento sob lock e rejeita acções fora da lista com `DEVICE_ACTION_NOT_ALLOWED`. Associações históricas sem a chave `allowed_actions` são tratadas como lista vazia, portanto não recebem permissões retroactivas.

A API não deriva permissões do tipo de dispositivo. Uma alteração de permissões exige revogar a associação anterior e criar outra com a nova allowlist, preservando a auditoria. O handler continua opt-in e inactivo por omissão; a configuração exige flag e selector explícitos e esta alteração não constitui autorização de produção.


## 15. Revisão humana da declaração COMPLETED — implementação técnica (2026-11-27)

A migration 0104 introduz `edge_task_acknowledgement_reviews`, ledger separado e append-only. Cada linha liga `store_id`, `task_id` e `acknowledgement_id` através de FKs compostas, identifica o actor autenticado, decisão APPROVED/REJECTED, motivo, referência de evidência, chave de idempotência e timestamp UTC do servidor. Constraints garantem decisão válida e unicidade da chave por loja/ACK/actor; triggers PostgreSQL/SQLite bloqueiam UPDATE/DELETE.

Os endpoints POST/GET são classificados explicitamente como SUPERVISOR_OR_ADMIN. A API recarrega o utilizador activo; o serviço volta a validar actor/role, aplica tenant scope e só aceita `action=COMPLETED` com `result=REVIEW_REQUIRED`. A repetição com a mesma chave e conteúdo devolve a revisão existente; a mesma chave com dados diferentes é conflito. A tarefa é bloqueada antes do ACK para serializar pedidos concorrentes do mesmo trabalho.

O registo de revisão é o próprio evento de auditoria, persistido numa única transacção. Nenhuma decisão altera a declaração Edge, estado/versão da tarefa, stock, snapshots ou movimentos. `APPROVED` significa apenas que o supervisor aprovou a declaração, não que o sistema verificou fisicamente a reposição.

**Estado:** implementação publicada nos commits da fase de revisão; testes locais não executados. A CI PostgreSQL 16 e os quatro workflows ainda têm de ser confirmados. Foi acrescentado um smoke PostgreSQL que envia duas chamadas HTTP simultâneas com a mesma chave de idempotência, observa ambos os pedidos bloqueados na linha da tarefa através de `pg_stat_activity` e exige uma única revisão persistida. A execução CI deste smoke permanece pendente. `TASK_ACKNOWLEDGED` continua desactivado por omissão.


## 11. EDGE-ACTION-AUTHORIZATION-01 — decisão de âmbito e política (2026-11-29)

**Decisão aprovada: arquitectura híbrida, opção 3.** A implementação actual autoriza apenas a comunicação técnica dos estados `ACCEPTED`, `STARTED` e `COMPLETED`. Estes ACKs não são comandos físicos e não provam execução por um funcionário ou robô.

### Fronteira funcional

- `device_type` identifica a natureza física do dispositivo e nunca concede autorização.
- As capacidades de comunicação de ACK são concessões explícitas, geridas pelo servidor, auditáveis e versionadas.
- O tipo operacional das tarefas actuais é `REPLENISHMENT`; não reutilizar `required_skill_code`.
- `allowed_actions` permanece uma restrição adicional, explícita e imutável da associação.
- Capacidades físicas futuras (por exemplo, `physical.transport`, `physical.pick`, `physical.replenish`) ficam apenas como extensão arquitectural: não são concedidas, activadas, aceites em payloads nem usadas para autorizar ACK nesta fase.

### Regra de decisão

A autorização efectiva para um ACK é a intersecção entre:
1. capacidades de comunicação concedidas pelo servidor ao dispositivo;
2. acções permitidas pela política de servidor para o tipo de tarefa;
3. `allowed_actions` da associação dispositivo-tarefa.

A ausência, revogação, desconhecimento ou incompatibilidade de qualquer elemento resulta em DENY. O actor ADMIN/SUPERVISOR pode pedir uma associação e indicar uma allowlist mais restritiva, mas não pode conceder capacidades ao dispositivo nem alargar a política do servidor.

A concessão/revogação de capacidades deve ser serializada com a criação de associações e o processamento ACK. Cada associação deve preservar a versão da configuração de capacidades usada na sua criação. Alterações posteriores nunca aumentam permissões retroactivamente; revogações têm efeito imediato no ACK, mesmo que a associação permaneça activa. A implementação deve usar o lock order existente `Store → Task → Device → Assignment`, acrescentando os locks necessários sem criar ciclos.

### Efeitos proibidos

- `ACCEPTED` e `STARTED` apenas registam declarações técnicas.
- `COMPLETED` apenas cria `REVIEW_REQUIRED`.
- Nenhum ACK altera estado/versão da tarefa, quantidades, movimentos, snapshots ou inventário.
- A registry `TASK_ACKNOWLEDGED` mantém-se desactivada por omissão.
- Não activar capacidades físicas nem criar um fluxo de comandos físicos nesta fase.

### Implementação e compatibilidade

A migração deverá classificar explicitamente as tarefas existentes como `REPLENISHMENT`, sem inferir capacidades para dispositivos existentes. Dispositivos sem concessões explícitas ficam sem autorização para ACK. Associações históricas sem snapshot válido de política/capacidades permanecem deny-by-default; não efectuar backfill permissivo. O contrato de capabilities físicas futuras não implica criar agora uma matriz robô/tarefa.

**Estado (2026-11-29):** decisão funcional fechada e implementação persistente publicada. As migrations, o serviço de concessão/revogação, o snapshot de capacidades nas associações, a revalidação no ACK e a auditoria append-only estão implementados. A suite directa do serviço de capabilities passou na CI no SHA `e61e156054cdf75445999b6ce0bdd6a25ecd6cc8` (API CI `46307042820` e Quality Gates `46307042622`, ambos SUCCESS). Foi acrescentado posteriormente um smoke PostgreSQL 16 para concorrência de concessões e um teste de rollback da revogação; a validação destes dois incrementos permanece pendente da CI do novo SHA. Esta implementação não concede autorização operacional/produção: a registry ACK continua opt-in e desactivada por omissão.
