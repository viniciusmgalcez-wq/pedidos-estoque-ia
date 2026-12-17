# Pedidos & Estoque IA

![Pedidos & Estoque IA — Capa](docs/images/capa-sistema.png)

Sistema web de pedidos e controle de estoque com assistente de dados por IA — construído como MVP corporativo com foco em segurança: baixa atômica de estoque, pedidos concorrentes seguros, auditoria completa e consultas SQL **somente leitura** geradas por LLM.

![Stack](https://img.shields.io/badge/FastAPI-Backend-009485) ![React](https://img.shields.io/badge/React%2019-Frontend-61dafb) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-336791)

## Arquitetura do Sistema

![Arquitetura do Sistema — Pedidos & Estoque IA](docs/images/arquitetura-sistema.png)

## Funcionalidades

- **Dashboard** — faturamento, pedidos confirmados, alertas de estoque e gráficos de vendas.
- **Pedidos** — carrinho com múltiplos produtos, rascunho → confirmação com baixa atômica do estoque (transação + `saldo_apos` no ledger), cancelamento.
- **Estoque** — movimentações de entrada/saída com histórico completo (`movimentacoes_estoque`), alertas de mínimo, exportação.
- **Produtos / Clientes** — CRUD com validação de schemas e controle de permissão.
- **Assistente de IA** — pergunte em português; a LLM gera um `SELECT` que passa por um validador de segurança antes de executar num papel **somente leitura** do banco. Templates prontos cobrem perguntas comuns quando a LLM está indisponível.
- **Acessos** — administração de usuários, perfis e redefinição de senha (admin).
- **Auditoria** — registro de eventos sensíveis (login, SQL bloqueado, movimentações, alterações).
- **Mensageria** — alertas de estoque via Telegram e **Copiloto no Telegram**: vínculo por usuário/filial, comandos (`/estoque`, `/pedidos`, `/reposicao`, `/ajuda`), consultas em linguagem natural pelo chat e confirmação de reposição com auditoria.
- **Importações em lote** — entradas de estoque e pedidos em massa via CSV (pré-visualização validada, relatório por linha, origem `importacao` na auditoria), na tela Importações.
- **Resumo diário** — mensagem por perfil/filial no horário configurado, gerada por regras (sem LLM).
- **Multi-filial** — filiais com unidade matriz garantida no startup.
- **Tema claro/escuro** com alternância persistida.

## Stack

| Camada | Tecnologias |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2 (async), asyncpg, Alembic, JWT (python-jose), bcrypt |
| Banco | PostgreSQL |
| Frontend web | React 19, Vite, Tailwind CSS 4, React Router 7, Recharts, oxlint |
| App mobile/web | React Native, Expo, React Native Web |
| IA | OpenRouter (modelos gratuitos), fallback por templates |

## Permissões

| Recurso | Admin | Vendedor | Estoquista |
|---|:---:|:---:|:---:|
| Dashboard, estoque, produtos (leitura) | ✔ | ✔ | ✔ |
| Criar/editar produtos e movimentar estoque | ✔ | — | ✔ |
| Pedidos | ✔ (todos) | ✔ (somente os próprios) | — |
| Clientes (escrita) | ✔ | ✔ | — |
| Acessos, auditoria, configurações, Telegram | ✔ | — | — |
| Assistente de IA | ✔ | ✔ | ✔ |

Acessos diretos por URL a telas sem permissão exibem mensagem de restrição, e a API responde `403` — a autorização é aplicada no backend, não só no menu.

## Como rodar

Pré-requisitos: Python 3.13+ com [uv](https://docs.astral.sh/uv/), Node.js 20+, PostgreSQL.

```bash
# 1. Banco
createdb app
createuser app --superuser  # ambiente de desenvolvimento

# 2. Backend
cp .env.example .env        # ajuste DATABASE_URL e JWT_SECRET
uv sync
uv run alembic upgrade head

# 3. Frontend
cd web && npm install
```

Em terminais separados:

```bash
uv run uvicorn app.main:app --reload --port 8000   # API em http://localhost:8000
cd web && npm run dev                              # App em http://localhost:5173
```

### App mobile (Expo)

O app em `mobile/` oferece uma interface otimizada para celular e também pode ser
executado no navegador:

```bash
cd mobile
cp .env.example .env       # configure EXPO_PUBLIC_API_URL, se necessário
npm install
npm run web                # desenvolvimento web
# npm start                # Expo Go em Android/iOS
```

Para testar em um celular físico, configure `EXPO_PUBLIC_API_URL` com o IP da
máquina que executa a API e inicie o backend com bind em `0.0.0.0`. Consulte
[`mobile/README.md`](mobile/README.md) para detalhes.

Na primeira inicialização a API cria o admin automaticamente. Para popular dados de demonstração (empresa de manufatura com ~4 meses de histórico):

```bash
uv run python scripts/seed_manufatura.py
```

### Usuários de demonstração (após o seed)

| Usuário | Senha | Perfil |
|---|---|---|
| `admin@local` | `admin123` | Admin |
| `vendedor@local` | `vendedor123` | Vendedor (Marina Duarte) |
| `estoquista@local` | `estoque123` | Estoquista (Elzo Prado) |

## Assistente de IA

O assistente traduz perguntas em português para SQL que é executado com papel somente leitura (`ASSISTENTE_DB_URL`). Pipeline:

1. LLM (OpenRouter) gera o rascunho do SQL.
2. `app/assistente/validador.py` bloqueia qualquer coisa que não seja um único `SELECT` com `LIMIT`, restrito às tabelas do domínio e sem palavras-chave de escrita/DDL.
3. Execução no papel `leitor` — mesmo que o validador falhe, o banco nega escrita.

Sem `OPENROUTER_API_KEY` (ou com a cota diária do plano gratuito esgotada), perguntas comuns — mais vendidos, estoque baixo, faturamento, clientes — continuam respondidas por templates locais. O mesmo pipeline atende o **Copiloto no Telegram** (`app/mensageria/copiloto.py`), que também aceita comandos determinísticos sem depender de LLM.

## Copiloto no Telegram

1. Vincule seu chat em **Minha conta** (ou um admin vincula em **Configurações**) — um teste de envio é disparado na hora.
2. Alertas de estoque/pedido chegam por perfil e filial; chat não vinculado não executa nada.
3. `/reposicao` lista sugestões de compra (consumo dos últimos 60 dias, alvo de 14 dias de cobertura, urgência por cobertura < 7 dias).
4. `confirmar reposição <n>` cria um pedido de reposição (rascunho, origem `copiloto_telegram`, cliente especial `FORNECEDOR - REPOSIÇÃO`) — sem tocar no estoque; a entrada física é registrada depois.
5. Resumo diário no horário configurado; ações e comandos funcionam mesmo sem LLM.

## Importações em lote

Na tela **Importações** (ou via `POST /lote/...`): upload de CSV com pré-visualização validada antes de gravar, relatório por linha (número + motivo), máximo de 1000 linhas, separador `,` ou `;`, UTF-8 ou Latin-1. Entradas de estoque: `sku,quantidade[,observacao]` (admin/estoquista). Pedidos: `cliente_documento,sku,quantidade` — confirmados direto quando há estoque em todas as linhas, rascunho com motivo quando falta (admin/vendedor). Tudo auditado com contadores e origem `importacao`.

## Variáveis de ambiente

Veja `.env.example`. Principais:

| Variável | Descrição |
|---|---|
| `DATABASE_URL` | Conexão asyncpg da API |
| `JWT_SECRET` / `JWT_ALG` / `JWT_EXPIRA_MIN` | Assinatura e validade dos tokens |
| `ADMIN_SENHA_INICIAL` | Senha do admin criado no primeiro startup |
| `OPENROUTER_API_KEY` / `OPENROUTER_MODEL` | LLM do assistente (aceita modelos `:free`) |
| `ASSISTENTE_DB_URL` | Conexão somente leitura usada pelo assistente |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Alertas de estoque via Telegram |
| `CORS_ORIGINS` | Origens permitidas do frontend |

## Deploy (Vercel + Supabase)

Produção: https://pedidos-estoque-ia.vercel.app

- **Supabase** (Postgres gerenciado): projeto `pedidos-estoque-ia`. Migrations via
  `alembic upgrade head` com `DATABASE_URL` apontando para o pooler de sessão (porta 5432);
  o app em produção usa o pooler de transação (porta 6543) com `statement_cache_size=0`
  (prepared statements desabilitados — ver `app/database.py`).
- **Vercel**: um único projeto serve o web (build estático do Vite) e a API
  (FastAPI serverless em `/api/*`, entrada em `api/index.py`, roteamento em `vercel.json`).
- `TELEGRAM_POLLING_DISABLED=1` em produção: o polling do bot e o agendador do resumo são
  tasks de processo único e não rodam em serverless — alertas/resumos continuam no ambiente
  local; envio de mensagens pontuais continua funcionando.

## Testes

```bash
uv run pytest                 # suíte da API (auth, permissões, assistente, filiais, telegram)
cd web && npm run lint        # oxlint
cd web && npm run build       # build de produção
```

## Estrutura

```
app/
├── main.py            # FastAPI, CORS, rate limit, security headers
├── routers/           # auth, produtos, clientes, pedidos, dashboard,
│                      # assistente, configuracoes, filiais, auditoria, mensageria
├── schemas/           # validação Pydantic
├── assistente/        # validador de SQL, fallback por templates, execução
├── models.py          # modelos SQLAlchemy
├── database.py        # engine async + sessões
└── security.py        # rate limit, headers de segurança
web/
└── src/views/         # uma tela por domínio (Dashboard, Pedidos, Estoque, ...)
alembic/               # migrações
scripts/               # seed de demonstração
tests/                 # pytest + teste funcional end-to-end
```

## Segurança

- Senhas com bcrypt, sessão via JWT com expiração curta.
- Rate limiting por IP no login e nas rotas sensíveis.
- Security headers via middleware.
- SQL do assistente: validação em camada + papel `leitor` no PostgreSQL.
- Auditoria de eventos sensíveis.
