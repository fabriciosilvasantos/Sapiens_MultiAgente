# Monitoramento do SAPIENS com Uptime Kuma

Dashboard de disponibilidade da plataforma e das dependências externas das análises,
construído com o [Uptime Kuma](https://github.com/louislam/uptime-kuma).

## O que é monitorado

| Grupo | Monitor | Tipo | Intervalo | Critério de "no ar" |
|-------|---------|------|-----------|---------------------|
| Plataforma SAPIENS | Health check | JSON query | 60 s | `GET /healthz` → `status == "ok"` (banco SQLite + uploads) |
| Plataforma SAPIENS | Interface web | Palavra-chave | 120 s | `GET /login` contém "SAPIENS" |
| Modelo de linguagem | OpenRouter API | HTTP | 300 s | `GET /api/v1/models` responde 2xx |
| Fontes de dados externas | IBGE, INEP, MEC, CAPES | HTTP | 600 s | portal/API responde 2xx |

O dashboard público fica em `http://localhost:3001/status/sapiens`.

### Endpoint `/healthz`

Endpoint público, sem login, feito para monitores externos e para o `HEALTHCHECK` do Docker:

```json
{"status": "ok", "banco_dados": "ok", "uploads": "ok", "timestamp": "..."}
```

- Retorna **200** se o banco e a pasta de uploads estão acessíveis, **503** com `"status": "degradado"` caso contrário.
- Não traz contagem de análises nem dados de usuários (o `/api/health` completo continua exigindo login).
- Fica fora do rate limit padrão (50/min), para um monitor nunca ser bloqueado.

## Como subir

```bash
# 1. Sobe SAPIENS + Uptime Kuma (a partir da raiz do repositório)
docker compose -f monitoring/docker-compose.yml up -d --build

# 2. Cria os monitores e o dashboard (também cria o admin do Kuma no primeiro uso)
pip install -r monitoring/requirements.txt
export KUMA_PASSWORD='uma-senha-forte'
python monitoring/provision_uptime_kuma.py
```

O script pode ser executado de novo sempre que quiser: os monitores são casados pelo nome e
atualizados, sem duplicar.

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `KUMA_URL` | `http://localhost:3001` | Endereço do Uptime Kuma |
| `KUMA_USERNAME` | `admin` | Usuário admin do Kuma |
| `KUMA_PASSWORD` | — (obrigatória) | Senha do admin do Kuma |
| `SAPIENS_URL` | `http://sapiens:5000` | URL do SAPIENS **vista de dentro do Kuma** |
| `KUMA_STATUS_SLUG` | `sapiens` | Slug da página de status |

Use `--sem-externos` para monitorar só o SAPIENS.

### Kuma já existente / SAPIENS fora do Docker

Aponte `KUMA_URL` para o seu Kuma e `SAPIENS_URL` para o endereço pelo qual ele alcança o
SAPIENS (ex.: `https://sapiens.uenf.br`). Para o SAPIENS no host e o Kuma em container,
use `http://host.docker.internal:5000`.

## Notificações

Os alertas (e-mail, Telegram, Slack, Discord, etc.) são configurados na interface do Kuma em
**Configurações → Notificações** e depois associados aos monitores. O script não cria
notificações para não guardar credenciais no repositório.

## Observações

- A imagem fica fixada em `louislam/uptime-kuma:1` porque a biblioteca `uptime-kuma-api`
  usada pelo script é compatível com a série 1.x (testado com a 1.23).
- As portas são publicadas só em `127.0.0.1`. Para expor o dashboard, coloque um proxy
  reverso com HTTPS na frente.
