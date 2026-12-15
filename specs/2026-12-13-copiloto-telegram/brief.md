# Brief: Copiloto de Operações no Telegram
Data: 2026-12-13 | Autor: Vinicius + agente (wf-brief)

## Problema
A operação (estoque e vendas) só é visível quando alguém abre o sistema web: quem está no chão de fábrica ou fora do computador não sabe que um produto acabou, um pedido ficou preso em rascunho ou as vendas caíram. Os alertas atuais do Telegram são reativos e pobres ("estoque abaixo do mínimo"), sem contexto de filial nem prioridade, e não permitem consultar nem agir — a decisão continua exigindo abrir o sistema, achar a tela e executar manualmente.

## Sucesso
- Zero ruptura: nenhum produto chega a estoque 0 sem um aviso prévio com contexto (filial, consumo, sugestão de quantidade).
- Decidir pelo celular: consultar estoque, pedidos e vendas pelo Telegram, sem abrir o sistema web.
- Menos trabalho manual: o sistema aponta o que fazer (repor X unidades de Y) e permite confirmar a ação pelo próprio chat, com auditoria.
- Visão de futuro: sugestão de reposição baseada no consumo histórico (~4 meses de dados do seed).

## Escopo
Inclui:
- Vínculo usuário ↔ chat Telegram (por usuário/filial), gerenciado na tela Configurações.
- Alertas priorizados e com contexto empurrados ao chat certo (estoquista vê estoque da sua filial; vendedor vê pedidos; admin vê tudo).
- Consulta pelo chat: perguntas em português respondidas pelo assistente de dados existente (mesma validação somente leitura).
- Sugestão de reposição: cálculo de consumo médio/horizonte a partir das movimentações, com quantidade sugerida e urgência.
- Ação com confirmação pelo chat: "confirmar reposição" gera pedido de compra (rascunho/confirmado conforme perfil) com registro em auditoria.
- Resumo periódico (anomalias + pendências) sem depender de LLM paga.
- **Operações em lote** (na v1, junto com o copiloto): importação em massa de entradas de estoque e criação de pedidos via CSV/API, para eliminar cliques repetitivos dentro do próprio sistema — com validação linha a linha e relatório de erros.

Não inclui:
- Emissão de NF-e/NFS-e (certificado digital + serviço de autorização = serviço pago). (fase 2: só campos de nota + XML de entrada)
- RPA/scraper de sistemas de terceiros por tela (frágil; troca de dados com terceiros será sempre via API quando existir).
- App nativo / loja de apps. (fase 3: PWA)
- Previsão de demanda estatística (séries temporais) — fase futura.
- Monitor autônomo de anomalias contínuo — fase futura.
- Serviços pagos (LLM paga, filas externas, cron externo).

## Roadmap registrado (fora da v1, não abandonado)
- **Fase 2 — Fiscal**: campos de nota no pedido (número, série, chave) + importação de XML de entrada de fornecedor dando entrada no estoque automaticamente. Fecha o ciclo com o copiloto: sugerir reposição → confirmar pelo chat → dar entrada via XML. (ordem em relação à fase 3 definida na abertura da spec)
- **Fase 3 — PWA**: sistema atual instalável no celular (ícone, tela cheia, responsivo), sem app nativo.

## Restrições
- Stack atual: FastAPI + React + PostgreSQL; sem infra nova (sem fila, sem cron externo — agendamento interno no processo da API).
- Integrações: apenas Telegram (já conectado) e OpenRouter (modelo gratuito; cota de 50 req/dia — ações proativas não podem depender de LLM).
- Prazo: 1 semana para o núcleo funcionando de ponta a ponta.
- Manutenção solo: código simples e documentado vale mais que esperto demais.

## Riscos
| Risco | Probabilidade | Mitigação |
|---|---|---|
| Cota gratuita do OpenRouter esgota e o copiloto muda de assunto para template | Alta | Ações e alertas são 100% regra/template; LLM só enriquece consulta livre, com fallback já existente |
| Segurança: qualquer um que achar o bot age no sistema | Média | Vínculo chat_id ↔ usuário; mensagem de chat não vinculado é rejeitada; ação pelo chat exige perfil com permissão e gera auditoria |
| Long polling do Telegram conflita com worker da API | Média | Polling em task de fundo do próprio processo FastAPI, com backoff; doc de decisão se precisar evoluir |
| Duas frentes na v1 (copiloto + lote) esticarem a semana | Média | Lote não depende do copiloto; implementar em trilhas separadas, copiloto tem prioridade se apertar |
| Importação em lote sujar o estoque com dados errados | Média | Validação linha a linha antes de gravar, transação por lote ou por linha (decidir no plan), relatório de erros, auditoria com origem "importacao" |

## Decisões de alinhamento
- Núcleo da v1 é o **Copiloto no Telegram** (interface principal), não painel web nem monitor autônomo — esses viram fases futuras.
- A v1 tem **duas frentes**: copiloto Telegram + **operações em lote** (importação CSV/API de entradas e pedidos).
- O chat permite **agir com confirmação** na v1 (ex.: confirmar pedido de reposição), não é só leitura.
- Mensagens **por usuário/filial**: cada usuário vincula seu próprio chat e recebe apenas o que compete ao seu perfil/filial.
- **Fiscal** significa: campos de nota + XML de entrada de fornecedor (fase 2) — **emissão de NF-e fica fora** por exigir serviço pago.
- **"Integração por tela"** foi refinada para **automatizar o próprio sistema** (operações em lote); RPA de sistemas de terceiros fica fora.
- **Mobile** significa **PWA** (fase 3), não app nativo.
- Fora de escopo explícito: emissão fiscal, RPA de terceiros, app nativo, serviços pagos.
- Ações pelo chat **não dependem de LLM** (regras determinísticas + validação existente); LLM é opcional para perguntas livre.

### Decisões do clarify (2026-12-13)
- Reposição = pedido no **cliente especial "FORNECEDOR - REPOSIÇÃO"**, criado como **rascunho** (confirmado no fluxo atual desconta estoque — reposição é entrada futura).
- Resumo diário **configurável** por usuário (default 08:00), complementa alertas por evento.
- Pedidos em lote: **confirmados direto quando há estoque**, rascunho + motivo no relatório quando falta.
- Alerta de pedido vai ao **criador + admins da filial**.
- Assunções aplicadas (corrigíveis): cobertura alvo da reposição = 14 dias, crítico < 7 dias; CSV aceita vírgula/ponto-e-vírgula, máx. 1000 linhas; usuário também vincula o próprio chat em Minha conta; alertas seguem a filial atual do usuário.

## Léxico
| Termo | Signado acordado nesta conversa |
|---|---|
| Copiloto | Interface Telegram do sistema: recebe alertas, responde consultas e executa ações confirmadas |
| Reposição | Pedido de compra sugerido pelo sistema a partir do consumo histórico, para evitar ruptura |
| Ruptura | Produto chegar a estoque 0 em uma filial sem aviso prévio |
| Vínculo | Associação chat_id Telegram ↔ usuário do sistema, com perfil e filial herdados |
| Ação com confirmação | Comando do chat que executa operação de escrita no sistema após confirmação explícita do usuário |
| Operações em lote | Importação massiva (CSV/API) de entradas de estoque e pedidos no próprio sistema, com validação e relatório de erros |
| XML de entrada | Documento fiscal eletrônico de fornecedor importado para dar entrada no estoque (fase 2) |
| PWA | Versão instalável do sistema web no celular, sem app nativo (fase 3) |
| Fase 2/3 | Roadmap registrado, cada fase com spec própria quando abrir |
