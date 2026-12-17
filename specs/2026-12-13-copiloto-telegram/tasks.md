# Tasks: Copiloto de Operações no Telegram + Operações em Lote
Plano: specs/2026-12-13-copiloto-telegram/plan.md

## T-01 [S] Congelar a base: commitar o WIP de estoque por filial
- Faz: commitar o trabalho em andamento (`app/estoque_svc.py`, migration `estoques_filial`, ajustes de pedidos/produtos/models) para a feature partir de base estável; rodar a suíte para confirmar o estado.
- Arquivos: working tree atual (git)
- Aceite: `git status` limpo e `uv run pytest tests/ -q --ignore=tests/test_api.py -k "not pedido"` verde na base (testes de pedido/estoque do WIP avaliados no commit do WIP, não aqui)
- Depende de: —

## T-02 [M] Migration: vínculos de Telegram e origem de pedidos
- Faz: migration alembic (`down_revision = f2a4b5c6d7e8`) criando `vinculos_telegram` (usuario_id único → usuarios, chat_id, horario_resumo default "08:00", ativo, timestamps) e coluna `origem` (varchar 40, nullable) em `pedidos`; modelos correspondentes em `app/models.py`.
- Arquivos: `alembic/versions/` (nova), `app/models.py`
- Aceite: `uv run alembic upgrade head` + `downgrade -1` + `upgrade head` sem erro; teste de integração cria/vê as estruturas
- Depende de: T-01

## T-03 [M] Vínculo de chat: endpoints e migração do chat legado
- Faz: endpoints admin em `configuracoes.py` (listar/criar/remover vínculo, disparar mensagem de teste) com chat mascarado; usuário comum gerencia o próprio em `/auth` (TDD: teste antes); primeira execução migra o `chat_id` de env para o vínculo do admin e o zera da config.
- Arquivos: `app/routers/configuracoes.py`, `app/schemas/configuracao.py`, `app/mensageria/telegram.py`, `tests/test_copiloto.py` (novo)
- Aceite: testes de RF-01 passam — criar vínculo envia teste, chat mascarado na resposta, chat legado migrado (RF-01)
- Depende de: T-02

## T-04 [S] Frontend: card Copiloto em Configurações e Minha conta
- Faz: card com vínculos (chat mascarado), botão de teste, horário de resumo por usuário; usuário comum gerencia o próprio em `Conta.jsx`.
- Arquivos: `web/src/views/Configuracoes.jsx`, `web/src/views/Conta.jsx`
- Aceite: `npm run build` e `npm run lint` sem erro; fluxo manual de vínculo/teste funciona na UI
- Depende de: T-03

## T-05 [M] Alertas endereçados por vínculo
- Faz: `enviar_para_usuario` resolvendo chat pelo vínculo em `telegram.py`; `alertas.py` endereça estoque → usuários com perfil adequado da filial do estoque, pedido → criador + admins da filial; flags de config continuam sendo o mestre; auditoria de falha mantida.
- Arquivos: `app/mensageria/telegram.py`, `app/mensageria/alertas.py`, `app/routers/pedidos.py`, `app/routers/produtos.py`, `tests/test_telegram.py`
- Aceite: testes provam RF-03 e RF-04 — chega ao certo, não chega a outra filial/perfil; falha não quebra o fluxo do pedido/movimentação
- Depende de: T-03

## T-06 [L] Polling do Telegram com idempotência
- Faz: `app/mensageria/polling.py` — task asyncio do lifespan com long polling (~25s), offset por `update_id`, kill switch `TELEGRAM_POLLING_DISABLED=1`, shutdown limpo, backoff em erro; parser de comandos (`/estoque`, `/pedidos`, `/reposicao`, `/ajuda`) e texto livre.
- Arquivos: `app/mensageria/polling.py` (novo), `app/main.py`, `app/config.py`, `tests/test_copiloto.py`
- Aceite: testes de parser e idempotência (mesmo update_id processado 2x → 1 execução) passam; API sobe/sobe sem erro com polling ativo; env var desliga a task (RNF-03)
- Depende de: T-05

## T-07 [M] Comandos determinísticos e recusa de chat desconhecido
- Faz: handler dos comandos `/estoque <sku>`, `/pedidos <n>`, `/ajuda` consultando o banco diretamente (sem LLM); chat não vinculado → orientação amigável, nenhum efeito, evento de auditoria.
- Arquivos: `app/mensageria/copiloto.py` (novo), `tests/test_copiloto.py`
- Aceite: testes de RF-02 e RF-06 passam com OpenRouter desativado (sem chave) — comportamento idêntico (RNF-01)
- Depende de: T-06

## T-08 [M] Consulta livre pelo chat via pipeline do assistente
- Faz: extrair a orquestração do router `assistente.py` para função compartilhada (LLM → fallback → validar → executar); mensagem de texto livre do chat usa essa função e responde formatado.
- Arquivos: `app/routers/assistente.py`, `app/assistente/` (função extraída), `app/mensageria/copiloto.py`
- Aceite: RF-05 — pergunta "estoque do MOT-0450?" pelo chat responde dado real; teste com e sem LLM passa (mesmo pipeline do router, sem duplicação)
- Depende de: T-07

## T-09 [M] Sugestão de reposição (cálculo e comando)
- Faz: `app/mensageria/reposicao.py` — consumo médio por produto/filial a partir de `movimentacoes_estoque`, alvo 14 dias de cobertura, urgência (crítico: estoque 0 ou cobertura < 7 dias); cria cliente especial "FORNECEDOR - REPOSIÇÃO" na primeira vez; comando `/reposicao` lista sugestões numeradas com os dados do RF-07.
- Arquivos: `app/mensageria/reposicao.py` (novo), `app/mensageria/copiloto.py`, `tests/test_copiloto.py`
- Aceite: testes unitários do cálculo (casos: consumo alto, sem consumo, estoque 0) e teste de integração do comando passam — lista coerente com os dados (RF-07)
- Depende de: T-08

## T-10 [M] Confirmação de reposição pelo chat
- Faz: "confirmar N" valida sugestão pendente (cache TTL em memória), perfil com permissão de movimentação, cria pedido RASCUNHO no cliente especial com `origem="copiloto_telegram"` (sem tocar estoque), auditoria `copiloto.acao` com chat mascarado; repetição recusa "já confirmada"; sem permissão recusa explicando.
- Arquivos: `app/mensageria/copiloto.py`, `app/mensageria/reposicao.py`, `tests/test_copiloto.py`
- Aceite: RF-08 e RF-09 — pedido rascunho criado com origem correta, estoque inalterado, auditoria gravada, repetição e perfil errado recusados (RNF-05)
- Depende de: T-09

## T-11 [L] Importação em lote: entradas de estoque
- Faz: `app/routers/lote.py` — POST preview (valida, não grava) e POST confirmar; CSV com sniff de separador, UTF-8/Latin-1, máx. 1000 linhas; validação linha a linha (SKU, quantidade, filial); movimentações com `origem_tipo="importacao"`; auditoria com contadores; permissão admin/estoquista.
- Arquivos: `app/routers/lote.py` (novo), `app/schemas/` (novo), `tests/test_lote.py` (novo), `app/main.py`
- Aceite: RF-11, RF-13, RF-15 — 50 linhas com 3 inválidas grava 47 e reporta as 3 por linha/motivo; 1001 linhas recusado; perfil errado 403; 500 linhas válidas < 30s (RNF-04)
- Depende de: T-02

## T-12 [L] Importação em lote: pedidos
- Faz: mesmo padrão de preview/confirmar para pedidos (cliente por documento, itens por SKU/quantidade); estoque suficiente em todas as linhas → pedido confirmado pela baixa atômica normal (`estoque_svc`), senão rascunho com motivo no relatório; `origem="importacao"`; auditoria com contadores; permissão admin/vendedor.
- Arquivos: `app/routers/lote.py`, `tests/test_lote.py`
- Aceite: RF-12, RF-13, RF-15 — pedido com estoque nasce confirmado (baixa atômica), sem estoque nasce rascunho com motivo; erros por linha; perfil errado 403
- Depende de: T-02

## T-13 [M] Tela de importação
- Faz: view `Importacoes.jsx` com upload, pré-visualização validada (erros por linha ANTES de gravar), confirmação e relatório final; rota no menu para admin/estoquista (entradas) e admin/vendedor (pedidos).
- Arquivos: `web/src/views/Importacoes.jsx` (novo), `web/src/App.jsx`
- Aceite: RF-14 — CSV inválido na pré-visualização NÃO grava nada; válido grava e mostra resumo; build + lint sem erro
- Depende de: T-11, T-12

## T-14 [M] Resumo diário com horário configurável
- Faz: `app/mensageria/resumo.py` — conteúdo por perfil/filial por regras (pendências, alertas ativos, pedidos do dia); agendador no lifespan verifica a hora de cada vínculo; horário alterável via endpoint já criado em T-03; endpoint de disparo manual para teste.
- Arquivos: `app/mensageria/resumo.py` (novo), `app/main.py`, `tests/test_copiloto.py`
- Aceite: RF-10 — disparo manual gera resumo correto para o perfil/filial; mudar horário na tela reflete no agendamento; sem LLM (RNF-01)
- Depende de: T-05

## T-15 [M] Validação de ponta a ponta contra a Definition of Done
- Faz: executar os 10 critérios de aceite da spec (integração + roteiro manual do bot real documentado no PR); suíte pytest completa verde; build/lint do frontend zerando erros; README atualizado (copiloto + lote); revisar constitution (nenhum princípio violado).
- Arquivos: `README.md`, specs (estado), suíte
- Aceite: checklist da DoD da spec 10/10 marcado com evidência; `uv run pytest tests/ -q` verde; `npm run build` + `npm run lint` sem erro
- Depende de: T-04, T-10, T-13, T-14

## Ordem sugerida
**T-01 → T-02 → T-03 → T-05 → T-06 → T-07 → T-08 → T-09 → T-10** (caminho crítico do copiloto)
T-02 → T-11 → T-12 → T-13 (trilha do lote, paralela à crítica a partir de T-02)
T-04 e T-14 encaixam após seus predecessores sem bloquear a crítica
T-15 fecha com tudo concluído

## Cobertura
| Requisito | Tasks | Critério de aceite validado em |
|---|---|---|
| RF-01 | T-03, T-04 | T-03 (teste) + T-04 (manual) + T-15 |
| RF-02 | T-06, T-07 | T-07 (teste) + T-15 |
| RF-03 | T-05 | T-05 (teste) + T-15 (manual) |
| RF-04 | T-05 | T-05 (teste) + T-15 (manual) |
| RF-05 | T-08 | T-08 (teste) + T-15 |
| RF-06 | T-07 | T-07 (teste sem LLM) + T-15 |
| RF-07 | T-09 | T-09 (unit+integração) + T-15 |
| RF-08 | T-10 | T-10 (teste) + T-15 (manual) |
| RF-09 | T-10 | T-10 (teste) + T-15 |
| RF-10 | T-04, T-14 | T-14 (teste) + T-04 (manual) + T-15 |
| RF-11 | T-11 | T-11 (teste) + T-13 (manual) + T-15 |
| RF-12 | T-12 | T-12 (teste) + T-13 (manual) + T-15 |
| RF-13 | T-11, T-12 | T-11/T-12 (teste) + T-15 |
| RF-14 | T-13 | T-13 (manual) + T-15 |
| RF-15 | T-11, T-12 | T-11/T-12 (teste 403) + T-15 |
| RNF-01 | T-07, T-08, T-14 | testes executados sem chave OpenRouter |
| RNF-02 | T-03 | teste de mascaramento na resposta da API |
| RNF-03 | T-06 | teste de idempotência + kill switch |
| RNF-04 | T-11, T-12 | teste cronometrado de 500 linhas |
| RNF-05 | T-10, T-11, T-12 | testes de recusa com motivo igual ao fluxo das telas |

## Execução
- [x] T-01 (9796d5a, 8b2ea14)
- [x] T-02 (73170a4)
- [x] T-03 (3780854)
- [x] T-04 (145744a)
- [x] T-05 (1054a5f)
- [x] T-06 (5f5623a)
- [x] T-07 (871f821)
- [x] T-08 (742d1d7)
- [x] T-09 (d9da4ec)
- [x] T-10 (a021230)
- [x] T-11 (cccce34)
- [x] T-12 (83b0e6f)
- [x] T-13 (56cac42)
- [x] T-14 (e30b448)
- [x] T-15 (validação: 151 testes, build, lint, DoD — manual do bot pendente)

## Correções derivadas do review (ciclo 1)

- [x] T-R01 (bb3fc66) (Achado 1, bloqueio): gate de alertas pós-migração do chat legado — `telegram_configurado()` deve bastar o token (envio é por vínculo) ou o gate de alertas passa a "existe vínculo ativo"; ajustar `app/routers/mensageria.py:56` e status mostrado nas telas. Critério: com token válido + vínculo ativo e `TELEGRAM_CHAT_ID` removido do env, `talvez_alertar_estoque` envia de verdade (teste cobre o cenário).
- [x] T-R02 (1ee4749) (Achado 2, major): copiloto valida `Usuario.ativo` — join em `_vinculo_ativo` filtrando `Usuario.ativo.is_(True)`; teste: admin desativado com vínculo ativo recebe recusa orientativa no chat.
- [x] T-R03 (ae93541, 1af98f0, 95f9e3f) (Achados 5, 6, 7): (a) números de linha do relatório do lote batem com as linhas físicas do arquivo (cabeçalho não desloca índice); (b) `processar_updates` faz `rollback` no `except` do handler (uma falha não invalida as demais mensagens do lote); (c) confirmação de reposição recusa filial inativa com mensagem amigável. Critérios: um teste por subitem.

## Ciclo 2 — melhorias decididas após convergência (decisões D3/D4 + Achados 4 e 8)

- [x] T-R04 (a239023) (Achado 4, D: RF-07 emendado): endpoint `GET /mensageria/reposicao/sugestoes` (somente leitura, admin/estoquista, escopo por filial) retornando as sugestões de `reposicao.py` com produto, filial, estoque, consumo médio, sugestão e urgência. Testes: 200 com dados coerentes; 403 para vendedor.
- [x] T-R05 (ad7c81d) (Achado 8): persistir o último update_id processado (coluna `telegram_ultimo_update_id` em `configuracoes_empresa`, migration `b4c6e8f0a2d4`, novo head) — no restart, o polling retoma do offset salvo em vez de depender do cache em memória. Testes: restart simulado não reprocessa update já confirmado.
- [x] T-R06 (71ef054) (D4): horário do resumo interpretado no fuso America/Sao_Paulo (constante com override `FUSO_RESUMO` via zoneinfo); "uma vez por dia" passa a ser por dia local. Atualizar docstrings. Testes: 08:00 configurado dispara às 08:00 BRT (11:00 UTC), não às 08:00 UTC.
