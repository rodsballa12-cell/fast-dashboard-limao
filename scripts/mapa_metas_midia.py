#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera as metas de midia do Mapa de Campanhas (placar por loja, tudo capturado automaticamente).

Metas aprovadas pelo Rodrigo em 05/12/2026 (data/config.json > metas_marketing).
O Mapa de Campanhas (artefato) le a colecao "metas" do banco dele; os documentos
com o campo `bloco` (pago / organico / google) formam o placar por loja.

Este script so MONTA os documentos a partir do que o repositorio ja leu:
  - pago: data/<loja>/midias_sociais.json > benchmarks (consolida_midias.py)
  - google: google_business.kpis_30d
  - organico: instagram.organico_posts_30d (todos os posts de 30 dias) e
    instagram.stories_30d (stories guardados a cada leitura, refresh_midias.py)
  - avaliacoes: google_business.avaliacoes_novas_30d (refresh_google.py)
Nada vem de relatorio externo (Rodrigo, 05/12/2026). O que a API nao devolveu
fica "Falta informar" — nunca estimado.

Sem nome de cliente nem valor financeiro de faturamento (o Mapa e publico pelo link).

Uso:  python3 scripts/mapa_metas_midia.py [--saida pasta]   (um .json por meta)
Depois, quem tiver a ferramenta do banco do artefato grava cada arquivo na
colecao "metas" do Mapa (update, mesmo id).
"""
import argparse
import datetime as dt
import json
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent
BRT = dt.timezone(dt.timedelta(hours=-3))
ARQ = {"E": REPO / "data" / "midias_sociais.json", "S": REPO / "data" / "spa" / "midias_sociais.json"}
CHAVE = {"E": "escova", "S": "spa"}
FALTA = "Falta informar"

# (id, bloco, ordem, nome, unidade, formato, sentido, chave da meta, definicao)
DEF = [
    ("custo-cliente", "pago", 1, "Custo por conversa de cliente", "R$ por conversa, 30 dias, sem VAGA", "reais", "descer",
     "cpa_cliente_meta", "Gasto dos anúncios menos as campanhas de vaga, dividido pelas conversas que não são de vaga. Últimos 30 dias."),
    ("conversa-cliente", "pago", 2, "Conversa que virou cliente", "% das conversas", "pct", "subir",
     "conversa_vira_cliente_meta", "Quantas conversas viraram cliente atendida no Trinks."),
    ("ctr-link", "pago", 3, "CTR de link", "% de cliques no link", "pct", "subir",
     "ctr_link_meta", "Cliques no link dividido pelas impressões.."),
    ("cpm", "pago", 4, "CPM", "R$ por mil exibições", "reais", "descer", "cpm_meta", "Custo de mil exibições do anuncio."),
    ("frequencia", "pago", 5, "Frequência", "vezes por pessoa, 30 dias", "numero", "teto", "frequency_limite",
     "Quantas vezes, em média, a mesma pessoa viu o anúncio em 30 dias. Acima do limite o público cansa."),
    ("reel-views", "organico", 1, "Visualizações por Reel", "média por reel no mês", "numero", "subir",
     "reel_views_media_meta", "Visualizações dos reels do mês divididas pela quantidade de reels."),
    ("salvos-compart", "organico", 2, "Salvamentos + compartilhamentos", "no mês", "numero", "subir",
     "salvos_compart_mes_meta", "Soma de salvamentos e compartilhamentos dos posts do mês. Mostra conteúdo que vale guardar e mandar."),
    ("stories-cliques", "organico", 3, "Cliques no perfil vindos dos stories", "no mês", "numero", "subir",
     "stories_cliques_perfil_mes_meta", "Quantas vezes alguem saiu de um story para o perfil da loja."),
    ("stories-retencao", "organico", 4, "Retenção dos stories", "% que assiste até o fim", "pct", "subir",
     "stories_retencao_min_pct", "Quem começa um story e vai até o fim. Manter acima do piso."),
    ("google-rotas", "google", 1, "Pedidos de rota no Google", "no mês", "numero", "subir",
     "google_rotas_mes_meta", "Quantas pessoas pediram o caminho até a loja pelo Google."),
    ("google-ligacoes", "google", 2, "Ligações pelo Google", "no mês", "numero", "subir",
     "google_ligacoes_mes_meta", "Quantas pessoas ligaram para a loja direto do Google."),
    ("google-avaliacoes-novas", "google", 3, "Avaliações novas no Google", "no mês", "numero", "subir",
     "google_avaliacoes_novas_mes_meta", "Avaliações que entraram no mês. O pós-venda da recepção pode levar o link."),
]


def _dia(s):
    return (s or "")[:10] or FALTA


def montar() -> list:
    cfg = json.loads((REPO / "data" / "config.json").read_text(encoding="utf-8")).get("metas_marketing") or {}
    agora = int(dt.datetime.now(BRT).timestamp() * 1000)
    docs = []
    for l, arq in ARQ.items():
        d = json.loads(arq.read_text(encoding="utf-8"))
        b, gb = d.get("benchmarks") or {}, d.get("google_business") or {}
        k = gb.get("kpis_30d") or {}
        pp = ((d.get("meta_ads") or {}).get("por_periodo") or {}).get("30d") or {}
        dia_meta = _dia(pp.get("fim") or d.get("gerado_em"))
        lidos = {
            "custo-cliente": (b.get("cpa_cliente_atual_30d"), dia_meta, "painel: benchmarks.cpa_cliente_atual_30d"),
            "ctr-link": (b.get("ctr_link_atual_30d"), dia_meta, "painel: benchmarks.ctr_link_atual_30d"),
            "cpm": (b.get("cpm_atual_30d"), dia_meta, "painel: benchmarks.cpm_atual_30d"),
            "frequencia": (b.get("frequency_atual_30d"), dia_meta, "painel: benchmarks.frequency_atual_30d"),
            "google-rotas": (k.get("actions_directions"), _dia(gb.get("dados_ate")), "painel: google_business, 30 dias"),
            "google-ligacoes": (k.get("actions_phone"), _dia(gb.get("dados_ate")), "painel: google_business, 30 dias"),
        }
        ig = d.get("instagram") or {}
        po, st, av = ig.get("organico_posts_30d") or {}, ig.get("stories_30d") or {}, gb.get("avaliacoes_novas_30d") or {}
        dia_ig = _dia(d.get("gerado_em"))
        def parcial(x, txt):
            return txt if x.get("completo") else f"{txt} (guardando desde {_dia(x.get('historico_desde') or x.get('desde'))}, 30 dias completos em breve)"
        if po:
            lidos["reel-views"] = (po.get("reels_views_media"), dia_ig, "Instagram: média de views dos reels de 30 dias")
            lidos["salvos-compart"] = (po.get("salvos_compart"), dia_ig, "Instagram: salvamentos + compartilhamentos dos posts de 30 dias")
        if st:
            lidos["stories-cliques"] = (st.get("cliques_perfil"), dia_ig, parcial(st, "Instagram: visitas ao perfil vindas dos stories"))
            lidos["stories-retencao"] = (st.get("retencao_pct"), dia_ig, parcial(st, "Instagram: 1 - saídas ÷ visualizações dos stories"))
        if av:
            lidos["google-avaliacoes-novas"] = (av.get("novas"), _dia(gb.get("atualizado_em") or d.get("gerado_em")),
                                                parcial(av, "Google: total de avaliações hoje menos o de 30 dias atrás"))
        metas = cfg.get(CHAVE[l]) or {}
        for mid, bloco, ordem, nome, unid, fmt, sent, ch, defin in DEF:
            if mid in lidos and lidos[mid][0] is not None:
                atual, data, fonte = lidos[mid]
            else:
                atual, data, fonte = None, FALTA, (lidos[mid][2] if mid in lidos else "ainda não capturado automaticamente")
            meta = metas.get(ch)
            docs.append({
                "id": f"{l.lower()}-mk-{mid}", "loja": l, "bloco": bloco, "ordem": ordem, "nome": nome,
                "tipo": "Resultado", "unidade": unid, "formato": fmt, "sentido": sent,
                "meta": meta if meta is not None else FALTA,
                "atual": atual if atual is not None else FALTA, "atual_data": data if atual is not None else FALTA,
                "baseline": FALTA, "baseline_data": FALTA, "baseline_fonte": "",
                "prazo": "2026-12-31", "estado": "aprovada", "aprovado_em": "05/12/2026",
                "fonte": fonte, "definicao": defin,
                "nota": "A Meta não entrega o telefone de quem conversou; sem isso não dá para cruzar com o Trinks automaticamente." if mid == "conversa-cliente" else "",
                "atualizacao": "Automática, 6 vezes por dia" if mid != "conversa-cliente" else "Sem captura automática",
                "atualizado_em": agora,
            })
    return docs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--saida", default=str(REPO / "data" / "_mapa_metas"), help="pasta dos .json (um por meta)")
    a = ap.parse_args()
    out = pathlib.Path(a.saida)
    out.mkdir(parents=True, exist_ok=True)
    docs = montar()
    for x in docs:
        (out / f"{x['id']}.json").write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[mapa_metas_midia] {len(docs)} metas em {out}")
    for x in docs:
        print(f"  {x['id']}: agora {x['atual']} · meta {x['meta']}")


if __name__ == "__main__":
    main()
