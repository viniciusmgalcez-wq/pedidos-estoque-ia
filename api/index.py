"""Entrada da API no Vercel (Python runtime / serverless ASGI).

O Vercel encaminha as chamadas de /api/* para esta função. Dependendo do
modo de roteamento, a função pode receber o caminho COM ou SEM o prefixo
/api — o wrapper abaixo normaliza para o formato que o FastAPI espera.
"""
from app.main import app as _fastapi_app


class _RemoverPrefixoApi:
    def __init__(self, asgi):
        self._asgi = asgi

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/api"):
            escopo = dict(scope)
            escopo["path"] = scope["path"][len("/api"):] or "/"
            await self._asgi(escopo, receive, send)
        else:
            await self._asgi(scope, receive, send)


app = _RemoverPrefixoApi(_fastapi_app)
