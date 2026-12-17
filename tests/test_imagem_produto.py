"""Testes do gerador de imagem de produto via Nemotron + persistência de imagem_url."""

from __future__ import annotations

import base64
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app import imagem_produto_svc


def test_sanitizador_remove_script_handlers_e_url_externa():
    malicioso = (
        '<g id="produto" onclick="alert(1)">'
        '<script>alert(1)</script>'
        '<foreignObject><body onload="x()"/></foreignObject>'
        '<rect x="120" y="100" width="160" height="100" fill="url(#cobalt)" onmouseover="evil()"/>'
        '<circle cx="200" cy="150" r="30" fill="url(https://evil.example/x.svg)"/>'
        '<path d="M120 120 H280" stroke="url(#cyan)" stroke-width="4"/>'
        '<ellipse cx="200" cy="150" rx="20" ry="10" fill="url(#steel)"/>'
        "</g>"
    )
    svg = imagem_produto_svc.montar_svg_estudio(malicioso)
    assert svg is not None
    assert "<script" not in svg.lower()
    assert "foreignobject" not in svg.lower()
    assert "onclick" not in svg.lower()
    assert "onmouseover" not in svg.lower()
    assert "evil.example" not in svg.lower()
    assert "url(#cobalt)" in svg
    assert "url(#cyan)" in svg


def test_recupera_fragmento_g_truncado_no_final():
    truncado = (
        '<g id="produto">'
        '<rect x="120" y="100" width="160" height="100" rx="12" fill="url(#cobalt)"/>'
        '<circle cx="200" cy="150" r="32" fill="url(#steel)"/>'
        '<path d="M130 110 H270" stroke="#ffffff" stroke-width="2"/>'
        '<rect x="150" y="120" width="20'
    )
    svg = imagem_produto_svc.montar_svg_estudio(truncado)
    assert svg is not None
    assert svg.endswith("</svg>")
    assert "url(#cobalt)" in svg


@pytest.mark.asyncio
async def test_endpoint_gerar_imagem_com_nemotron_mockado(cliente_http, headers):
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": (
                        '<g id="produto">'
                        '<rect x="110" y="90" width="180" height="110" rx="14" fill="url(#cobalt)"/>'
                        '<circle cx="200" cy="145" r="36" fill="url(#steel)"/>'
                        '<circle cx="200" cy="145" r="14" fill="url(#cyan)"/>'
                        "</g>"
                    )
                }
            }
        ]
    }

    fake_client = AsyncMock()
    fake_client.__aenter__.return_value.post = AsyncMock(return_value=fake_resp)

    with (
        patch.object(imagem_produto_svc, "get_settings") as mock_cfg,
        patch.object(imagem_produto_svc.httpx, "AsyncClient", return_value=fake_client),
    ):
        mock_cfg.return_value.openrouter_api_key = "test-key"
        mock_cfg.return_value.openrouter_base_url = "https://openrouter.ai/api/v1"
        mock_cfg.return_value.openrouter_model = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"

        r = await cliente_http.post(
            "/produtos/gerar-imagem",
            json={"nome": "Bomba centrífuga 3 CV", "sku": "BOM-0300"},
            headers=headers("admin"),
        )

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["fonte"] == "nemotron"
    assert "nemotron" in body["modelo"]
    assert body["imagem_url"].startswith("data:image/svg+xml;base64,")
    decoded = base64.b64decode(body["imagem_url"].split(",", 1)[1]).decode("utf-8")
    assert "<svg" in decoded and "url(#cobalt)" in decoded


@pytest.mark.asyncio
async def test_endpoint_gerar_imagem_fallback_e_permissao_vendedor(cliente_http, headers):
    # Vendedor não pode gerar imagem de catálogo (só admin/estoquista)
    r_v = await cliente_http.post(
        "/produtos/gerar-imagem",
        json={"nome": "Motor 5 CV"},
        headers=headers("vendedor"),
    )
    assert r_v.status_code == 403

    # Sem chave configurada -> fallback vetorial limpo
    with patch.object(imagem_produto_svc, "get_settings") as mock_cfg:
        mock_cfg.return_value.openrouter_api_key = ""
        mock_cfg.return_value.openrouter_model = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
        r = await cliente_http.post(
            "/produtos/gerar-imagem",
            json={"nome": "Válvula solenóide 1 pol"},
            headers=headers("admin"),
        )
    assert r.status_code == 200
    assert r.json()["fonte"] == "fallback"
    assert r.json()["imagem_url"].startswith("data:image/svg+xml;base64,")


@pytest.mark.asyncio
async def test_criar_e_atualizar_produto_com_imagem_url(cliente_http, headers):
    img = imagem_produto_svc.gerar_imagem_fallback("Motor industrial")
    r = await cliente_http.post(
        "/produtos",
        json={
            "sku": "NEM-0001",
            "nome": "Motor Nemotron Teste",
            "preco_centavos": 125000,
            "estoque_atual": 5,
            "estoque_minimo": 2,
            "imagem_url": img,
        },
        headers=headers("admin"),
    )
    assert r.status_code == 201, r.text
    criado = r.json()
    assert criado["imagem_url"] == img

    # Rejeita esquema inseguro
    r_bad = await cliente_http.patch(
        f"/produtos/{criado['id']}",
        json={"imagem_url": "javascript:alert(1)"},
        headers=headers("admin"),
    )
    assert r_bad.status_code == 422
