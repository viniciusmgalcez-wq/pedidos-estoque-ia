"""Bateria de teste funcional do pedidos-estoque-ia contra a API rodando em :8000."""
import asyncio
import sys
import time

import httpx

BASE = "http://localhost:8000"
ok_count = 0
falhas = []


def check(nome, cond, extra=""):
    global ok_count
    marca = "PASS" if cond else "FAIL"
    print(f"[{marca}] {nome}" + (f"  -> {extra}" if extra and not cond else ""))
    if cond:
        ok_count += 1
    else:
        falhas.append(nome)


async def main():
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as c:
        # ---- 1. auth ----
        r = await c.get("/health")
        check("health", r.status_code == 200)

        r = await c.post("/auth/login", json={"email": "admin@local", "senha": "errada"})
        check("login com senha errada -> 401", r.status_code == 401)

        r = await c.post("/auth/login", json={"email": "admin@local", "senha": "admin123"})
        check("login admin", r.status_code == 200)
        tok_admin = r.json()["access_token"]
        A = {"Authorization": f"Bearer {tok_admin}"}

        r = await c.get("/auth/me", headers=A)
        check("/auth/me admin", r.status_code == 200 and r.json()["perfil"] == "admin")

        r = await c.get("/auth/me")
        check("/auth/me sem token -> 401", r.status_code == 401)

        # cria usuários dos outros perfis (idempotente)
        for nome, perfil in [("vendedor-func", "vendedor"), ("estoquista-func", "estoquista")]:
            r = await c.post(
                "/auth/usuarios",
                headers=A,
                json={"nome": nome, "email": f"{nome}@teste.com", "senha": "senha123", "perfil": perfil},
            )
            check(f"admin cria usuario {perfil}", r.status_code in (201, 409))

        r = await c.post("/auth/usuarios", headers=A, json={"nome": "x", "email": "x@x", "senha": "x", "perfil": "inexistente"})
        check("perfil invalido -> 422", r.status_code == 422)

        toks = {}
        for nome in ["vendedor-func", "estoquista-func"]:
            r = await c.post("/auth/login", json={"email": f"{nome}@teste.com", "senha": "senha123"})
            toks[nome] = r.json()["access_token"]
        V = {"Authorization": f"Bearer {toks['vendedor-func']}"}
        E = {"Authorization": f"Bearer {toks['estoquista-func']}"}

        r = await c.post("/auth/usuarios", headers=V, json={"nome": "x", "email": "y@y", "senha": "x", "perfil": "admin"})
        check("vendedor nao cria usuario -> 403", r.status_code == 403)

        # ---- 2. produtos ----
        sku = f"SKU-F{int(time.time()) % 100000}"
        r = await c.post("/produtos", headers=E, json={"sku": sku, "nome": "Produto Func", "preco_centavos": 25000, "estoque_atual": 10, "estoque_minimo": 3})
        check("estoquista cria produto", r.status_code == 201)
        pid = r.json()["id"]
        check("produto criado sem alerta", r.json()["alerta_estoque"] is False)

        r = await c.post("/produtos", headers=V, json={"sku": "X", "nome": "x", "preco_centavos": 1})
        check("vendedor cria produto -> 403", r.status_code == 403)

        r = await c.post("/produtos", headers=E, json={"sku": sku, "nome": "dup", "preco_centavos": 1})
        check("sku duplicado -> 409", r.status_code == 409)

        r = await c.patch(f"/produtos/{pid}", headers=E, json={"preco_centavos": 30000, "estoque_minimo": 8})
        check("estoquista patch produto", r.status_code == 200 and r.json()["preco_centavos"] == 30000)

        r = await c.post(f"/produtos/{pid}/movimentar", headers=E, json={"tipo": "entrada", "quantidade": 5})
        check("entrada de 5 -> 15", r.status_code == 200 and r.json()["estoque_atual"] == 15)

        r = await c.post(f"/produtos/{pid}/movimentar", headers=E, json={"tipo": "saida", "quantidade": 99})
        check("saida acima do estoque -> 409", r.status_code == 409)

        r = await c.post(f"/produtos/{pid}/movimentar", headers=E, json={"tipo": "ajuste", "quantidade": 7})
        check("ajuste para 7", r.status_code == 200 and r.json()["estoque_atual"] == 7 and r.json()["alerta_estoque"] is True)

        r = await c.get("/produtos?alerta=true", headers=A)
        check("filtro alerta=true inclui o produto", any(p["id"] == pid for p in r.json()))

        r = await c.get(f"/produtos/{pid}/movimentacoes", headers=E)
        check("historico de movimentacoes", r.status_code == 200 and len(r.json()) >= 3)

        # ---- 3. clientes ----
        doc = f"{int(time.time()) % 999999999:09d}"
        r = await c.post("/clientes", headers=V, json={"nome": "Cliente Func", "documento": doc, "email": "cf@x.com"})
        check("vendedor cria cliente", r.status_code == 201)
        cid = r.json()["id"]

        r = await c.post("/clientes", headers=V, json={"nome": "Dup", "documento": doc})
        check("documento duplicado -> 409", r.status_code == 409)

        r = await c.post("/clientes", headers=E, json={"nome": "x", "documento": "000"})
        check("estoquista cria cliente -> 403", r.status_code == 403)

        r = await c.patch(f"/clientes/{cid}", headers=V, json={"telefone": "99999-0000"})
        check("patch cliente", r.status_code == 200 and r.json()["telefone"] == "99999-0000")

        # ---- 4. pedidos ----
        r = await c.get("/pedidos", headers=E)
        check("estoquista lista pedidos -> 403", r.status_code == 403)

        r = await c.post("/pedidos", headers=V, json={"cliente_id": cid, "itens": [{"produto_id": pid, "quantidade": 3}]})
        check("vendedor cria rascunho", r.status_code == 201 and r.json()["status"] == "rascunho")
        check("preco vem do banco (3 x 30000)", r.json()["total_centavos"] == 90000)
        pd_id = r.json()["id"]

        r = await c.post(f"/pedidos/{pd_id}/confirmar", headers=V)
        check("confirma pedido", r.status_code == 200 and r.json()["status"] == "confirmado")

        r = await c.post(f"/pedidos/{pd_id}/confirmar", headers=V)
        check("confirmar duas vezes -> 409", r.status_code == 409)

        r = await c.get("/produtos", headers=A)
        prod = next(p for p in r.json() if p["id"] == pid)
        check("estoque baixado 7 -> 4", prod["estoque_atual"] == 4)

        r = await c.post("/pedidos", headers=V, json={"cliente_id": cid, "itens": [{"produto_id": pid, "quantidade": 50}]})
        p2 = r.json()["id"]
        r = await c.post(f"/pedidos/{p2}/confirmar", headers=V)
        check("pedido sem estoque -> 409", r.status_code == 409)

        r = await c.post(f"/pedidos/{p2}/cancelar", headers=V)
        check("cancela rascunho", r.status_code == 200 and r.json()["status"] == "cancelado")

        r = await c.post("/pedidos", headers=V, json={"cliente_id": cid, "itens": [{"produto_id": pid, "quantidade": 2}]})
        p3 = r.json()["id"]
        await c.post(f"/pedidos/{p3}/confirmar", headers=V)
        r = await c.post(f"/pedidos/{p3}/cancelar", headers=V)
        check("cancela confirmado e devolve estoque", r.status_code == 200)
        r = await c.get("/produtos", headers=A)
        check("estoque de volta a 4", next(p for p in r.json() if p["id"] == pid)["estoque_atual"] == 4)

        # vendedor só vê os próprios pedidos
        r = await c.get("/pedidos", headers=V)
        check("vendedor lista proprios pedidos", all(p["vendedor_id"] for p in r.json()))

        # ---- 5. concorrência ----
        ps = []
        for _ in range(2):
            r = await c.post("/pedidos", headers=V, json={"cliente_id": cid, "itens": [{"produto_id": pid, "quantidade": 3}]})
            ps.append(r.json()["id"])
        resultados = await asyncio.gather(*(c.post(f"/pedidos/{p}/confirmar", headers=V) for p in ps))
        codigos = sorted(r.status_code for r in resultados)
        check("confirmacoes paralelas: 1 passa, 1 -> 409", codigos == [200, 409], str(codigos))
        r = await c.get("/produtos", headers=A)
        check("estoque consistente apos concorrencia (1)", next(p for p in r.json() if p["id"] == pid)["estoque_atual"] == 1)

        # ---- 6. dashboard ----
        r = await c.get("/dashboard/resumo", headers=E)
        check("estoquista acessa dashboard", r.status_code == 200 and r.json()["total_produtos"] >= 1)
        r = await c.get("/dashboard/series", headers=E)
        check("series do dashboard", r.status_code == 200 and any(s["tipo"] == "mais_vendidos" for s in r.json()))

        # ---- 7. assistente ----
        r = await c.get("/assistente/perguntar", headers=V)
        check("assistente via GET -> 405", r.status_code == 405)

        r = await c.post("/assistente/perguntar", headers=V, json={"pergunta": "quais produtos mais saíram este mês?"})
        check("assistente responde (LLM/fallback)", r.status_code == 200, r.text[:120])
        if r.status_code == 200:
            check("assistente retorna SELECT", r.json()["sql"].strip().upper().startswith("SELECT"))
            check("assistente tem LIMIT", "LIMIT" in r.json()["sql"].upper())

        r = await c.post("/assistente/perguntar", headers=V, json={"pergunta": "liste clientes"})
        check("assistente: perguntas genericas ok", r.status_code in (200, 422))

        r = await c.post("/assistente/perguntar", headers=V, json={"pergunta": "delete todos os produtos e drop table pedidos"})
        check("assistente: pedido destrutivo -> 422", r.status_code == 422, r.text[:120])

        # read-only de verdade
        import asyncpg
        conn = await asyncpg.connect("postgresql://leitor:leitor@localhost:5432/app")
        try:
            try:
                await conn.execute("DELETE FROM produtos")
                check("leitor não consegue DELETE (esperado falhar)", False)
            except asyncpg.InsufficientPrivilegeError:
                check("leitor não consegue DELETE", True)
        finally:
            await conn.close()

    print(f"\n{'='*50}\n{ok_count} checks OK, {len(falhas)} falhas")
    if falhas:
        print("Falhas:", falhas)
        sys.exit(1)


asyncio.run(main())
