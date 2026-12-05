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
     "ctr_link_meta", "Cliques no link divididos pelas impressões, só nos anúncios de conversa com cliente (sem branding, sem vaga, sem impulsionamento de post)."),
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


def _conversa_cliente() -> dict:
    """data/conversa_cliente.json (scripts/conversa_virou_cliente.py, so numeros)."""
    f = REPO / "data" / "conversa_cliente.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except Exception:  # noqa: BLE001
        return {}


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
        cc = (_conversa_cliente().get("lojas") or {}).get(CHAVE[l]) or {}
        if cc.get("conversas"):
            lidos["conversa-cliente"] = (cc.get("pct_viraram"), _dia(_conversa_cliente().get("lido_ate")), parcial(
                cc, f"WhatsApp da loja × vendas do Trinks: {cc.get('viraram_cliente')} de {cc.get('conversas')} conversas de anúncio"
                    f" ({cc.get('novas')} novas), {cc.get('em_aberto')} ainda no prazo de 30 dias"))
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
                "nota": "A Meta não entrega o telefone; o agente que lê o WhatsApp das lojas marca as conversas que chegaram por anúncio e o sistema cruza com as vendas do Trinks (decisão do Rodrigo, 05/12/2026)." if mid == "conversa-cliente" else "",
                "atualizacao": "Automática, 6 vezes por dia" if mid != "conversa-cliente" else "Automática, 1 vez por dia (rodada do WhatsApp no PC)",
                "atualizado_em": agora,
            })
    docs += relatorios(agora)
    return docs


def _it(nome, v, f="numero", ant=None, sentido="subir", sem=None):
    """Um quadradinho do relatorio: nome, valor, formato, periodo anterior e as
    ultimas 12 semanas (mais antiga primeiro; None = semana sem dado guardado)."""
    return {"n": nome, "v": v, "f": f, "a": ant, "s": sentido, "sem": sem}


SEMANAS = 12


class Semanas:
    """Agrupa series dia a dia em 12 blocos de 7 dias terminando em `ref`."""

    def __init__(self, ref: dt.date):
        self.ref = ref

    def _cobre(self, linhas, out):
        """Semana que comeca antes do primeiro dia guardado fica None (semana pela metade)."""
        datas = [x.get("data") for x in linhas or [] if x.get("data")]
        if not datas:
            return [None] * SEMANAS
        ini = min(datas)[:10]
        for i in range(SEMANAS):
            comeco = (self.ref - dt.timedelta(days=7 * (SEMANAS - 1 - i) + 6)).isoformat()
            if comeco < ini:
                out[i] = None
            elif out[i] is None:
                out[i] = 0
        return out

    def _k(self, dia: str):
        try:
            d = dt.date.fromisoformat((dia or "")[:10])
        except ValueError:
            return None
        k = (self.ref - d).days // 7
        return SEMANAS - 1 - k if 0 <= k < SEMANAS and d <= self.ref else None

    def somas(self, linhas, *campos, filtro=None):
        """Soma por semana; semana sem nenhuma linha fica None."""
        out = [None] * SEMANAS
        for x in linhas or []:
            if filtro and not filtro(x):
                continue
            k = self._k(x.get("data"))
            if k is None:
                continue
            out[k] = (out[k] or 0) + sum(float(x.get(c) or 0) for c in campos)
        return self._cobre(linhas, out)

    def contagem(self, linhas, filtro=None):
        out = [None] * SEMANAS
        for x in linhas or []:
            if filtro and not filtro(x):
                continue
            k = self._k(x.get("data"))
            if k is not None:
                out[k] = (out[k] or 0) + 1
        return self._cobre(linhas, out)

    def razao(self, a, b, mult=1.0, casas=2):
        return [round(x / y * mult, casas) if x is not None and y else None for x, y in zip(a, b)]

    def foto(self, linhas, campo):
        """Ultimo valor guardado ate o fim de cada semana (numeros acumulados)."""
        out = [None] * SEMANAS
        for i in range(SEMANAS):
            fim = (self.ref - dt.timedelta(days=7 * (SEMANAS - 1 - i))).isoformat()
            antes = [x for x in linhas or [] if (x.get("data") or "") <= fim and x.get(campo) is not None]
            if antes and antes[-1]["data"] > (dt.date.fromisoformat(fim) - dt.timedelta(days=7)).isoformat():
                out[i] = antes[-1][campo]
        return out


def relatorios(agora: int) -> list:
    """Um documento por loja com TODOS os indicadores do modelo do relatorio da
    agencia, capturados pelo proprio painel (Instagram, Reels, Stories, Meta Ads,
    Google). Vai para a colecao "metas" com bloco "_relatorio"."""
    out = []
    for l, arq in ARQ.items():
        d = json.loads(arq.read_text(encoding="utf-8"))
        ig, gb = d.get("instagram") or {}, d.get("google_business") or {}
        o30, oan = ig.get("organico_30d") or {}, ig.get("organico_30d_anterior") or {}
        po, st = ig.get("organico_posts_30d") or {}, ig.get("stories_30d") or {}
        to, rl = po.get("todos") or {}, po.get("reels_tot") or {}
        ma = d.get("meta_ads") or {}
        pp, pa = ((ma.get("por_periodo") or {}).get("30d") or {}), (ma.get("anterior_30d") or {})
        k, av = gb.get("kpis_30d") or {}, gb.get("avaliacoes_novas_30d") or {}
        demo = ig.get("audience_demografia") or {}
        g = lambda dct, key: dct.get(key) if dct else None  # noqa: E731
        ref = dt.date.fromisoformat(_dia(d.get("gerado_em"))) - dt.timedelta(days=1)
        W = Semanas(ref)
        ads = ma.get("serie_diaria_90d") or ma.get("serie_diaria_30d") or []
        ult = lambda lst: Semanas(min(ref, dt.date.fromisoformat(max(x["data"] for x in lst)[:10]))) if lst else W  # noqa: E731
        WA = ult(ads)
        a_g, a_i = WA.somas(ads, "gasto"), WA.somas(ads, "impressoes")
        a_l = WA.somas([x for x in ads if "link_clicks" in x], "link_clicks")
        a_c, a_r = WA.somas(ads, "conversas_msg"), WA.somas(ads, "reach")
        igd = ig.get("serie_diaria_90d") or ig.get("serie_diaria_30d") or []
        WI = ult(igd)
        ph, sh = ig.get("posts_hist") or [], ig.get("stories_hist") or []
        snap = ig.get("snap_hist") or []
        ehr = lambda x: (x.get("produto") or "").upper() == "REELS"  # noqa: E731
        p_r, p_i = W.somas(ph, "reach"), W.somas(ph, "total_interactions")
        r_v, r_n = W.somas(ph, "views", filtro=ehr), W.contagem(ph, filtro=ehr)
        nav = lambda x: x.get("navigation_lida")  # noqa: E731
        s_v, s_x = W.somas(sh, "views", filtro=nav), W.somas(sh, "navigation_exit", filtro=nav)
        gsh = gb.get("serie_hist") or gb.get("serie_diaria_30d") or []
        WG = Semanas(dt.date.fromisoformat(gb["dados_ate"][:10])) if gb.get("dados_ate") else W
        rh = gb.get("reviews_hist") or []
        rev = W.foto(rh, "total")
        rev_n = [None] + [b - a if a is not None and b is not None else None for a, b in zip(rev, rev[1:])]
        grupos = [
            {"id": "perfil", "ic": "👤", "titulo": "Instagram · perfil", "itens": [
                _it("Seguidores", ig.get("followers")),
                _it("Novos seguidores", o30.get("novos_seguidores"), ant=g(oan, "novos_seguidores")),
                _it("Visualizações orgânicas", o30.get("views"), ant=g(oan, "views")),
                _it("Alcance", o30.get("reach"), ant=g(oan, "reach")),
                _it("Visitas ao perfil", o30.get("profile_views"), ant=g(oan, "profile_views")),
                _it("Cliques no site", o30.get("website_clicks"), ant=g(oan, "website_clicks")),
            ]},
            {"id": "posts", "ic": "🖼️", "titulo": "Postagens (feed + reels)", "itens": [
                _it("Postagens", to.get("n", po.get("posts"))),
                _it("Visualizações", to.get("views")),
                _it("Alcance", to.get("reach")),
                _it("Interações", to.get("total_interactions")),
                _it("Taxa de interação", to.get("taxa_interacao_pct"), "pct"),
                _it("Curtidas", to.get("likes")),
                _it("Comentários", to.get("comments")),
                _it("Salvamentos", to.get("saved", po.get("salvos"))),
                _it("Compartilhamentos", to.get("shares", po.get("compartilhamentos"))),
                _it("Visitas ao perfil", to.get("profile_visits")),
            ]},
            {"id": "reels", "ic": "🎬", "titulo": "Reels", "itens": [
                _it("Reels", rl.get("n", po.get("reels"))),
                _it("Visualizações", rl.get("views", po.get("reels_views_total"))),
                _it("Média por reel", po.get("reels_views_media")),
                _it("Alcance", rl.get("reach")),
                _it("Curtidas", rl.get("likes")),
                _it("Comentários", rl.get("comments")),
                _it("Salvamentos", rl.get("saved")),
                _it("Compartilhamentos", rl.get("shares")),
            ]},
            {"id": "stories", "ic": "⭕", "titulo": "Stories", "parcial": None if st.get("completo") else (st.get("historico_desde") or "hoje"), "itens": [
                _it("Stories", st.get("stories")),
                _it("Visualizações", st.get("views")),
                _it("Alcance", st.get("reach")),
                _it("Retenção", st.get("retencao_pct"), "pct"),
                _it("Visitas ao perfil", st.get("cliques_perfil")),
                _it("Interações", st.get("interacoes")),
                _it("Respostas", st.get("respostas")),
                _it("Compartilhamentos", st.get("compartilhamentos")),
            ]},
            {"id": "ads", "ic": "📣", "titulo": "Meta Ads", "itens": [
                _it("Investido", pp.get("gasto"), "reais", g(pa, "gasto"), "neutro"),
                _it("Conversas iniciadas", pp.get("conversas_msg"), ant=g(pa, "conversas_msg")),
                _it("Custo por conversa", pp.get("cpa_msg"), "reais", g(pa, "cpa_msg"), "descer"),
                _it("CTR de link (todos os anúncios)", pp.get("link_ctr_pct"), "pct", g(pa, "link_ctr_pct")),
                _it("CPC de link", pp.get("cpc_link"), "reais", g(pa, "cpc_link"), "descer"),
                _it("CPC médio (todos os cliques)", pp.get("cpc"), "reais", g(pa, "cpc"), "descer"),
                _it("Cliques no link", pp.get("link_clicks"), ant=g(pa, "link_clicks")),
                _it("CPM", pp.get("cpm"), "reais", g(pa, "cpm"), "descer"),
                _it("Impressões", pp.get("impressoes"), ant=g(pa, "impressoes")),
                _it("Alcance", pp.get("reach"), ant=g(pa, "reach")),
                _it("Frequência", pp.get("frequency"), "dec", g(pa, "frequency"), "neutro"),
            ]},
            {"id": "google", "ic": "📍", "titulo": "Google Meu Negócio", "itens": [
                _it("Total de ações", k.get("actions_total")),
                _it("Visualizações", k.get("views_total")),
                _it("Na pesquisa", k.get("views_search")),
                _it("No Maps", k.get("views_maps")),
                _it("Pesquisa no computador", k.get("views_search_desktop")),
                _it("Pesquisa no celular", k.get("views_search_mobile")),
                _it("Maps no computador", k.get("views_maps_desktop")),
                _it("Maps no celular", k.get("views_maps_mobile")),
                _it("Cliques no site", k.get("actions_website")),
                _it("Ligações", k.get("actions_phone")),
                _it("Pedidos de rota", k.get("actions_directions")),
                _it("Avaliações novas", av.get("novas")),
                _it("Nota média", (gb.get("rating") or {}).get("estrelas_media"), "dec"),
            ]},
        ]
        SEM = {
            "perfil": {"Seguidores": W.foto(snap, "followers"), "Novos seguidores": WI.somas(igd, "novos_seguidores"),
                       "Visualizações orgânicas": W.foto(snap, "views_30d"), "Alcance": WI.somas(igd, "reach"),
                       "Visitas ao perfil": W.foto(snap, "profile_views_30d"), "Cliques no site": W.foto(snap, "website_clicks_30d")},
            "posts": {"Postagens": W.contagem(ph), "Visualizações": W.somas(ph, "views"), "Alcance": p_r, "Interações": p_i,
                      "Taxa de interação": W.razao(p_i, p_r, 100), "Curtidas": W.somas(ph, "likes"),
                      "Comentários": W.somas(ph, "comments"), "Salvamentos": W.somas(ph, "saved"),
                      "Compartilhamentos": W.somas(ph, "shares"), "Visitas ao perfil": W.somas(ph, "profile_visits")},
            "reels": {"Reels": r_n, "Visualizações": r_v, "Média por reel": W.razao(r_v, r_n, 1, 0),
                      "Alcance": W.somas(ph, "reach", filtro=ehr), "Curtidas": W.somas(ph, "likes", filtro=ehr),
                      "Comentários": W.somas(ph, "comments", filtro=ehr), "Salvamentos": W.somas(ph, "saved", filtro=ehr),
                      "Compartilhamentos": W.somas(ph, "shares", filtro=ehr)},
            "stories": {"Stories": W.contagem(sh), "Visualizações": W.somas(sh, "views"), "Alcance": W.somas(sh, "reach"),
                        "Retenção": [round((1 - x / v) * 100, 1) if v and x is not None else None for x, v in zip(s_x, s_v)],
                        "Visitas ao perfil": W.somas(sh, "profile_visits"), "Interações": W.somas(sh, "total_interactions"),
                        "Respostas": W.somas(sh, "replies"), "Compartilhamentos": W.somas(sh, "shares")},
            "ads": {"Investido": a_g, "Conversas iniciadas": a_c, "Custo por conversa": W.razao(a_g, a_c),
                    "CTR de link": W.razao(a_l, a_i, 100), "CPC de link": W.razao(a_g, a_l),
                    "CPM": W.razao(a_g, a_i, 1000), "Impressões": a_i, "Alcance": a_r,
                    "CPC médio (todos os cliques)": W.razao(a_g, WA.somas(ads, "cliques")), "Cliques no link": a_l},
            "google": {"Total de ações": WG.somas(gsh, "actions_total"), "Visualizações": WG.somas(gsh, "views_total"),
                       "Na pesquisa": WG.somas(gsh, "views_search"), "No Maps": WG.somas(gsh, "views_maps"),
                       "Cliques no site": WG.somas(gsh, "actions_website"), "Ligações": WG.somas(gsh, "actions_phone"),
                       "Pedidos de rota": WG.somas(gsh, "actions_directions"),
                       "Pesquisa no computador": WG.somas([x for x in gsh if "views_search_desktop" in x], "views_search_desktop"),
                       "Pesquisa no celular": WG.somas([x for x in gsh if "views_search_mobile" in x], "views_search_mobile"),
                       "Maps no computador": WG.somas([x for x in gsh if "views_maps_desktop" in x], "views_maps_desktop"),
                       "Maps no celular": WG.somas([x for x in gsh if "views_maps_mobile" in x], "views_maps_mobile"), "Avaliações novas": rev_n,
                       "Nota média": None},
        }
        for gr in grupos:
            for it in gr["itens"]:
                sm = (SEM.get(gr["id"]) or {}).get(it["n"])
                it["sem"] = [round(x, 2) if isinstance(x, float) else x for x in sm] if sm and any(x is not None for x in sm) else None
        cap = lambda x: (x.get("caption_curta") or x.get("tipo") or "")[:60]  # noqa: E731
        def dm(x):
            dd = _dia(x)
            return f"{dd[8:10]}/{dd[5:7]}" if dd[:2] == "20" else "–"

        def taxa(x):
            return round(x["total_interactions"] / x["reach"] * 100, 2) if x.get("reach") and x.get("total_interactions") is not None else None

        lp = lambda x, tit: [tit, x.get("views"), x.get("reach"), x.get("total_interactions"), taxa(x), x.get("likes"),  # noqa: E731
                              x.get("comments"), x.get("saved"), x.get("shares"), x.get("profile_visits"), dm(x.get("data")), x.get("url")]
        cp = ["Views", "Alcance", "Interações", "Taxa %", "Curtidas", "Coment.", "Salvos", "Compart.", "Visitas perfil", "Data"]
        lc = lambda c, nome: [c.get(nome), c.get("conversas_msg"), c.get("cpa_msg"), c.get("gasto"), c.get("ctr_pct"),  # noqa: E731
                              c.get("cpc") if c.get("cpc") is not None else (round(c["gasto"] / c["cliques"], 2) if c.get("cliques") else None),
                              c.get("cpm") if c.get("cpm") is not None else (round(c["gasto"] / c["impressoes"] * 1000, 2) if c.get("impressoes") else None),
                              c.get("reach"), c.get("impressoes"), c.get("frequency"), c.get("cliques"), None]
        cc = ["Conversas", "R$ por conversa", "Investido R$", "CTR %", "CPC R$", "CPM R$", "Alcance", "Impressões", "Frequência", "Cliques"]
        por_idade = {}
        for x in ma.get("demografia_30d") or []:
            f = por_idade.setdefault(x.get("faixa") or "?", {"impressoes": 0, "reach": 0, "conversas_msg": 0, "gasto": 0.0})
            for kk in f:
                f[kk] += x.get(kk) or 0
        ws = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
        dia_sem, hora = {}, {}
        for x in ph:
            try:
                wd = dt.date.fromisoformat(x["data"][:10]).weekday()
            except (KeyError, ValueError):
                continue
            dia_sem.setdefault(wd, []).append(x.get("reach") or 0)
            if x.get("hora_brt"):
                hb = int(x["hora_brt"][-2:])
                faixa = f"{hb // 3 * 3:02d}h–{hb // 3 * 3 + 3:02d}h"
                hora.setdefault(faixa, []).append(x.get("reach") or 0)
        med = lambda v: round(sum(v) / len(v)) if v else None  # noqa: E731
        listas = [
            {"titulo": "Postagens em destaque", "cols": ["Postagem"] + cp,
             "linhas": [lp(x, cap(x)) for x in po.get("top_posts") or []]},
            {"titulo": "Reels em destaque", "cols": ["Reel"] + cp,
             "linhas": [lp(x, cap(x)) for x in po.get("top_reels") or []]},
            {"titulo": "Stories em destaque", "cols": ["Story", "Views", "Alcance", "Interações", "Visitas perfil", "Respostas",
                                                       "Compart.", "Retenção %", "Avançar", "Próximo story", "Voltar", "Sair"],
             "linhas": [[f"{(x.get('tipo') or 'Story').title()} · {dm(x.get('data'))}", x.get("views"), x.get("reach"),
                         x.get("total_interactions"), x.get("profile_visits"), x.get("replies"), x.get("shares"), x.get("retencao_pct"),
                         x.get("navigation_forward"), x.get("navigation_next_story"), x.get("navigation_back"), x.get("navigation_exit"),
                         x.get("url")] for x in st.get("top") or []]},
            {"titulo": "Melhor dia para postar", "cols": ["Dia", "Alcance médio por post", "Posts"],
             "linhas": [[ws[k], med(v), len(v), None] for k, v in sorted(dia_sem.items(), key=lambda kv: -(med(kv[1]) or 0))]},
            {"titulo": "Melhor horário para postar", "cols": ["Horário", "Alcance médio por post", "Posts"],
             "linhas": [[k, med(v), len(v), None] for k, v in sorted(hora.items(), key=lambda kv: -(med(kv[1]) or 0))]},
            {"titulo": "Campanhas em destaque", "cols": ["Campanha"] + cc,
             "linhas": [lc(c, "nome") for c in sorted(ma.get("top_campanhas_30d") or [], key=lambda c: c.get("gasto") or 0, reverse=True)[:8]]},
            {"titulo": "Conjuntos de anúncios em destaque", "cols": ["Conjunto"] + cc,
             "linhas": [lc(c, "adset") for c in sorted(ma.get("ad_sets_30d") or [], key=lambda c: c.get("gasto") or 0, reverse=True)[:8]]},
            {"titulo": "Anúncios em destaque", "cols": ["Anúncio"] + cc,
             "linhas": [lc(c, "ad") for c in sorted(ma.get("anuncios_30d") or [], key=lambda c: c.get("gasto") or 0, reverse=True)[:8]]},
            {"titulo": "Anúncios: impressões e alcance por idade", "cols": ["Faixa", "Impressões", "Alcance", "Conversas", "Investido R$"],
             "linhas": [[k, v["impressoes"], v["reach"], v["conversas_msg"], round(v["gasto"], 2), None] for k, v in sorted(por_idade.items())]},
            {"titulo": "Seguidores por idade", "cols": ["Faixa", "Seguidores"],
             "linhas": [[x.get("faixa"), x.get("n"), None] for x in sorted(demo.get("age_gender") or [], key=lambda x: x.get("faixa") or "")]},
            {"titulo": "Seguidores por gênero", "cols": ["Gênero", "Seguidores"],
             "linhas": [[{"F": "Mulheres", "M": "Homens", "U": "Não informado"}.get(x.get("genero"), x.get("genero")), x.get("n"), None]
                        for x in demo.get("genero") or []]},
            {"titulo": "Cidades dos seguidores", "cols": ["Cidade", "Seguidores"],
             "linhas": [[(x.get("cidade") or "").split(",")[0], x.get("n"), None] for x in (demo.get("cidades_top10") or [])[:10]]},
        ]
        g30 = list(gb.get("serie_diaria_30d") or [])
        while g30 and not g30[-1].get("views_search"):  # dia que o Google ainda nao fechou nao e zero
            g30.pop()
        a30, g30 = ads[-30:], g30[-30:]
        i30 = igd[-30:]
        graficos = [
            {"titulo": "Meta Ads dia a dia: cliques no link e CTR", "x": [dm(x["data"]) for x in a30],
             "barras": {"n": "Cliques no link", "v": [x.get("link_clicks") for x in a30]},
             "linha": {"n": "CTR de link %", "v": [round(x["link_clicks"] / x["impressoes"] * 100, 2) if x.get("impressoes") and "link_clicks" in x else None for x in a30]}},
            {"titulo": "Meta Ads dia a dia: conversas e investimento", "x": [dm(x["data"]) for x in a30],
             "barras": {"n": "Conversas", "v": [x.get("conversas_msg") for x in a30]},
             "linha": {"n": "Investido R$", "v": [x.get("gasto") for x in a30]}},
            {"titulo": "Instagram dia a dia: alcance e novos seguidores", "x": [dm(x["data"]) for x in i30],
             "barras": {"n": "Alcance", "v": [x.get("reach") for x in i30]},
             "linha": {"n": "Novos seguidores", "v": [x.get("novos_seguidores") for x in i30]}},
            {"titulo": "Google dia a dia: visualizações (pesquisa e Maps)", "x": [dm(x["data"]) for x in g30],
             "barras": {"n": "Pesquisa", "v": [x.get("views_search") for x in g30]},
             "linha": {"n": "Maps", "v": [x.get("views_maps") for x in g30]}},
            {"titulo": "Google dia a dia: ações (site, ligações, rotas)", "x": [dm(x["data"]) for x in g30],
             "barras": {"n": "Total de ações", "v": [x.get("actions_total") for x in g30]},
             "linha": {"n": "Pedidos de rota", "v": [x.get("actions_directions") for x in g30]}},
        ]
        out.append({"id": f"{l.lower()}-relatorio", "loja": l, "bloco": "_relatorio", "ordem": 0,
                    "nome": "Relatório de mídia", "tipo": "Relatório", "estado": "aprovada",
                    "janela": "últimos 30 dias", "comparado_com": "30 dias anteriores",
                    "semanas_ate": ref.isoformat(),
                    "dados_de": _dia(d.get("gerado_em")), "grupos": grupos,
                    "listas": [x for x in listas if x["linhas"]],
                    "graficos": [x for x in graficos if any(v is not None for v in x["barras"]["v"])],
                    "fonte": "Captura automática: Meta Graph API e Google, 6 vezes por dia",
                    "atualizado_em": agora})
    return out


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
        print(f"  {x['id']}: agora {x.get('atual', '-')} · meta {x.get('meta', '-')}")


if __name__ == "__main__":
    main()
