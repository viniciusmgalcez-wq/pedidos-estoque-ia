"""Geração de imagens vetoriais de estúdio para produtos usando Nemotron (OpenRouter).

O modelo configurado (ex.: `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`)
gera as formas geométricas do produto dentro de um palco de estúdio 3D padronizado
(fundo `#e8eef5 -> #f6f9fc`, sombra suave, paleta aço/alumínio + azul cobalto + ciano),
mantendo harmonia visual com os renders do catálogo.

Segurança:
- Sanitização estrita via XML ElementTree com allowlist de tags e atributos SVG.
- Bloqueia `<script>`, `<foreignObject>`, handlers `on*`, `javascript:` e URLs externas.
- Empacota como `data:image/svg+xml;base64,...`, compatível com serverless (Vercel) e Postgres.
- Se a API do OpenRouter falhar ou não houver chave configurada, entrega um fallback
  vetorial industrial de estúdio por categoria para nunca quebrar o cadastro.
"""

from __future__ import annotations

import base64
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import httpx

from app.config import get_settings

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

ALLOWED_TAGS = {
    "svg", "defs", "g", "path", "rect", "circle", "ellipse", "line",
    "polyline", "polygon", "lineargradient", "radialgradient", "stop",
}

ALLOWED_ATTRS = {
    "id", "viewbox", "width", "height", "fill", "fill-opacity", "fill-rule",
    "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-opacity",
    "stroke-dasharray", "opacity", "transform", "d", "x", "y", "rx", "ry",
    "cx", "cy", "r", "x1", "y1", "x2", "y2", "fx", "fy", "points",
    "offset", "stop-color", "stop-opacity", "gradientunits", "gradienttransform",
}

_UNSAFE_VALUE_RE = re.compile(r"(javascript:|data:|url\s*\(\s*['\"]?\s*https?:|expression\s*\()", re.IGNORECASE)
_LOCAL_URL_RE = re.compile(r"^url\s*\(\s*#[A-Za-z_][A-Za-z0-9_-]*\s*\)$")

STUDIO_DEFS = """
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#e3ebf3"/>
    <stop offset="65%" stop-color="#eff4f9"/>
    <stop offset="100%" stop-color="#f7fafe"/>
  </linearGradient>
  <radialGradient id="floorGlow" cx="50%" cy="50%" r="50%">
    <stop offset="0%" stop-color="#0f294a" stop-opacity="0.22"/>
    <stop offset="60%" stop-color="#0f294a" stop-opacity="0.08"/>
    <stop offset="100%" stop-color="#0f294a" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="cobalt" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#2563ab"/>
    <stop offset="48%" stop-color="#144482"/>
    <stop offset="100%" stop-color="#0a254d"/>
  </linearGradient>
  <linearGradient id="cobaltLight" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#4b89d4"/>
    <stop offset="100%" stop-color="#194e91"/>
  </linearGradient>
  <linearGradient id="steel" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#f1f5f9"/>
    <stop offset="45%" stop-color="#cbd5e1"/>
    <stop offset="78%" stop-color="#94a3b8"/>
    <stop offset="100%" stop-color="#64748b"/>
  </linearGradient>
  <linearGradient id="steelDark" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#64748b"/>
    <stop offset="55%" stop-color="#334155"/>
    <stop offset="100%" stop-color="#1e293b"/>
  </linearGradient>
  <linearGradient id="cyan" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#67e8f9"/>
    <stop offset="55%" stop-color="#0ea5e9"/>
    <stop offset="100%" stop-color="#0369a1"/>
  </linearGradient>
  <linearGradient id="glass" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#ffffff" stop-opacity="0.82"/>
    <stop offset="100%" stop-color="#bae6fd" stop-opacity="0.32"/>
  </linearGradient>
</defs>
""".strip()

PROMPT_SISTEMA = (
    "Você é um designer industrial 3D especialista em ilustrações SVG vetoriais de estúdio. "
    "Desenhe o produto solicitado em vista isométrica 3/4, perfeitamente centralizado no quadro 400x300 "
    "(área útil estrita: x entre 100 e 300, y entre 55 e 232).\n"
    "Gradientes já disponíveis no palco (use com url(#id)):\n"
    "- url(#cobalt): corpo/pintura azul cobalto industrial 3D\n"
    "- url(#cobaltLight): face superior iluminada azul cobalto\n"
    "- url(#steel): aço escovado / alumínio polido\n"
    "- url(#steelDark): cavidades, roscas, sombras internas ou borracha\n"
    "- url(#cyan): detalhe técnico, anel, visor ou LED ciano\n"
    "- url(#glass): vidro/acrílico translúcido\n"
    "REGRAS ESTRITAS:\n"
    "1. Responda SOMENTE com um único grupo <g id=\"produto\">...</g>, minificado, sem markdown, sem comentários e sem texto extra.\n"
    "2. Use EXATAMENTE entre 10 e 18 formas geométricas bem proporcionadas (path, rect, circle, ellipse, polygon) — NUNCA repita micro-elementos em loop.\n"
    "3. Inclua 2 a 3 realces especulares finos (stroke=\"#ffffff\" stroke-opacity=\"0.45\") para dar acabamento 3D realista de estúdio.\n"
    "4. NÃO desenhe fundo nem sombra de chão (o palco já tem). NÃO use <text>, <script> ou links externos. Feche com </g>."
)


@dataclass
class ImagemGerada:
    imagem_url: str
    modelo: str
    fonte: str  # "nemotron" | "fallback"


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1].lower()
    return tag.lower()


def _valor_seguro(attr: str, val: str) -> bool:
    v = val.strip()
    if not v or _UNSAFE_VALUE_RE.search(v):
        return False
    if attr in {"fill", "stroke"} and "url(" in v.lower():
        return bool(_LOCAL_URL_RE.match(v))
    return True


def _sanitizar_elemento(elem: ET.Element) -> ET.Element | None:
    tag = _local_tag(elem.tag)
    if tag not in ALLOWED_TAGS:
        return None
    novo = ET.Element(f"{{{SVG_NS}}}{tag}")
    for k, v in elem.attrib.items():
        kl = k.split("}", 1)[-1].lower()
        if kl.startswith("on") or kl not in ALLOWED_ATTRS:
            continue
        if _valor_seguro(kl, v):
            # Preserva camelCase esperado por atributos SVG críticos
            chave = {
                "viewbox": "viewBox",
                "gradientunits": "gradientUnits",
                "gradienttransform": "gradientTransform",
            }.get(kl, kl)
            novo.set(chave, v.strip())
    for filho in list(elem):
        san = _sanitizar_elemento(filho)
        if san is not None:
            novo.append(san)
    return novo


def _extrair_fragmento_svg(texto: str) -> str | None:
    """Extrai <g ...>...</g> ou <svg ...>...</svg> (recupera fechamento se truncado)."""
    limpo = re.sub(r"```(?:xml|svg|html)?", "", texto, flags=re.IGNORECASE).replace("```", "").strip()
    limpo = re.sub(r"<!--.*?-->", "", limpo, flags=re.DOTALL)

    # Caso 1: <svg ...>...</svg> completo
    m_svg = re.search(r"<svg\b[^>]*>.*</svg>", limpo, flags=re.IGNORECASE | re.DOTALL)
    if m_svg:
        return m_svg.group(0)

    # Caso 2: <g ...>...</g> completo
    m_g = re.search(r"<g\b[^>]*>.*</g>", limpo, flags=re.IGNORECASE | re.DOTALL)
    if m_g:
        return m_g.group(0)

    # Caso 3: truncado perto do fim — recupera até o último elemento fechado
    m_start = re.search(r"<(g|svg)\b[^>]*>", limpo, flags=re.IGNORECASE)
    if not m_start:
        return None
    trecho = limpo[m_start.start():]
    tag_raiz = m_start.group(1).lower()
    ultimo_fim = max(trecho.rfind("/>"), trecho.rfind("</"))
    if ultimo_fim < 40:
        return None
    corte = trecho[: ultimo_fim + 2]
    if corte.endswith("</"):
        corte = trecho[: trecho.rfind("/>") + 2]
    # Fecha grupos abertos
    abertos = len(re.findall(r"<g\b", corte, re.IGNORECASE)) - len(re.findall(r"</g>", corte, re.IGNORECASE))
    if tag_raiz == "g":
        corte += "</g>" * max(1, abertos)
    else:
        corte += "</g>" * max(0, abertos) + "</svg>"
    return corte


def montar_svg_estudio(conteudo_bruto: str) -> str | None:
    """Sanitiza a saída do Nemotron e envolve no palco 400x300 de estúdio."""
    frag = _extrair_fragmento_svg(conteudo_bruto)
    if not frag:
        return None
    try:
        # Injeta namespace padrão para parse limpo
        if "xmlns=" not in frag[:120]:
            frag_ns = re.sub(r"^<(\w+)", rf'<\1 xmlns="{SVG_NS}"', frag, count=1)
        else:
            frag_ns = frag
        raiz = ET.fromstring(frag_ns)
    except ET.ParseError:
        return None

    san = _sanitizar_elemento(raiz)
    if san is None:
        return None

    # Conta formas geométricas válidas para garantir que não saiu vazio
    formas = {"path", "rect", "circle", "ellipse", "polygon", "polyline", "line"}
    qtd_formas = sum(1 for el in san.iter() if _local_tag(el.tag) in formas)
    if qtd_formas < 3:
        return None

    tag_raiz = _local_tag(san.tag)
    if tag_raiz == "svg":
        # Se o modelo devolveu um <svg> completo, injeta nossos defs se necessário e padroniza viewBox
        san.set("viewBox", san.get("viewBox") or "0 0 400 300")
        xml_str = ET.tostring(san, encoding="unicode")
        return xml_str

    # Caso padrão (<g id="produto">): envolve no palco de estúdio padronizado
    grupo_xml = ET.tostring(san, encoding="unicode")
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 400 300">'
        f"{STUDIO_DEFS}"
        '<rect width="400" height="300" fill="url(#bg)"/>'
        '<ellipse cx="200" cy="242" rx="112" ry="18" fill="url(#floorGlow)"/>'
        f"{grupo_xml}"
        "</svg>"
    )


def svg_para_data_uri(svg_xml: str) -> str:
    b64 = base64.b64encode(svg_xml.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def _fallback_grupo_por_categoria(nome: str) -> str:
    """Ilustração vetorial de estúdio limpa quando a API de IA estiver indisponível."""
    n = nome.lower()
    if any(k in n for k in ("motor", "bomba", "turbina", "gerador")):
        return (
            '<g id="produto">'
            '<rect x="122" y="210" width="150" height="16" rx="4" fill="url(#cobalt)"/>'
            '<rect x="130" y="106" width="142" height="106" rx="18" fill="url(#cobalt)"/>'
            '<rect x="148" y="122" width="106" height="9" rx="4" fill="url(#cobaltLight)" opacity="0.8"/>'
            '<rect x="148" y="140" width="106" height="9" rx="4" fill="url(#cobaltLight)" opacity="0.8"/>'
            '<rect x="148" y="158" width="106" height="9" rx="4" fill="url(#cobaltLight)" opacity="0.8"/>'
            '<rect x="148" y="176" width="106" height="9" rx="4" fill="url(#cobaltLight)" opacity="0.8"/>'
            '<rect x="172" y="76" width="56" height="34" rx="7" fill="url(#cobaltLight)"/>'
            '<circle cx="132" cy="159" r="46" fill="url(#cobalt)"/>'
            '<circle cx="132" cy="159" r="34" fill="url(#steelDark)"/>'
            '<rect x="78" y="148" width="56" height="22" rx="4" fill="url(#steel)"/>'
            '<ellipse cx="78" cy="159" rx="6" ry="11" fill="url(#steelDark)"/>'
            '<path d="M145 112 H255" stroke="#ffffff" stroke-width="2.5" stroke-opacity="0.35" stroke-linecap="round"/>'
            '<rect x="266" y="126" width="22" height="66" rx="8" fill="url(#cobaltLight)"/>'
            '<circle cx="200" cy="93" r="6" fill="url(#cyan)"/>'
            '</g>'
        )
    if any(k in n for k in ("engrenag", "polia", "rolament", "disco", "serra")):
        return (
            '<g id="produto">'
            '<circle cx="206" cy="150" r="76" fill="url(#steelDark)" opacity="0.35"/>'
            '<circle cx="198" cy="148" r="74" fill="url(#steel)"/>'
            '<circle cx="198" cy="148" r="56" fill="url(#steelDark)" opacity="0.22"/>'
            '<circle cx="198" cy="148" r="46" fill="url(#steel)"/>'
            '<circle cx="198" cy="148" r="24" fill="url(#bg)"/>'
            '<circle cx="198" cy="148" r="74" fill="none" stroke="url(#steelDark)" stroke-width="10" stroke-dasharray="12 10"/>'
            '<circle cx="198" cy="148" r="30" fill="none" stroke="url(#cyan)" stroke-width="3.5" opacity="0.85"/>'
            '<rect x="193" y="119" width="10" height="10" rx="2" fill="url(#cobalt)"/>'
            '</g>'
        )
    if any(k in n for k in ("valvul", "válvul", "conex", "tubo", "flange", "hidraul", "hidrául")):
        return (
            '<g id="produto">'
            '<rect x="108" y="138" width="184" height="58" rx="14" fill="url(#steel)"/>'
            '<ellipse cx="112" cy="167" rx="16" ry="29" fill="url(#steelDark)"/>'
            '<ellipse cx="112" cy="167" rx="9" ry="18" fill="#0f172a"/>'
            '<rect x="150" y="126" width="100" height="82" rx="22" fill="url(#steel)"/>'
            '<rect x="184" y="96" width="32" height="34" rx="6" fill="url(#steelDark)"/>'
            '<path d="M196 100 L226 78 L296 74 C304 74 306 88 296 90 L228 94 L204 108 Z" fill="url(#cobalt)"/>'
            '<path d="M228 82 L292 79" stroke="#67e8f9" stroke-width="3" stroke-linecap="round" opacity="0.7"/>'
            '<rect x="166" y="156" width="68" height="22" rx="6" fill="url(#steelDark)" opacity="0.18"/>'
            '</g>'
        )
    if any(k in n for k in ("sensor", "placa", "control", "inversor", "clp", "rele", "relé", "cabo")):
        return (
            '<g id="produto">'
            '<rect x="128" y="88" width="144" height="132" rx="16" fill="url(#cobalt)"/>'
            '<rect x="142" y="102" width="116" height="56" rx="10" fill="url(#steelDark)"/>'
            '<rect x="152" y="112" width="96" height="36" rx="6" fill="url(#cyan)" opacity="0.9"/>'
            '<path d="M164 134 L182 122 L198 130 L216 118 L236 126" fill="none" stroke="#ffffff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
            '<circle cx="158" cy="184" r="9" fill="url(#steel)"/>'
            '<circle cx="192" cy="184" r="9" fill="url(#steel)"/>'
            '<circle cx="242" cy="184" r="11" fill="url(#cyan)"/>'
            '<rect x="150" y="72" width="18" height="18" rx="3" fill="url(#steel)"/>'
            '<rect x="232" y="72" width="18" height="18" rx="3" fill="url(#steel)"/>'
            '</g>'
        )
    # Caixa / equipamento industrial isométrico genérico de estúdio
    return (
        '<g id="produto">'
        '<polygon points="200,72 288,116 200,160 112,116" fill="url(#cobaltLight)"/>'
        '<polygon points="112,116 200,160 200,236 112,192" fill="url(#cobalt)"/>'
        '<polygon points="288,116 200,160 200,236 288,192" fill="url(#steel)"/>'
        '<polygon points="200,88 262,119 200,150 138,119" fill="url(#glass)"/>'
        '<path d="M156,94 L244,138" stroke="url(#cyan)" stroke-width="6" stroke-linecap="round"/>'
        '<rect x="224" y="168" width="44" height="22" rx="5" fill="url(#cobalt)" transform="skewY(-26)"/>'
        '<circle cx="144" cy="166" r="10" fill="url(#cyan)" opacity="0.9"/>'
        '</g>'
    )


def gerar_imagem_fallback(nome: str) -> str:
    svg = (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 400 300">'
        f"{STUDIO_DEFS}"
        '<rect width="400" height="300" fill="url(#bg)"/>'
        '<ellipse cx="200" cy="242" rx="112" ry="18" fill="url(#floorGlow)"/>'
        f"{_fallback_grupo_por_categoria(nome)}"
        "</svg>"
    )
    return svg_para_data_uri(svg)


async def gerar_imagem_produto(
    nome: str,
    *,
    sku: str = "",
    descricao: str = "",
) -> ImagemGerada:
    """Gera uma ilustração de estúdio via Nemotron (OpenRouter), com fallback local."""
    cfg = get_settings()
    modelo = cfg.openrouter_model

    if not cfg.openrouter_api_key:
        return ImagemGerada(
            imagem_url=gerar_imagem_fallback(nome),
            modelo=modelo,
            fonte="fallback",
        )

    prompt_usuario = f'Desenhe o produto industrial/comercial: "{nome.strip()}"'
    if sku.strip():
        prompt_usuario += f" (SKU: {sku.strip()})"
    if descricao.strip():
        prompt_usuario += f". Detalhes visuais: {descricao.strip()[:240]}"
    prompt_usuario += '. Retorne apenas <g id="produto">...</g>.'

    payload = {
        "model": modelo,
        "messages": [
            {"role": "system", "content": PROMPT_SISTEMA},
            {"role": "user", "content": prompt_usuario},
        ],
        "max_tokens": 1800,
        "temperature": 0.3,
        "reasoning": {"enabled": False},
    }
    headers = {"Authorization": f"Bearer {cfg.openrouter_api_key}"}
    url = f"{cfg.openrouter_base_url.rstrip('/')}/chat/completions"

    try:
        async with httpx.AsyncClient(timeout=24) as client:
            resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code == 200:
            msg = resp.json()["choices"][0]["message"]
            bruto = (msg.get("content") or "").strip() or (msg.get("reasoning") or "").strip()
            svg_limpo = montar_svg_estudio(bruto)
            if svg_limpo:
                return ImagemGerada(
                    imagem_url=svg_para_data_uri(svg_limpo),
                    modelo=modelo,
                    fonte="nemotron",
                )
    except Exception:
        pass

    return ImagemGerada(
        imagem_url=gerar_imagem_fallback(nome),
        modelo=modelo,
        fonte="fallback",
    )
