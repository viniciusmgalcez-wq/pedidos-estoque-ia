"""Hardening HTTP: headers de segurança e rate limit em memória."""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

# Desliga em testes (RATE_LIMIT_DISABLED=1) — o suite dispara dezenas de logins no mesmo IP.
RATE_LIMIT_DISABLED = os.environ.get("RATE_LIMIT_DISABLED", "").lower() in {"1", "true", "yes"}

# caminho -> (máx. tentativas, janela em segundos)
LIMITES: dict[str, tuple[int, float]] = {
    "/auth/login": (20, 60.0),
    "/assistente/perguntar": (40, 60.0),
}


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def checar(self, chave: str, maximo: int, janela: float) -> None:
        agora = time.monotonic()
        fila = self._hits[chave]
        while fila and agora - fila[0] > janela:
            fila.popleft()
        if len(fila) >= maximo:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Muitas tentativas. Aguarde um momento e tente de novo.",
            )
        fila.append(agora)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = RateLimiter()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        response.headers.setdefault("Cache-Control", "no-store")
        return response


def cliente_ip(request: Request) -> str:
    encaminhado = request.headers.get("x-forwarded-for")
    if encaminhado:
        return encaminhado.split(",")[0].strip()[:64]
    if request.client:
        return request.client.host[:64]
    return ""


async def aplicar_rate_limit(request: Request) -> None:
    if RATE_LIMIT_DISABLED:
        return
    caminho = request.url.path.rstrip("/") or "/"
    regra = LIMITES.get(caminho) or LIMITES.get(f"{caminho}/")
    if regra is None:
        # paths com/sem barra final
        for rota, lim in LIMITES.items():
            if caminho == rota.rstrip("/"):
                regra = lim
                break
    if regra is None:
        return
    maximo, janela = regra
    chave = f"{caminho}:{cliente_ip(request)}"
    rate_limiter.checar(chave, maximo, janela)


async def rate_limit_asgi(request: Request, call_next):
    """Middleware seguro: HTTPException vira JSONResponse (não explode o ASGI)."""
    try:
        await aplicar_rate_limit(request)
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return await call_next(request)
