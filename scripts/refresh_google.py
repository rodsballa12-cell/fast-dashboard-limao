"""Refresh diario do Google Business Profile via Supermetrics REST API.

Complementa scripts/refresh_midias.py (Meta) atualizando somente o bloco
`google_business` de data/midias_sociais.json e data/spa/midias_sociais.json.

Por que Supermetrics em vez da Google API direta:
- Rodrigo assina Supermetrics; a auth ja esta feita (rods_balla12@hotmail.com
  tem GMB conectado).
- Google Business Profile Performance API exige OAuth 2.0 (client_id/secret/
  refresh_token) — mais coisa pra configurar e manter.
- Supermetrics uniformiza o formato — mesma linha de codigo cobre outras
  fontes no futuro (LinkedIn, TikTok, etc).

Env obrigatorio:
  SUPERMETRICS_API_KEY  — pego em https://hub.supermetrics.com/token-management

Env opcional:
  SUPERMETRICS_TEAM_ID  — default 1192722 (team Rodrigo)

O script MERGE campos calculaveis (kpis_30d, rating, serie_diaria_30d,
conta_id, nome) e preserva o resto (mensagem, endereco curado, categorias,
etc — igual ao padrao de refresh_midias.py).

CLI:
  python scripts/refresh_google.py                # ambas unidades
  python scripts/refresh_google.py --unidade escova
  python scripts/refresh_google.py --dry-run

Rotina diaria do Claude (sem chave de API): a sessao busca os dados pelo
Supermetrics MCP (Performance + ReviewsTotals, GMB), grava num JSON
{"location_id": "...", "performance": [[header],[linha]...],
 "reviews": [[header],[total, media]]}
e roda `python scripts/refresh_google.py --unidade <loja> --de-arquivo <json>`,
uma vez por loja. NAO escrever
script avulso: este modo corta os dias finais que o Google ainda nao fechou
(zeros de atraso, nao de movimento), grava `dados_ate` e carimba a fonte.
Se a leitura vier de "copia guardada" (nota do MCP), refaca com datas custom.

Falha graciosa: unidade sem `google_business_location_id` no config pula
silenciosamente (SPA ainda nao criou o GBP — brief entregue ao Marketing).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timezone, timedelta
from typing import Any

try:
    import requests
except ImportError:
    requests = None  # so e necessario fora do modo --de-arquivo


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "data", "config.json")
BRT = timezone(timedelta(hours=-3))

SM_ENDPOINT = "https://api.supermetrics.com/enterprise/v2/query/data/json"
DEFAULT_TEAM_ID = "1192722"

CAMPOS_PERF = [
    "date", "views_total", "views_maps", "views_search",
    "actions_total", "actions_website", "actions_phone",
    "actions_driving_directions", "actions_messages",
    "views_search_desktop", "views_search_mobile", "views_maps_desktop", "views_maps_mobile",
]
CAMPOS_REVIEWS = ["total_review_count", "total_review_star_rating"]

# Cabecalho que o Supermetrics MCP devolve para os campos acima, na mesma ordem.
CAB_PERF = [
    "Date", "Total views", "Views on Maps", "Views on Search",
    "Total actions", "Website visits", "Phone calls",
    "Directions requests", "Messages",
    "Views on Search (Desktop)", "Views on Search (Mobile)", "Views on maps (Desktop)", "Views on maps (Mobile)",
]
CAB_REVIEWS = ["Total review count", "Avg. overall star rating"]


# ---------------------------------------------------------------------------
# Supermetrics query
# ---------------------------------------------------------------------------

def _sm_query(payload: dict, api_key: str, team_id: str) -> dict:
    """GET no Query Manager endpoint (formato do Supermetrics Hub).

    O Query Manager gera URL com ?json={...,"api_key":"api_xxx"} — este e o
    formato que funciona pras API Keys geradas pelo Hub. Bearer POST exige
    tokens de app OAuth (nao usados aqui).

    Retorna dict `data` (com sub-chave 'data' contendo linhas) ou {} em erro.
    """
    import urllib.parse
    # api_key vai DENTRO do json, nao em header
    query_json = {**payload, "team_id": team_id, "api_key": api_key}
    url = f"{SM_ENDPOINT}?json={urllib.parse.quote(json.dumps(query_json))}"

    for tentativa in range(3):
        try:
            r = requests.get(url, timeout=180)  # Supermetrics as vezes demora
            if r.status_code >= 400:
                print(f"  [warn] Supermetrics HTTP {r.status_code}: {r.text[:300]}")
                if r.status_code in (401, 403):
                    raise RuntimeError("auth falhou · verifique SUPERMETRICS_API_KEY")
                if r.status_code < 500:
                    return {}
                continue
            js = r.json()
            # Enterprise API devolve dados direto (sem envelope success/data)
            # Query Manager devolve {meta:..., data:[[header],[row1],...]}
            if isinstance(js, dict) and "data" in js:
                return js  # ja tem sub-chave data
            if isinstance(js, dict) and js.get("success") is False:
                print(f"  [warn] Supermetrics erro: {js.get('error') or js.get('meta',{}).get('error') or js}")
                return {}
            # fallback: tudo top-level
            return {"data": js} if isinstance(js, list) else js
        except requests.RequestException as e:
            print(f"  [warn] Supermetrics excecao: {e}")
    return {}


def _fetch_performance(loc_id: str, api_key: str, team_id: str) -> list[dict]:
    """Serie diaria 30d + KPIs agregados.

    GMB nao aceita 'report_type' como setting (has_report_type_selection=false).
    O Supermetrics infere o report_type dos fields escolhidos.
    """
    data = _sm_query({
        "ds_id": "GMB",
        "ds_accounts": [loc_id],
        "fields": CAMPOS_PERF,
        "date_range_type": "last_30_days",
    }, api_key, team_id)
    if not data or not data.get("data"):
        return []
    rows = data["data"][1:]  # pula header
    return [{
        "data": r[0],
        "views_total": int(r[1] or 0),
        "views_maps": int(r[2] or 0),
        "views_search": int(r[3] or 0),
        "actions_total": int(r[4] or 0),
        "actions_website": int(r[5] or 0),
        "actions_phone": int(r[6] or 0),
        "actions_directions": int(r[7] or 0),  # driving_directions -> directions
        "actions_messages": int(r[8] or 0) if len(r) > 8 else 0,
        **{k: int(r[9 + i] or 0) for i, k in enumerate(("views_search_desktop", "views_search_mobile",
                                                         "views_maps_desktop", "views_maps_mobile")) if len(r) > 9 + i},
    } for r in rows]


def _fetch_reviews(loc_id: str, api_key: str, team_id: str) -> dict:
    """Total reviews + estrelas media (valores lifetime)."""
    data = _sm_query({
        "ds_id": "GMB",
        "ds_accounts": [loc_id],
        "fields": CAMPOS_REVIEWS,
        "date_range_type": "last_30_days",
    }, api_key, team_id)
    if not data or not data.get("data") or len(data["data"]) < 2:
        return {}
    total, media = data["data"][1]
    return {
        "reviews_total": int(total or 0),
        "estrelas_media": round(float(media or 0), 1),
    }


def _ler_entrada(entrada: dict) -> tuple[list[dict], dict]:
    """Converte o formato do Supermetrics MCP (header + linhas) no do script."""
    perf = entrada.get("performance") or []
    serie = [{
        "data": r[0],
        "views_total": int(r[1] or 0), "views_maps": int(r[2] or 0),
        "views_search": int(r[3] or 0), "actions_total": int(r[4] or 0),
        "actions_website": int(r[5] or 0), "actions_phone": int(r[6] or 0),
        "actions_directions": int(r[7] or 0),
        "actions_messages": int(r[8] or 0) if len(r) > 8 else 0,
        **{k: int(r[9 + i] or 0) for i, k in enumerate(("views_search_desktop", "views_search_mobile",
                                                         "views_maps_desktop", "views_maps_mobile")) if len(r) > 9 + i},
    } for r in perf[1:]]
    rev = entrada.get("reviews") or []
    reviews = {}
    if len(rev) >= 2:
        reviews = {"reviews_total": int(rev[1][0] or 0),
                   "estrelas_media": round(float(rev[1][1] or 0), 1)}
    return serie, reviews


# ---------------------------------------------------------------------------
# Merge no arquivo
# ---------------------------------------------------------------------------

def _conferir_entrada(entrada: dict, loc_id: str) -> None:
    """Para antes de gravar: a leitura e por posicao, coluna trocada viraria numero errado."""
    if entrada.get("location_id") != loc_id:
        raise SystemExit(f"ERRO: arquivo e da conta {entrada.get('location_id')}, a loja pedida e {loc_id}. Nada gravado.")
    for bloco, campos, cab in (("performance", CAMPOS_PERF, CAB_PERF), ("reviews", CAMPOS_REVIEWS, CAB_REVIEWS)):
        linhas = entrada.get(bloco) or []
        if len(linhas) < 2:
            raise SystemExit(f"ERRO: '{bloco}' sem dados. Nada gravado.")
        if linhas[0] not in (cab, campos):
            raise SystemExit(f"ERRO: colunas inesperadas em '{bloco}': {linhas[0]}. Nada gravado.")


def _cortar_atraso(serie: list[dict]) -> tuple[list[dict], int]:
    """Tira do fim da serie os dias que o Google ainda nao fechou.

    Em 11/10/2026 o Google devolveu 09/10, 10/10 e 11/10 zerados e 08/10 sem
    nenhuma visualizacao na busca. Nao era queda de movimento, era atraso, mas
    foi gravado como se fosse dado — e a loja nunca tem busca zerada. Regra:
    enquanto o ultimo dia tiver ZERO visualizacoes na busca, ele sai. Dia sem
    dado vira ausente (NAO VEJO), nunca zero. Retorna (serie, dias_cortados).
    """
    corte = 0
    while serie and serie[-1]["views_search"] == 0:
        serie = serie[:-1]
        corte += 1
    return serie, corte


def _agregar_kpis(serie: list[dict]) -> dict:
    if not serie: return {}
    def s(k): return sum(x[k] for x in serie)
    views = s("views_total")
    acoes = s("actions_total")
    return {
        "views_total": views,
        "views_maps": s("views_maps"),
        "views_search": s("views_search"),
        "actions_total": acoes,
        "actions_phone": s("actions_phone"),
        "actions_directions": s("actions_directions"),
        "actions_website": s("actions_website"),
        "actions_messages": s("actions_messages"),
        **{k: sum(x.get(k, 0) for x in serie) for k in ("views_search_desktop", "views_search_mobile",
                                                         "views_maps_desktop", "views_maps_mobile")
           if any(k in x for x in serie)},
        "taxa_conversao_pct": round(acoes/max(views,1)*100, 2),
    }


def _historico_reviews(gb: dict, total: int) -> None:
    """Guarda o total de avaliacoes de cada dia e calcula as novas em 30 dias.

    O Google so entrega o total acumulado. Avaliacao nova no mes = total de hoje
    menos o total de 30 dias atras. Enquanto o historico tiver menos de 30 dias,
    conta desde o primeiro dia guardado e diz isso em `desde`.
    """
    hoje = datetime.now(BRT).date()
    hist = {h["data"]: h["total"] for h in (gb.get("reviews_hist") or []) if isinstance(h, dict) and h.get("data")}
    hist[hoje.isoformat()] = int(total)
    corte = (hoje - timedelta(days=60)).isoformat()
    lista = [{"data": d, "total": t} for d, t in sorted(hist.items()) if d >= corte]
    gb["reviews_hist"] = lista
    alvo = (hoje - timedelta(days=30)).isoformat()
    antes = [h for h in lista if h["data"] <= alvo]
    ref = antes[-1] if antes else lista[0]
    gb["avaliacoes_novas_30d"] = {
        "novas": int(total) - ref["total"],
        "desde": ref["data"],
        "completo": bool(antes),
    }


def _merge(base: dict, serie: list[dict], reviews: dict, loc_id: str,
           loc_nome: str | None) -> tuple[dict, dict]:
    """Aplica dados no bloco google_business. Retorna (base atualizada, resumo)."""
    gb = base.setdefault("google_business", {})
    resumo = {}

    if serie:
        serie, cortados = _cortar_atraso(serie)
        if cortados:
            print(f"  [aviso] {cortados} dia(s) finais sem fechamento do Google descartados")
        resumo["dias_descartados"] = cortados
    if serie:
        gb["dados_ate"] = serie[-1]["data"]
        gb["serie_diaria_30d"] = serie
        # historico dia a dia acumulado (cada leitura traz 30 dias): tendencia semanal do Mapa
        h = {x["data"]: x for x in (gb.get("serie_hist") or []) if x.get("data")}
        for x in serie:
            h[x["data"]] = x
        corte = (datetime.now(BRT).date() - timedelta(days=120)).isoformat()
        gb["serie_hist"] = [h[d] for d in sorted(h) if d >= corte]
        gb["kpis_30d"] = _agregar_kpis(serie)
        resumo["views_30d"] = gb["kpis_30d"]["views_total"]
        resumo["acoes_30d"] = gb["kpis_30d"]["actions_total"]

    if reviews:
        gb["rating"] = reviews
        resumo["reviews"] = reviews["reviews_total"]
        resumo["estrelas"] = reviews["estrelas_media"]
        _historico_reviews(gb, reviews["reviews_total"])

    if serie or reviews:
        gb["conectado"] = True
        gb["conectado_em"] = datetime.now(BRT).date().isoformat()
        gb["conta_id"] = loc_id
        if loc_nome:
            gb["nome"] = loc_nome
        gb["_fonte_refresh"] = ("Claude Code Remote (Routine) + Supermetrics MCP · diário automático"
                                if os.environ.get("GBP_FONTE") == "mcp"
                                else "Supermetrics REST API · refresh diario automatico")

    return base, resumo


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

UNIDADES = {
    "escova": {"prefix": "", "cfg_path": ("unidades", "escova", "midia_ids")},
    "spa":    {"prefix": "spa/", "cfg_path": ("unidades", "spa", "midia_ids")},
}


def _load_cfg() -> dict:
    with open(CONFIG) as f: return json.load(f)


def _load_base(path: str) -> dict:
    if not os.path.exists(path): return {}
    with open(path) as f: return json.load(f)


def _write(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def main() -> int:
    ap = argparse.ArgumentParser(description="Refresh GBP via Supermetrics")
    ap.add_argument("--unidade", choices=list(UNIDADES), help="Rodar so uma")
    ap.add_argument("--dry-run", action="store_true", help="Nao grava")
    ap.add_argument("--de-arquivo", metavar="JSON",
                    help="Em vez da API, le {'performance': [[header],[linha]...], "
                         "'reviews': [[header],[total, media]]} — usado pela rotina "
                         "diaria do Claude, que busca via Supermetrics MCP")
    args = ap.parse_args()

    api_key = os.environ.get("SUPERMETRICS_API_KEY")
    entrada = None
    if args.de_arquivo:
        with open(args.de_arquivo, encoding="utf-8") as f:
            entrada = json.load(f)
        os.environ["GBP_FONTE"] = "mcp"
        if not args.unidade:
            ap.error("--de-arquivo exige --unidade: cada arquivo traz os dados de uma loja so")
    elif not api_key:
        print("ERRO: SUPERMETRICS_API_KEY nao definido")
        return 1
    elif requests is None:
        print("ERRO: requests nao instalado. `pip install requests`")
        return 1
    api_key = api_key or ""
    team_id = os.environ.get("SUPERMETRICS_TEAM_ID", DEFAULT_TEAM_ID)

    cfg = _load_cfg()
    unidades_run = [args.unidade] if args.unidade else list(UNIDADES)

    total_atualizadas = 0
    for u in unidades_run:
        info = UNIDADES[u]
        path = os.path.join(ROOT, "data", info["prefix"], "midias_sociais.json").replace("/./", "/")
        if info["prefix"]:
            path = os.path.join(ROOT, "data", info["prefix"].rstrip("/"), "midias_sociais.json")
        else:
            path = os.path.join(ROOT, "data", "midias_sociais.json")

        node = cfg
        for k in info["cfg_path"]:
            node = node.get(k, {}) if isinstance(node, dict) else {}

        loc_id = node.get("google_business_location_id")
        loc_nome = node.get("google_business_nome")

        print(f"\n[{u}] {path}")
        if not loc_id:
            print(f"  ↳ google_business_location_id nao configurado no config.json — pulando")
            continue

        base = _load_base(path)
        if not base:
            print(f"  ↳ arquivo base nao existe — pulando")
            continue

        print(f"  location: {loc_id}")
        if entrada is not None:
            _conferir_entrada(entrada, loc_id)
            serie, reviews = _ler_entrada(entrada)
        else:
            serie = _fetch_performance(loc_id, api_key, team_id)
            reviews = _fetch_reviews(loc_id, api_key, team_id)

        if not serie and not reviews:
            print(f"  ↳ Supermetrics nao devolveu dados — arquivo preservado")
            continue

        updated, resumo = _merge(base, serie, reviews, loc_id, loc_nome)
        # `gerado_em` do topo e o carimbo da Meta: o midias_refresh.yml pula a coleta por ele.
        updated["google_business"]["atualizado_em"] = datetime.now(BRT).isoformat(timespec="seconds")

        print(f"  resumo: {resumo}")
        if args.dry_run:
            print(f"  [dry-run] nao grava")
        else:
            _write(path, updated)
            print(f"  ✓ gravado")
        total_atualizadas += 1

    print(f"\n[done] {total_atualizadas}/{len(unidades_run)} unidades atualizadas")
    # So no modo da rotina: no midias_refresh.yml um erro aqui barraria o commit da Meta.
    return 1 if entrada is not None and not total_atualizadas else 0


if __name__ == "__main__":
    sys.exit(main())
