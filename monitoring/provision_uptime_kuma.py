#!/usr/bin/env python3
"""
Provisiona o dashboard do SAPIENS no Uptime Kuma.

Cria (ou atualiza, se já existirem) os monitores da plataforma e das
dependências externas e monta a página de status pública que serve de
dashboard. Pode ser executado várias vezes: monitores são casados pelo nome.

Variáveis de ambiente:
    KUMA_URL          URL do Uptime Kuma            (padrão: http://localhost:3001)
    KUMA_USERNAME     Usuário admin do Kuma         (padrão: admin)
    KUMA_PASSWORD     Senha do admin do Kuma        (obrigatória)
    SAPIENS_URL       URL do SAPIENS vista pelo Kuma (padrão: http://sapiens:5000)
    KUMA_STATUS_SLUG  Slug da página de status      (padrão: sapiens)

Na primeira execução, se o Kuma ainda não tiver admin, ele é criado com
KUMA_USERNAME/KUMA_PASSWORD.

Dependência: pip install -r monitoring/requirements.txt
"""

from __future__ import annotations

import argparse
import os
import sys

try:
    from uptime_kuma_api import MonitorType, UptimeKumaApi
except ImportError:  # pragma: no cover - mensagem amigável
    sys.exit("❌ ERRO: instale a dependência com: pip install -r monitoring/requirements.txt")


def definir_grupos(sapiens_url: str, incluir_externos: bool = True) -> list[dict]:
    """Retorna os grupos do dashboard com os monitores de cada um."""
    sapiens_url = sapiens_url.rstrip("/")
    grupos = [
        {
            "nome": "Plataforma SAPIENS",
            "monitores": [
                {
                    "name": "SAPIENS — Health check",
                    "type": MonitorType.JSON_QUERY,
                    "url": f"{sapiens_url}/healthz",
                    "jsonPath": "status",
                    "expectedValue": "ok",
                    "interval": 60,
                    "retryInterval": 30,
                    "maxretries": 2,
                    "description": "Banco SQLite e pasta de uploads (503 = degradado).",
                },
                {
                    "name": "SAPIENS — Interface web",
                    "type": MonitorType.KEYWORD,
                    "url": f"{sapiens_url}/login",
                    "keyword": "SAPIENS",
                    "interval": 120,
                    "retryInterval": 60,
                    "maxretries": 2,
                    "description": "A página de login carrega e renderiza o template.",
                },
            ],
        },
    ]
    if incluir_externos:
        externo = {"type": MonitorType.HTTP, "interval": 600, "retryInterval": 120, "maxretries": 3}
        grupos += [
            {
                "nome": "Modelo de linguagem",
                "monitores": [
                    {
                        **externo,
                        "name": "OpenRouter API",
                        "url": "https://openrouter.ai/api/v1/models",
                        "interval": 300,
                        "description": "Provedor dos LLMs usados pelos agentes.",
                    },
                ],
            },
            {
                "nome": "Fontes de dados externas",
                "monitores": [
                    {
                        **externo,
                        "name": "IBGE — API de serviços de dados",
                        "url": "https://servicodados.ibge.gov.br/api/v1/localidades/regioes",
                        "description": "Indicadores usados pela ExternalDataTool.",
                    },
                    {
                        **externo,
                        "name": "INEP (gov.br)",
                        "url": "https://www.gov.br/inep/pt-br",
                        "description": "Censo da Educação Superior, ENADE e IDEB.",
                    },
                    {
                        **externo,
                        "name": "MEC — Dados Abertos",
                        "url": "https://dadosabertos.mec.gov.br",
                    },
                    {
                        **externo,
                        "name": "CAPES — Plataforma Sucupira",
                        "url": "https://sucupira.capes.gov.br/sucupira/",
                    },
                ],
            },
        ]
    return grupos


def garantir_login(api: UptimeKumaApi, usuario: str, senha: str) -> None:
    if api.need_setup():
        print(f"• Kuma sem administrador: criando usuário '{usuario}'")
        api.setup(usuario, senha)
    api.login(usuario, senha)


def sincronizar_monitor(api: UptimeKumaApi, existentes: dict[str, int], spec: dict) -> int:
    """Cria o monitor ou atualiza o existente com o mesmo nome; retorna o id."""
    nome = spec["name"]
    if nome in existentes:
        monitor_id = existentes[nome]
        api.edit_monitor(monitor_id, **spec)
        print(f"  ↻ atualizado: {nome} (id {monitor_id})")
    else:
        monitor_id = api.add_monitor(**spec)["monitorID"]
        existentes[nome] = monitor_id
        print(f"  + criado:     {nome} (id {monitor_id})")
    return monitor_id


def sincronizar_status_page(api: UptimeKumaApi, slug: str, grupos: list[dict]) -> None:
    slugs = {p["slug"] for p in api.get_status_pages()}
    if slug not in slugs:
        api.add_status_page(slug, "SAPIENS — Status da Plataforma")
        print(f"• Página de status criada: /status/{slug}")
    api.save_status_page(
        slug,
        title="SAPIENS — Status da Plataforma",
        description=(
            "Disponibilidade da plataforma acadêmica multiagente SAPIENS "
            "e das fontes externas (LLM, INEP, IBGE, MEC, CAPES) das quais as análises dependem."
        ),
        footerText="SAPIENS — Plataforma Acadêmica Multiagente de Análise de Dados",
        showPoweredBy=False,
        publicGroupList=[
            {"name": g["nome"], "monitorList": [{"id": mid} for mid in g["ids"]]}
            for g in grupos
        ],
    )
    print(f"• Página de status atualizada com {len(grupos)} grupos")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sem-externos", action="store_true",
                        help="monitora só o SAPIENS (sem OpenRouter/INEP/IBGE/MEC/CAPES)")
    args = parser.parse_args(argv)

    kuma_url = os.getenv("KUMA_URL", "http://localhost:3001")
    usuario = os.getenv("KUMA_USERNAME", "admin")
    senha = os.getenv("KUMA_PASSWORD")
    sapiens_url = os.getenv("SAPIENS_URL", "http://sapiens:5000")
    slug = os.getenv("KUMA_STATUS_SLUG", "sapiens")

    if not senha:
        print("❌ ERRO: defina KUMA_PASSWORD (senha do admin do Uptime Kuma).", file=sys.stderr)
        return 1

    grupos = definir_grupos(sapiens_url, incluir_externos=not args.sem_externos)

    print(f"Conectando ao Uptime Kuma em {kuma_url} …")
    with UptimeKumaApi(kuma_url, timeout=30) as api:
        garantir_login(api, usuario, senha)
        existentes = {m["name"]: m["id"] for m in api.get_monitors()}
        for grupo in grupos:
            print(f"[{grupo['nome']}]")
            grupo["ids"] = [sincronizar_monitor(api, existentes, spec) for spec in grupo["monitores"]]
        sincronizar_status_page(api, slug, grupos)

    print(f"\n✅ Dashboard pronto: {kuma_url.rstrip('/')}/status/{slug}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
