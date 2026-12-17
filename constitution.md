# Constitution — pedidos-estoque-ia

Princípios que governam toda feature deste repositório. Toda fase do pipeline
(brief → finish) trata este arquivo como lei. Alterações só via decisão
registrada e aprovada pelo dono.

1. **Stack imutável**: FastAPI + SQLAlchemy async + PostgreSQL + React/Vite/Tailwind; sem infra nova (fila, cron externo, cache) sem decisão registrada.
2. **Autorização no backend**: permissão por perfil (`exige_perfil`) e escopo por filial sempre validados no router — o frontend esconde, o backend decide.
3. **Escrita só pelo fluxo das telas**: qualquer novo caminho (chat, lote, importação) passa pelas mesmas validações e transações dos routers existentes — nenhum atalho direto ao banco.
4. **Estoque por filial é a fonte de verdade** (`estoques_filial` via `estoque_svc`); `produtos.estoque_atual` é agregado sincronizado, nunca escrito direto.
5. **Auditoria obrigatória** em toda ação sensível (escrita, comando, importação, ação de chat) — com origem identificada (`acao` prefixada + `detalhe`).
6. **Dados sensíveis mascarados**: chat_id, senhas e tokens nunca por inteiro em telas, logs ou auditoria.
7. **Degradar, não quebrar**: recursos com serviço externo (LLM, Telegram) precisam funcionar com fallback determinístico quando o serviço cai ou a cota esgota.
8. **Teste acompanha feature**: todo RF novo entra na suíte pytest (`tests/`, banco `app_test`); frontend verificado com `npm run build` + `npm run lint` zerando erros.
9. **Manutenção solo**: código simples e documentado vale mais que esperto; sem dependência nova sem justificativa no plan.

## Decisões registradas (pós-review, feature copiloto-telegram — 2026-12-13)

- **D1 — Alerta de Telegram é por vínculo ativo; chat global é só fallback.** `telegram_configurado()` exige apenas o token; o destino é o chat do vínculo ativo do usuário (`telegram.py`), o `TELEGRAM_CHAT_ID` do env serve de fallback legado. Motivo: a migração do chat legado para vínculos não pode desligar alertas.
- **D2 — Ações pelo chat replicam as validações dos routers.** A confirmação de reposição no chat passa pelas mesmas checagens do router de pedidos (usuário ativo, filial ativa, permissão de perfil) — chat não é atalho (princípios 2 e 3).
- **D3 — Rascunho de pedido não gera alerta; só a confirmação.** Rascunhos aparecem no resumo diário e no relatório do lote. Motivo: evitar spam de eventos intermediários.
- **D4 — Fuso do resumo diário é America/Sao_Paulo** (overridável via `FUSO_RESUMO`), não UTC. Motivo: horário configurado pelo usuário é horário local de operação.
