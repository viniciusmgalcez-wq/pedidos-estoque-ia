# Spec: Copiloto de Operações no Telegram + Operações em Lote
Origem: brief.md de 2026-12-13

## Histórias de usuário
- Como **estoquista**, quero receber no meu Telegram alertas com contexto (produto, filial, consumo, urgência) quando o estoque está baixo, para agir antes da ruptura sem abrir o sistema.
- Como **estoquista**, quero confirmar uma reposição pelo chat ("confirmar reposição"), para dar baixa na ação em segundos, de fora do computador.
- Como **vendedor**, quero consultar pedidos e clientes pelo chat, para atender clientes pelo celular durante o dia.
- Como **admin**, quero vincular cada usuário ao seu próprio chat Telegram na tela de Configurações, para que cada pessoa receba só o que compete ao seu perfil/filial.
- Como **admin/estoquista**, quero importar em massa entradas de estoque via CSV, para lançar 50 entradas sem repetir cliques.
- Como **admin/vendedor**, quero criar pedidos em massa via CSV/API, para migrar ou carregar listas de pedidos de uma vez.

## Requisitos funcionais

### Frente 1 — Copiloto no Telegram

RF-01: Cada usuário pode ter um chat Telegram vinculado — o próprio usuário em "Minha conta" ou um admin na tela de Configurações — com teste de envio na hora do vínculo. O chat existente na configuração da empresa é migrado para o vínculo do admin na primeira execução. — Verificação: vincular chat → mensagem de teste chega no Telegram; vínculo visível (chat mascarado) na tela; config antiga migrada sem alertas perdidos.

RF-02: Mensagens de um chat NÃO vinculado são rejeitadas com orientação para procurar um admin, e nada é executado. — Verificação: enviar mensagem de chat desconhecido → resposta amigável, nenhum efeito no sistema, evento em auditoria.

RF-03: Alerta de estoque baixo/crítico é enviado ao chat dos usuários com perfil adequado da MESMA filial do estoque, contendo produto, filial, estoque atual, mínimo e urgência. — Verificação: baixar estoque de uma filial → mensagem chega ao estoquista/admin daquela filial, com os campos corretos; não chega a usuários de outra filial.

RF-04: Alerta de pedido é enviado ao vendedor que criou o pedido e aos admins da filial do pedido quando o pedido é CONFIRMADO. Criação de rascunho NÃO notifica (decisão pós-review — rascunhos aparecem no resumo diário e no relatório da importação em lote). — Verificação: confirmar pedido → mensagem chega ao criador e aos admins da filial; outros vendedores da mesma filial não recebem.

RF-05: Consulta pelo chat: mensagens em linguagem natural sobre estoque, pedidos, vendas e clientes são respondidas com dados reais do banco (reaproveitando o pipeline do assistente: validação de SQL somente leitura + fallback por templates). — Verificação: "estoque do MOT-0450?" pelo chat → resposta com o valor correto do banco.

RF-06: Comandos diretos funcionam sem LLM: `/estoque <sku>`, `/pedidos <n>`, `/reposicao`, `/ajuda`. — Verificação: enviar cada comando → resposta correta mesmo com OpenRouter desativado (sem chave).

RF-07: Sugestão de reposição: para cada produto abaixo do mínimo (por filial), o sistema calcula consumo médio a partir do histórico de movimentações e sugere quantidade a repor (alvo: 14 dias de cobertura), com urgência — crítico quando estoque 0 ou cobertura menor que 7 dias. — Verificação: `/reposicao` pelo chat e consulta na API (`GET /mensageria/reposicao/sugestoes`, somente leitura, admin/estoquista — decidido pós-review) → lista com produto, filial, estoque, consumo médio, sugestão e urgência, coerente com os dados.

RF-08: Ação com confirmação: o usuário confirma a reposição sugerida pelo chat; o sistema cria um pedido de REPOSIÇÃO associado ao cliente especial "FORNECEDOR - REPOSIÇÃO" (criado automaticamente na primeira vez), status rascunho, origem "copiloto_telegram" e evento de auditoria. O pedido de reposição NÃO usa status confirmado na criação — confirmação no fluxo atual desconta estoque (saída), e reposição é entrada futura. Confirmar a mesma sugestão duas vezes recusa com "reposição já confirmada". — Verificação: confirmar → pedido rascunho aparece no sistema com origem correta e cliente especial; estoque inalterado; auditoria com chat_id mascarado e usuário; repetir confirmação → recusa amigável.

RF-09: Ação pelo chat respeita permissões: só perfis autorizados a movimentar/criar pedidos podem confirmar reposição; quem não pode recebe recusa explicando por quê. — Verificação: vendedor tentando confirmar reposição → recusa amigável; estoquista/admin → executa.

RF-10: Resumo periódico: cada chat vinculado recebe um resumo diário (pendências e destaques da sua filial/perfil) gerado por regras, sem LLM, no horário configurado — default 08:00, ajustável por usuário na tela de Configurações, interpretado no fuso America/Sao_Paulo (decisão pós-review; overridável via env `FUSO_RESUMO`). O resumo COMPLEMENTA os alertas por evento (não substitui). — Verificação: disparar a geração manualmente (endpoint de teste) → conteúdo correto para o perfil/filial; alterar horário na tela → agendamento reflete o novo valor.

### Frente 2 — Operações em lote

RF-11: Importação de entradas de estoque via CSV (SKU, quantidade, filial, observação opcional), aceitando vírgula ou ponto-e-vírgula como separador e no máximo 1000 linhas por arquivo; validação linha a linha: SKU inexistente, quantidade inválida e filial inacessível viram erro reportado, não travam o lote inteiro. — Verificação: CSV com linhas válidas e inválidas → entradas válidas gravadas; relatório lista as inválidas com número da linha e motivo; arquivo com 1001 linhas → recusa com limite informado.

RF-12: Importação de pedidos em massa via CSV/API (cliente por documento, itens por SKU/quantidade): pedidos com estoque suficiente em todas as linhas são CONFIRMADOS direto; os que não têm, viram rascunho com o motivo no relatório ("estoque insuficiente em SKU X"). — Verificação: CSV com 3 pedidos → o que tem estoque nasce confirmado (baixa atômica normal), o que não tem nasce rascunho e o relatório explica; erros de linha (cliente/SKU inexistente) reportados sem travar o lote.

RF-13: Toda importação registra origem "importacao" na movimentação/pedido e evento em auditoria com total de linhas processadas, gravadas e rejeitadas. — Verificação: auditoria contém o evento com os contadores corretos.

RF-14: Interface web de importação: upload do CSV, pré-visualização com validação antes de gravar, botão confirmar e relatório final. — Verificação: subir CSV inválido → pré-visualização mostra erros e NADA grava; CSV válido → grava e mostra resumo.

RF-15: Permissões de lote: entradas em lote seguem a mesma regra de movimentação (admin/estoquista); pedidos em lote seguem a regra de pedidos (admin/vendedor), com vínculo ao usuário que importou. — Verificação: chamada da API com perfil errado → 403.

## Requisitos não-funcionais
RNF-01: Nenhuma ação proativa (alerta, resumo, sugestão, confirmação) depende de LLM; LLM só na consulta livre, com fallback existente. — Verificação: executar fluxo com OpenRouter desativado → tudo funciona exceto pergunta livre fora de template.
RNF-02: chat_id nunca aparece por inteiro em telas, logs ou auditoria (mascaramento já existente mantido). — Verificação: inspecionar resposta da API e auditoria → chat mascarado.
RNF-03: Sem infra nova: polling do Telegram roda como task de fundo do processo FastAPI, com backoff e tolerância a reinício (mensagens duplicadas não executam ação duas vezes). — Verificação: reiniciar a API → polling retoma; mensagem repetida não duplica ação (idempotência por update_id).
RNF-04: Importação de 500 linhas completa em menos de 30s sem travar a API para outros usuários. — Verificação: cronometrar importação de 500 linhas válidas.
RNF-05: Ações do chat e importações passam pela mesma validação de negócio das telas (nenhum atalho de escrita direta no banco). — Verificação: revisão de código + tentativa de ação inválida pelo chat → recusa com o mesmo motivo das telas.

## Critérios de aceite (Definition of Done)
- [ ] Usuário vinculado recebe alerta de estoque crítico da sua filial com produto, estoque e urgência; usuário de outra filial não recebe.
- [ ] Consulta "estoque do MOT-0450?" pelo chat responde com dado real; comando `/estoque MOT-0450` responde sem LLM.
- [ ] `/reposicao` lista sugestões coerentes com o histórico; confirmar uma sugestão cria pedido com origem "copiloto_telegram" + auditoria.
- [ ] Chat não vinculado não consegue executar nada, recebendo orientação; evento registrado.
- [ ] CSV de 50 entradas com 3 linhas inválidas grava as 47 e reporta as 3 por linha/motivo.
- [ ] CSV de pedidos em massa cria os pedidos com origem "importacao" e auditoria com contadores.
- [ ] Tela de importação valida antes de gravar (CSV inválido não grava nada).
- [ ] Permissões por perfil respeitadas em chat e lote (403/recusa nos casos errados).
- [ ] Suíte pytest cobre RF-02, RF-05..09, RF-11..13, RF-15 e passa; build e lint do frontend passam.
- [ ] Sem infra nova: nenhum serviço além da API, Postgres e Telegram/OpenRouter existentes.

## Fora de escopo
- Emissão de NF-e/NFS-e (fase 2 traz só campos de nota + XML de entrada).
- RPA/scraper de sistemas de terceiros.
- App nativo (fase 3: PWA).
- Previsão de demanda estatística e monitor autônomo de anomalias (fases futuras).
- Serviços pagos (LLM paga, filas externas, cron externo).
- Múltiplos bots ou integração com outras mensagerias (só Telegram).

## Dependências e integrações
- Telegram Bot API existente (`app/mensageria/`, `TELEGRAM_BOT_TOKEN`): hoje usa `chat_id` único da configuração da empresa — evolução para vínculo por usuário é breaking para a config atual (migração do chat existente).
- Pipeline do assistente (`app/assistente/`, papel `leitor`, validador de SQL) — reutilizado no RF-05.
- Modelos `Pedido` (exige `cliente_id`) e `movimentacoes_estoque` (tem `origem_tipo`) — ver pergunta aberta sobre pedido de compra.
- Modelagem de estoque por filial em andamento no repositório (`estoques_filial`) — alertas e sugestões devem usar a fonte correta quando ela estiver ativa.
- Auditoria existente (`app/auditoria.py`) para todos os eventos novos.

## Perguntas abertas
(nenhuma — resolvidas no clarify de 2026-12-13; ver Decisões do brief)
