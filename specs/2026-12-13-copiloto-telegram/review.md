# Review: Copiloto de Operações no Telegram + Operações em Lote

Data: 2026-12-13 | Veredito: APROVADO COM RESSALVAS (gera correções — sem convergência ainda)

Revisor: subagente independente (adversarial), sem acesso a plan.md/tasks.md.
Escopo: diff `8b2ea14..ca39be5` (T-02..T-15). Commit `9796d5a` (WIP anterior) fora do escopo.
Evidências reproduzidas pelo revisor, incluindo 2 repros adversariais (achados #1 e #2).

## Critérios de aceite

| Critério (spec) | Status | Evidência (arquivo:linha ou comando) |
|---|---|---|
| Alerta crítico chega ao perfil da filial; outra filial não recebe | PARCIAL | OK: `app/mensageria/alertas.py:66-69` + `tests/test_telegram.py:157`. PARCIAL: gate `alertas.py:71` depende de `telegram_configurado()` (`app/mensageria/telegram.py:62-63`), que a migração do chat legado desliga (Achado 1) |
| "estoque do MOT-0450?" responde dado real; `/estoque` sem LLM | OK | `app/mensageria/copiloto.py:189-248`; `tests/test_copiloto.py:1053,578` |
| `/reposicao` coerente; confirmar cria pedido `copiloto_telegram` + auditoria | PARCIAL | OK: `app/mensageria/reposicao.py:41-140`, `copiloto.py:371-494`, `tests/test_copiloto.py:1456,1518,1543,1574`. PARCIAL: RF-07 pede "consulta na API" — não existe endpoint HTTP de sugestões (Achado 4) |
| Chat não vinculado não executa nada, com orientação + evento | OK | `app/mensageria/copiloto.py:445-458`; `tests/test_copiloto.py:521,542` |
| CSV 50 entradas c/ 3 inválidas grava 47 e reporta por linha/motivo | OK | `app/routers/lote.py:108-125,167-208`; `tests/test_lote.py:79,124` |
| Pedidos em massa com origem "importacao" + auditoria com contadores | OK | `app/routers/lote.py:396-412,469-480,625-634`; `tests/test_lote.py:419` |
| Tela valida antes de gravar (inválido não grava nada) | OK | `app/routers/lote.py:160-196,508-530`; `web/src/views/Importacoes.jsx:180-209`; `tests/test_lote.py:45,224` |
| Permissões por perfil em chat e lote | PARCIAL | OK: 403 em `tests/test_lote.py:158,401`; vendedor recusado em `tests/test_copiloto.py:1574`. PARCIAL: usuário desativado com vínculo ativo opera o chat (Achado 2) |
| Suíte cobre RF-02, RF-05..09, RF-11..13, RF-15 e passa; build+lint | OK | 151 passed; `npm run build` OK; lint 0 erros (19 warnings) |
| Sem infra nova | OK | Tasks asyncio in-process (`app/main.py:79-96`); única dependência nova `python-multipart` |

Constitution: nº 3 (escrita via telas) OK no lote (`lote.py:167-183` vs `produtos.py:169-186`); nº 4 (`estoques_filial`) OK em todos os caminhos novos; nº 5 (auditoria) presente, incl. migração (`app/main.py:69-75`); nº 6 (mascaramento) sem vazamento encontrado; nº 7 (degradar) OK — backoff (`polling.py:207-220`), handler isolado (`polling.py:175-178`), agendador que nunca levanta (`resumo.py:322-334`).

## Achados

| # | Severidade | Achado | Onde | Sugestão |
|---|---|---|---|---|
| 1 | **bloqueio** | Migração do chat legado desliga TODOS os alertas: `_migrar_chat_legado` limpa `cfg.telegram_chat_id`, mas `telegram_configurado()` exige esse campo → alertas retornam False, tela mostra "Desconectado" e `/mensageria/telegram/teste` recusa. Reproduzido: token válido + vínculo ativo + estoque cruzando mínimo → `ok=False, envios=[]`. Viola RF-01 ("migrada sem alertas perdidos") | `app/main.py:67`; `app/mensageria/telegram.py:62-63`; `app/mensageria/alertas.py:71,137`; `app/routers/mensageria.py:56` | `telegram_configurado()` exigir só o token, ou gate de alertas por "existe vínculo ativo"; ajustar `mensageria.py:56` e status da tela |
| 2 | **major** | Copiloto não verifica `Usuario.ativo`: usuário desativado com vínculo ativo consulta `/estoque` e cria pedidos pelo chat. Reproduzido: `admin.ativo=False` → chat respondeu. Contraria autorização no backend (constitution nº 2) | `app/mensageria/copiloto.py:138-143,374-378` | Join `Usuario` em `_vinculo_ativo` filtrando `Usuario.ativo.is_(True)` (padrão de `telegram.py:98-107`); cobrir com teste |
| 3 | minor | RF-04 prevê alerta de novo pedido; `talvez_alertar_pedido` só dispara na confirmação, rascunho não notifica | `app/routers/pedidos.py:223`; `app/mensageria/alertas.py:122-123` | Chamar também em `criar_rascunho` ou registrar decisão de escopo na spec |
| 4 | minor | RF-07 promete "consulta na API" das sugestões; não existe endpoint HTTP (só o chat) | `app/mensageria/copiloto.py:288` (única chamada) | Criar `GET /reposicao` (admin/estoquista) ou emendar a spec para restringir ao chat |
| 5 | minor | Números de linha do relatório do lote calculados após remover cabeçalho — não batem com as linhas físicas do arquivo | `app/routers/lote.py:84` vs `:121-125` | Preservar índice físico ao descartar cabeçalho |
| 6 | minor | `processar_updates` usa uma sessão para o lote; handler que falha no meio deixa `PendingRollbackError` para as mensagens seguintes | `app/mensageria/polling.py:173-178` | `await db.rollback()` no `except`, ou sessão por mensagem |
| 7 | minor | Confirmação de reposição não valida `filial.ativa` (router de pedidos recusa com 409) — desvio pequeno de RNF-05/constitution nº 3 | `app/mensageria/copiloto.py:404` vs `app/routers/pedidos.py:69-72` | Carregar `Filial` e recusar se inativa, com mensagem amigável |
| 8 | minor | Idempotência do polling só em memória; reentrega no restart. Mitigado por efeito colateral (cache vazio recusa "confirmar"), não por design | `app/mensageria/polling.py:37-38,158-166` | Persistir último offset/update_id processado |

Sem código morto relevante, sem TODO/FIXME no diff, sem segredo commitado (tokens de teste são dummies — `tests/test_copiloto.py:3600,3628`).

## Riscos assumidos

- Timezone do resumo em UTC ("08:00" default = 05:00 BRT) — ambiguidade de spec, documentada em `resumo.py:10-14`. A resolver com o usuário ou em spec futura.
- Deploy single-process: dedup de update_id e cache de sugestões são in-memory.
- Migração muta settings só em memória (`app/main.py:67`).
- `tests/test_copiloto.py:1046` valida pipeline compartilhado inspecionando código-fonte (teste de implementação), embora o comportamento esteja coberto por `:1053,1086`.

## Correções derivadas

- T-R01: Achado 1 (bloqueio) — gate de alertas/`telegram_configurado()` pós-migração do chat legado.
- T-R02: Achado 2 (major) — `Usuario.ativo` no vínculo ativo do copiloto + teste.
- T-R03: Achados 5, 6, 7 (minors de baixo custo) — linha física no lote, rollback no polling, `filial.ativa` na confirmação.
- Achados 3, 4, 8: pendentes de decisão de escopo (emendar spec ou corrigir) — ver "Riscos assumidos".
