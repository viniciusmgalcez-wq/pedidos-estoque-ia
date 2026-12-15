# Plano: Copiloto de Operações no Telegram + Operações em Lote
Spec: specs/2026-12-13-copiloto-telegram/spec.md

## Abordagem
Duas trilhas independentes, implementadas em ordem de prioridade: (1) Copiloto — camada de mensageria bidirecional sobre a base existente (`app/mensageria/telegram.py` para envio, `app/assistente/` para consultas, `app/estoque_svc.py` para regras de estoque), com recebimento por polling `getUpdates` em task de fundo do lifespan (`app/main.py:36-39`) e uma tabela nova `vinculos_telegram` (usuário ↔ chat). (2) Lote — endpoints de importação CSV que reaproveitam exatamente os fluxos de escrita existentes (`estoque_svc`, criação/consistência de pedidos), nada de atalho no banco. Alternativas descartadas: webhook (exige URL pública/HTTPS, quebra o MVP local), filas externas (restrição "sem infra nova"), parser de mensagens via LLM (restrição "sem depender de LLM"). O WIP de estoque por filial **já é a fonte de verdade na escrita** (`estoque_svc.py:93-112` consumido por `pedidos.py:148-157` e `produtos.py:63-65`) — o copiloto se apoia nele e o WIP deve ser commitado antes da fase 6 começar.

## Componentes afetados
| Arquivo/módulo | Mudança | Motivo (RF-xx) |
|---|---|---|
| `app/models.py` + migration nova | Tabela `vinculos_telegram` (usuario_id único, chat_id, horario_resumo, ativo); coluna `origem` (varchar) em `pedidos`; campo `horario_resumo` default "08:00" | RF-01, RF-08, RF-10, RF-13 |
| `app/mensageria/telegram.py` | Função `enviar_para_usuario(usuario_id)` resolvendo chat pelo vínculo; manter `enviar_mensagem` atual | RF-03, RF-04 |
| `app/mensageria/polling.py` (novo) | Task de fundo: `getUpdates` com long polling, idempotência por `update_id` (offset persistido em memória + tolerância a duplicidade), parser de comandos e roteamento de texto livre | RF-05, RF-06, RNF-03 |
| `app/mensageria/copiloto.py` (novo) | Ações: `/estoque`, `/pedidos`, `/reposicao`, `/ajuda`, confirmação de reposição; consultas livres delegando a `validador`/`execucao`/`fallback` (sem HTTP) | RF-05–RF-09 |
| `app/mensageria/reposicao.py` (novo) | Cálculo de consumo médio/cobertura/urgência a partir de `movimentacoes_estoque` + `estoques_filial`; cliente especial "FORNECEDOR - REPOSIÇÃO" | RF-07, RF-08 |
| `app/mensageria/alertas.py` | Alertas passam a endereçar por vínculo (perfil+filial) mantendo flags de config; pedido → criador + admins da filial | RF-03, RF-04 |
| `app/mensageria/resumo.py` (novo) | Geração de resumo diário por regras; agendador no lifespan checa hora por vínculo | RF-10 |
| `app/routers/configuracoes.py` + `app/schemas/configuracao.py` | Endpoints de vínculo (listar/criar/remover/testar) e horário de resumo; migração do chat de env na primeira execução | RF-01 |
| `app/routers/lote.py` (novo) | POST preview (valida, não grava) e POST confirmar para entradas e pedidos; leitura de CSV com sniff de separador; limite 1000 linhas | RF-11–RF-14 |
| `app/main.py` | Include routers novos; startup das tasks (polling, agendador) no lifespan; shutdown limpo | RNF-03 |
| `app/assistente/validador.py` / `execucao.py` | Apenas ajuste para uso direto fora do HTTP (sem mudança de comportamento) | RF-05 |
| `web/src/views/Configuracoes.jsx`, `Conta.jsx` | Card "Copiloto": vínculo de chat (mascarado), teste de envio, horário do resumo | RF-01, RF-10 |
| `web/src/views/Importacoes.jsx` (novo) + rota em `App.jsx` | Upload CSV, pré-visualização validada, relatório final | RF-14 |
| `tests/test_copiloto.py`, `tests/test_lote.py` (novos) | Suíte dos RFs conforme estratégia abaixo | todos |

## Decisões técnicas
DT-01: **Polling `getUpdates` com long polling (timeout ~25s) em task asyncio do lifespan**, não webhook — funciona em localhost, sem TLS/domínio; offset de update garante idempotência. Alternativa descartada: webhook público (infra nova).
DT-02: **Vínculo em tabela própria** `vinculos_telegram` (1:1 com usuário), não coluna em `usuarios` — isola dados de chat, facilita auditoria e histórico de vínculos. Alternativa descartada: colunas em `usuarios` (poluiria o modelo de auth).
DT-03: **Consulta livre do chat reusa `validar_sql` + `executar_sql` + `fallback` importados diretamente** (extração da orquestração do router `assistente.py` para função compartilhada) — um único pipeline, sem duplicar validação. Alternativa descartada: chamar o router via HTTP (acoplamento artificial).
DT-04: **Reposição como pedido rascunho no cliente especial** (spec RF-08): cliente "FORNECEDOR - REPOSIÇÃO" com documento fixo `00000000000000` criado na primeira sugestão; coluna `origem` nova em `pedidos` (varchar 40) para rastreio. Alternativa descartada: status novo "compra" (mudaria enum e todas as regras de status).
DT-05: **Confirmação pelo chat com token de curta duração**: a sugestão `/reposicao` vem numerada; "confirmar 2" valida que a sugestão 2 ainda está pendente na sessão do chat (cache em memória com TTL) e que o usuário tem perfil. Recusa "já confirmada" se repetida. Alternativa descartada: estado em banco (desnecessário para confirmação efêmera).
DT-06: **Importação em lote grava linha a linha dentro de uma transação por arquivo**, com relatório por linha; falha de uma linha não reverte as válidas (comportamento do RF-11), mas a pré-visualização (RF-14) permite abortar antes. Alternativa descartada: tudo-ou-nada (travaria lotes grandes por 1 erro).
DT-07: **CSV**: sniff de separador (vírgula/ponto-e-vírgula), UTF-8 com fallback Latin-1 (Excel BR), máx. 1000 linhas (recusa acima).
DT-08: **Alertas por evento mantêm os flags existentes** (`telegram_alertas_estoque` etc.); o endereçamento muda de chat único para lista de vínculos compatíveis (perfil, filial atual do usuário). Nenhum usuário não-vinculado recebe nada.
DT-09: **Prioridade se a semana apertar**: trilha Copiloto primeiro (RF-01→09), Lote depois — acoplamento zero entre elas (decisão do brief).

## Estratégia de teste
- **Unitários**: `reposicao.py` (consumo médio/cobertura/urgência com movimentações sintéticas), parser de comandos, sniff de CSV, cálculo de endereçamento de alerta (perfil×filial).
- **Integração (pytest + `cliente_http` do conftest)**: RF-01/02 (vínculo + chat desconhecido), RF-06/07/08/09 (comandos e confirmação chamando funções do copiloto diretamente, sem Telegram real — mock de `enviar_para_usuario` como em `tests/test_telegram.py:16`), RF-11–13/15 (endpoints de lote com CSVs válidos/inválidos e perfis errados), migração do chat de env.
- **E2E manual (roteiro no PR)**: fluxo real com o bot — vínculo pela tela, alerta ao movimentar, consulta, confirmação de reposição, importação pela tela de UI.
- Cada critério de aceite da spec mapeado: os 10 itens da DoD cobertos por teste de integração ou roteiro manual explicitado.

## Riscos técnicos e rollback
| Risco | Plano B |
|---|---|
| WIP de estoque por filial mudar enquanto implementamos | Feature branch parte de um commit que congela o WIP; se `estoque_svc` mudar, só `reposicao.py`/lote se ajustam (camada única de acesso) |
| Long polling bloquear o event loop da API (o worker já travou uma vez nesta máquina) | Task dedicada com `asyncio.create_task` + httpx async; kill switch por env var `TELEGRAM_POLLING_DISABLED=1` |
| Cota OpenRouter zerada degradar consultas do chat | Comandos e ações 100% sem LLM; consulta livre cai no fallback de templates (já existente) |
| Duplicação de alertas na transição chat único → vínculos | Migração cria vínculo do admin e desativa o env legado num só deploy; flag `telegram_alertas_estoque` continua sendo o mestre |
| Importação sujar estoque | Pré-visualização obrigatória antes de gravar (RF-14), auditoria com contadores, rollback por migration não necessário (dados, não schema) |

## Fases de entrega
1. **Commit de congelamento**: commitar o WIP de estoque por filial (trabalho em andamento do repositório) para a feature partir de uma base estável.
2. **Incremento A — fundação do copiloto**: migration de vínculos + `origem` em pedidos; endpoints de vínculo/teste; migração do chat legado; card no frontend. (RF-01, parte de RF-02)
3. **Incremento B — receber e responder**: polling + parser + `/estoque`, `/pedidos`, `/ajuda` + consulta livre via pipeline do assistente; idempotência; kill switch. (RF-02, RF-05, RF-06)
4. **Incremento C — reposição**: cálculo de sugestão, cliente especial, confirmação pelo chat com auditoria; alertas endereçados por vínculo. (RF-03, RF-04, RF-07–09)
5. **Incremento D — lote**: endpoints de preview/confirmar para entradas e pedidos; tela de importação; auditoria com contadores. (RF-11–15)
6. **Incremento E — resumo diário**: agendador interno, horário configurável, conteúdo por perfil/filial. (RF-10)
7. **Polimento**: suíte completa verde, roteiro E2E manual, README atualizado.
