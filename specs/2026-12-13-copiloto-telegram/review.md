# Review: Copiloto de Operações no Telegram + Operações em Lote

Data: 2026-12-13 | Veredito final: **APROVADO — CONVERGIDO** (ciclo 1 de correções sem task nova)

Revisor: subagente independente (adversarial), sem acesso a plan.md/tasks.md.
- Ciclo 0: diff `8b2ea14..ca39be5` (T-02..T-15) → APROVADO COM RESSALVAS com 8 achados (1 bloqueio, 1 major, 6 minors).
- Ciclo 1 (incremental): correções `bb3fc66`, `1ee4749`, `ae93541`, `1af98f0`, `95f9e3f` → os 5 achados corrigidos confirmados em código, suíte e repros adversariais independentes; sem regressões; sem task nova.

## Critérios de aceite (ciclo 0; todos os PARCIAIS resolvidos no ciclo 1)

| Critério (spec) | Status final | Evidência |
|---|---|---|
| Alerta crítico chega ao perfil da filial; outra filial não recebe | OK (pós T-R01) | `telegram.py:62-67` (gate por token); repro do revisor: 2 vínculos da filial notificados, filial alheia não; `test_telegram.py:356,370,405,433` |
| "estoque do MOT-0450?" responde dado real; `/estoque` sem LLM | OK | `app/mensageria/copiloto.py:189-248`; `tests/test_copiloto.py:1053,578` |
| `/reposicao` coerente; confirmar cria pedido `copiloto_telegram` + auditoria | OK (pós T-R02/T-R03c) | `reposicao.py:41-140`; `copiloto.py:371-494,405-407`; `test_copiloto.py:1456,1518,1543,1574,1661,1686` |
| Chat não vinculado não executa nada, com orientação + evento | OK | `copiloto.py:445-458` (e continua intacto após correções); `test_copiloto.py:521,542,597` |
| CSV 50 entradas c/ 3 inválidas grava 47 e reporta por linha/motivo | OK (pós T-R03a, linha física) | `lote.py:84-88,108-125,167-208`; `test_lote.py:79,124,228` |
| Pedidos em massa com origem "importacao" + auditoria com contadores | OK | `lote.py:396-412,469-480,625-634`; `test_lote.py:419` |
| Tela valida antes de gravar (inválido não grava nada) | OK | `lote.py:160-196,508-530`; `Importacoes.jsx:180-209`; `test_lote.py:45,224` |
| Permissões por perfil em chat e lote | OK (pós T-R02) | 403 em `test_lote.py:158,401`; usuário desativado recusado em `test_copiloto.py:597,1661` |
| Suíte cobre RF-02, RF-05..09, RF-11..13, RF-15 e passa; build+lint | OK | Ciclo 1: **160 passed**; build OK; lint 0 erros (19 warnings) |
| Sem infra nova | OK | Tasks asyncio in-process (`app/main.py:79-96`); única dependência nova `python-multipart` |

Constitution: nº 2 (autorização no backend) reforçada por T-R02; nº 3 (escrita via telas) OK no lote e reforçada por T-R03c; nº 4 (`estoques_filial`) OK em todos os caminhos novos; nº 5 (auditoria) presente, incl. migração; nº 6 (mascaramento) sem vazamento; nº 7 (degradar) OK — backoff, handler isolado com rollback (T-R03b), agendador que nunca levanta.

## Ciclo 0 — Achados e destino

| # | Severidade | Achado | Onde | Destino |
|---|---|---|---|---|
| 1 | bloqueio | Migração do chat legado desligava TODOS os alertas (`telegram_configurado()` exigia chat_id global) | `main.py:67`; `telegram.py:62-63`; `alertas.py:71,137`; `mensageria.py:56` | Corrigido em `bb3fc66` (T-R01) |
| 2 | major | Copiloto não verificava `Usuario.ativo` — desativado com vínculo operava o chat | `copiloto.py:138-143,374-378` | Corrigido em `1ee4749` (T-R02) |
| 3 | minor | RF-04: rascunho de pedido não notifica (só confirmação) | `pedidos.py:223`; `alertas.py:122-123` | Dívida documentada — decisão de escopo |
| 4 | minor | RF-07: "consulta na API" de sugestões não existe (só chat) | `copiloto.py:288` | Dívida documentada — decisão de escopo |
| 5 | minor | Número de linha do lote não batia com linha física | `lote.py:84 vs :121-125` | Corrigido em `ae93541` (T-R03a) |
| 6 | minor | Falha no meio do lote de updates invalidava a sessão | `polling.py:173-178` | Corrigido em `1af98f0` (T-R03b) |
| 7 | minor | Confirmação não validava `filial.ativa` | `copiloto.py:404` | Corrigido em `95f9e3f` (T-R03c) |
| 8 | minor | Idempotência do polling só em memória (reentrega no restart; sem duplicação por efeito colateral) | `polling.py:37-38,158-166` | Dívida documentada — design single-process |

Sem código morto relevante, sem TODO/FIXME no diff, sem segredo commitado (tokens de teste são dummies).

## Riscos assumidos (dívida documentada, não bloqueiam)

- Timezone do resumo em UTC ("08:00" default = 05:00 BRT) — ambiguidade de spec, documentada em `resumo.py:10-14`.
- Deploy single-process: dedup de update_id e cache de sugestões in-memory (Achado 8).
- Migração muta settings só em memória (`app/main.py:67`).
- `test_copiloto.py:1046` valida pipeline compartilhado inspecionando código-fonte (comportamento equivalente coberto por `:1053,1086`).
- Observações cosmeticas do ciclo 1 (sem ação exigida): status mostra chat global quando global e vínculo coexistem; fallback do chat global no endpoint de teste sem teste dedicado.

## Pendente para o usuário

1. Roteiro E2E manual com bot real (DoD): vínculo em Minha conta → movimentação cruza mínimo → alerta recebido → `/reposicao` → confirmar → resumo diário.
2. Decidir sobre dívida: Achados 3 (notificar rascunho?), 4 (endpoint HTTP de sugestões ou emendar spec?), 8 (persistir offset do polling?) e fuso horário do resumo.
