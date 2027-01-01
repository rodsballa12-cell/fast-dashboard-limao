"""Consolida os payloads das unidades (Escova + SPA) num único
data/consolidado/dashboard_data.json somando numéricos leaf-por-leaf,
concatenando rankings com _unidade (escova/spa) — o frontend renderiza
o ícone certo (secador / maca de massagem) — e recalculando
percentuais/médias derivados.

Fonte:
  data/dashboard_data.json      (Escova · path atual)
  data/spa/dashboard_data.json  (SPA · mock por enquanto, real após conexão)

Saída:
  data/consolidado/dashboard_data.json
"""

import json, os, copy
from datetime import date, datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESC = os.path.join(ROOT, "data", "dashboard_data.json")
SPA = os.path.join(ROOT, "data", "spa", "dashboard_data.json")
DST_DIR = os.path.join(ROOT, "data", "consolidado")
DST = os.path.join(DST_DIR, "dashboard_data.json")

# Chaves que representam PERCENTUAIS ou MÉDIAS — não somam, recalculam ou pegam da Escova
NAO_SOMAR = {
    "pct", "pct_receita", "pct_uso", "pct_atingimento", "utilizacao_pct",
    "cobertura_pct", "delta_pct", "caixa_delta_pct", "atend_delta_pct",
    "ticket_delta_pct", "cliente_dia_delta_pct", "caixa_delta_perdia_pct",
    "atend_delta_perdia_pct", "cliente_dia_delta_perdia_pct",
    "caixa_delta_bruto_pct", "pct_recorrentes", "pareto20_pct",
    "pct_faturamento", "estrelas_media", "rating",
    "ticket_medio", "ticket_medio_serv", "ticket_medio_visita",
    "ticket_trans", "ticket_venda_trinks", "ticket_trinks", "taxa_canc",
    "ltv_medio", "freq_media_visitas", "rs_hora", "rs_hora_salao",
    "media_dia",
    # Taxas do bloco Stone — somar duas taxas da 1,286 em vez de 0,643.
    # So aparecem no consolidado quando as duas unidades tem extrato proprio.
    "taxa_pix_pct", "pix_tarifa_pct", "taxa_antecipacao_mensal_pct",
    "rendimento_estimado_pct",
    # Prazo do cartao: D+30 nas duas lojas e D+30 no total. Somado, o consolidado
    # mostrava D+60 e o dobro de dinheiro "em transito" (22/12/2026).
    "mdr_pct", "prazo_dias", "dias_medio_recebimento", "dias_medio_restante", "custo_pct",
    # Audit 29/10/2026: medias/pcts dentro de arrays agregados.
    # - ranking_prof_executor.taxa_efetiva: % comissao sobre faturamento, somar
    #   duas unidades daria 2%, nao 1%. Recalculada em recalcular_derivados.
    # - hora_media.media: media de atendimentos simultaneos por hora. Somar
    #   das duas lojas daria 3,34 no agregado quando sabado tem 2,76 e 3,90
    #   em cada; o painel usa isso pra "dias de pico" e mostrava numero
    #   impossivel. Recalculada em recalcular_derivados.
    # - ranking_prof.ticket / ranking_serv.ticket: ticket medio por prof/serv.
    #   Somar daria R$ 300 quando o certo e R$ 150 em cada unidade.
    #   Recalculada em recalcular_derivados.
    # - rentabilidade_hora.min_medio: minutos medios por atendimento. Somar
    #   duas durações nao faz sentido fisico. Peso ponderado em recalc.
    "taxa_efetiva", "media", "ticket", "min_medio",
    # Ocupacao: 12% + 5,2% virava 17% nas duas lojas (22/12/2026). Ver _ocupacao.
    "utilizacao_agregada_pct",
}


def _ocupacao(esc_kpis, spa_kpis, cadeiras_esc, cadeiras_spa):
    """Ocupacao das duas lojas = horas ocupadas / horas disponiveis (cadeiras x horas abertas)."""
    cap = ocup = 0.0
    for k, cad in ((esc_kpis, cadeiras_esc), (spa_kpis, cadeiras_spa)):
        horas, pct = (k or {}).get("horas_operacao_periodo") or 0, (k or {}).get("utilizacao_agregada_pct")
        if cad and horas and pct is None:
            return None  # loja aberta sem ocupacao lida: nao mostrar a outra como se fosse as duas
        if horas and pct is not None:
            cap += cad * horas
            ocup += cad * horas * pct / 100
    if cap:
        return round(ocup / cap * 100, 1)
    # Periodo sem hora aberta ainda (1o dia do mes/ano, antes de abrir): pesa so pelas cadeiras.
    lidos = [(cad, k["utilizacao_agregada_pct"]) for k, cad in ((esc_kpis, cadeiras_esc), (spa_kpis, cadeiras_spa))
             if k and k.get("utilizacao_agregada_pct") is not None]
    n = sum(cad for cad, _ in lidos)
    return round(sum(cad * p for cad, p in lidos) / n, 1) if n else None


def _n_cadeiras(d):
    cad = (((d.get("abas") or {}).get("mensal") or {}).get("cadeiras_utilizacao")) or {}
    return sum(x.get("n_cadeiras") or 0 for x in cad.values())

# Atraso de fonte: no total das duas lojas vale o PIOR caso, nunca a soma.
# Conselho de 06/12/2026: o extrato aparecia com 249,6 h de atraso quando
# cada loja tinha 124,8 h. Horas -> maior valor; data do ultimo extrato ->
# a mais antiga (e ela que define ate onde a conciliacao enxerga).
PIOR_CASO_MAX = {"horas_desatualizado"}
PIOR_CASO_MIN = {"ultima_data_stone", "conexao_ate", "a_receber_ate"}

# Chaves de identidade — pega da Escova (baseline)
IDENTIDADE = {
    "gerado_em", "ano", "mes", "semana", "dia", "dia_semana",
    "periodo_ini", "periodo_fim", "periodo_ini_ref", "periodo_fim_ref",
    "estabelecimento_id", "cnpj", "razao_social", "cor", "cor_bar",
    "descricao", "status", "url", "produto", "marca", "filial",
    "cidade", "data_inauguracao", "cor_accent", "emoji", "data_prefix",
    "trinks_estabelecimento_id", "plano", "cotaTotal", "totalUtilizado",
    "saldoRestante",
    # Identificadores de posicao em arrays por indice. Antes (06/10) o
    # calendario de metas no consolidado estava DESLOCADO: 'd' (dia do mes)
    # era SOMADO (1+1=2, 2+2=4, ...) porque nao estava em IDENTIDADE nem
    # NAO_SOMAR. Resultado: dia 02 mostrando valor do dia 01 do consolidado,
    # dia 04 com valor do dia 02 etc. Mesma coisa pra 'h' (hora), 'dow' etc.
    "d", "h", "dow", "nome",
    # Audit 29/10/2026: campos de identidade dentro de itens de arrays
    # agregados por chave. Quando o mesmo cliente aparece nas duas lojas,
    # merge cego somava "dias ate aniversario" (5+5=10). Agora preserva
    # (aniversario descreve o cliente, nao a loja — mesmo valor nos dois).
    "dias", "data_aniv", "data_aniversario",
    # Identificadores de slot/chave em rankings e categorias
    "k", "meio", "tipo", "prof_id",
    # Niveis de confianca (string "alta"/"media"/"baixa", mesmo em ambos)
    "confianca",
}

# dias_sem_vir e ultima_visita precisam de merge especial: um cliente que
# aparece nas duas unidades teve ultima visita A ou B — queremos a mais
# recente (menor dias_sem_vir, maior ultima_visita). Fazemos isso no
# merge dedicado a 'churn_early.top' em merge_list(), nao globalmente.

# Chaves cujos arrays PRESERVAM ordem por índice (dow, hora, meses)
ARRAY_POR_INDICE = {"por_dow", "hora_media", "hora_abs", "meses", "por_dia_mes", "dow_hist"}

# Chaves cujos itens agregam por 'nome' ou 'k' — soma numérico e marca _unidade
# ('escova' / 'spa' / 'ambas') pra o frontend renderizar o ícone certo.
# Categorias/serviços têm taxonomia compartilhada (Unhas, Escova etc.) → não
# marca unidade, só soma.
ARRAY_POR_CHAVE = {
    "categoria_native":     None,   # taxonomia compartilhada, sem _unidade
    "clientes_top":         "nome",
    "top":                  "nome",   # default; subcontextos abaixo tem chave propria
    "aniversariantes":      "cliente",
    "cross_sell":           "cliente",
    "obs_alertas":          "cliente",
    "obs_agend_alertas":    "cliente",
    # Rodrigo (06/10): meios_pagamento e upsell_pacotes nao estavam agregando no
    # consolidado — cada bandeira (Mastercard, PIX, Visa) aparecia duas vezes,
    # com os valores de cada unidade separados. Painel pegava so a 1a entrada
    # e escondia o restante do caixa.
    "meios_pagamento":      "nome",
    "upsell_pacotes":       None,   # agrupa por nome, sem _unidade
    # Audit 29/10/2026: rankings de produtos/pacotes que caiam no fallback
    # concat (a+b), duplicando itens no consolidado.
    "ranking_produtos":     "nome",
    "ranking_pacotes":      "nome",
    "upsell_produtos":      None,   # agrupa por nome, sem _unidade
}

# Alguns 'top' sao de clientes (cross_sell.top / churn_early.top) e portanto
# usam a chave 'cliente', nao 'nome'. Sem este override, o merge agrupava
# todos no mesmo bucket "?" e sobrava 1 linha no consolidado — era por isso
# que, em 03/10, cross_sell e churn apareciam com 1 so cliente.
TOP_KEY_POR_PARENT = {
    "cross_sell":   "cliente",
    "churn_early":  "cliente",
    "top_ltv":      "nome",
}
# Ordenacao especifica por caminho (lambda sobre o item). Preserva a
# priorizacao original de cada card do backend quando o merge do consolidado
# junta duas listas ja ordenadas.
SORT_POR_PATH = {
    "aniversariantes":   lambda z: (z.get("dias", 999), -(z.get("ltv") or 0)),
    "cross_sell.top":    lambda z: -(z.get("ltv") or 0),
    "churn_early.top":   lambda z: -(z.get("ltv") or 0),
    "top_ltv.top":       lambda z: -(z.get("v") or 0),
    # Audit 29/10/2026: rentabilidade_hora quebrada em dois grupos — cadeira
    # (operacional, top-15 por rs_hora) e addon (upsell, ordenado por v).
    # Sem SORT, o consolidado misturava os dois tipos e cortava arbitrariamente.
    "rentabilidade_hora": lambda z: (0 if z.get("tipo") == "cadeira" else 1,
                                     -(z.get("rs_hora") or z.get("v") or 0)),
}

# Rankings de profissionais — MESMA lógica de ARRAY_POR_CHAVE (agrega por nome
# e marca _unidade), pra prof que trabalha nas duas unidades vire UMA linha
# com ícone 'ambas' em vez de duas linhas duplicadas.
ARRAY_RANKING_PROF = {
    "ranking_prof":          "nome",
    "ranking_prof_executor": "nome",
    "ranking_serv":          "nome",
    "rentabilidade_hora":    "nome",
}


def merge(a, b, path=""):
    if a is None: return copy.deepcopy(b)
    if b is None: return copy.deepcopy(a)
    if isinstance(a, bool) or isinstance(b, bool):
        return a  # bools da escova
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a + b  # soma direta
    if isinstance(a, str): return a
    if isinstance(a, list) and isinstance(b, list):
        return merge_list(a, b, path)
    if isinstance(a, dict) and isinstance(b, dict):
        return merge_dict(a, b, path)
    return copy.deepcopy(a)


def merge_dict(a, b, path=""):
    out = {}
    for k in set(a.keys()) | set(b.keys()):
        new_path = f"{path}.{k}" if path else k
        va, vb = a.get(k), b.get(k)
        # `historico.dias` e o mapa data -> KPIs do dia e precisa SOMAR as
        # duas lojas. "dias" esta em IDENTIDADE por causa dos aniversarios
        # (29/10/2026) e, por tabela, o historico diario inteiro do
        # consolidado virava copia da Escova: o Conselho comparava o dia
        # com metade do faturamento (auditoria de 02/12/2026).
        if new_path == "historico.dias":
            out[k] = merge(va, vb, new_path)
            continue
        if k in PIOR_CASO_MAX or k in PIOR_CASO_MIN:
            vals = [v for v in (va, vb) if v is not None]
            out[k] = (max(vals) if k in PIOR_CASO_MAX else min(vals)) if vals else None
            continue
        if k in IDENTIDADE:
            out[k] = copy.deepcopy(va if va is not None else vb)
        elif k in NAO_SOMAR:
            # % e médias: recalcula quando possível depois. Por enquanto, escova.
            out[k] = copy.deepcopy(va if va is not None else vb)
        else:
            out[k] = merge(va, vb, new_path)
    return out


def merge_list(a, b, path=""):
    key = path.split(".")[-1]
    parts = path.split(".")
    parent = parts[-2] if len(parts) >= 2 else ""
    # SEGMENTAÇÕES (seg_canal/seg_bairro/seg_genero) · top por nome
    # Rodrigo (03/10): no consolidado, cada linha mostra uma barra empilhada
    # entre Escova (amarelo) e SPA (teal). Pra isso, carregamos no item do
    # consolidado as receitas separadas por unidade além do total somado.
    # pct_receita é recalculado em recalcular_derivados() porque o cálculo
    # depende do total consolidado da base (não da soma dos tops).
    if key == "top" and parent in ("seg_canal", "seg_bairro", "seg_genero"):
        idx = {}
        for src_unit, items in (("escova", a or []), ("spa", b or [])):
            for x in items:
                k = (x.get("nome") or "?")
                if k not in idx:
                    idx[k] = {
                        "nome": x.get("nome"),
                        "n_clientes": 0,
                        "receita": 0.0,
                        "receita_escova": 0.0,
                        "receita_spa": 0.0,
                        "n_escova": 0,
                        "n_spa": 0,
                    }
                r = float(x.get("receita") or 0)
                n = int(x.get("n_clientes") or 0)
                idx[k]["n_clientes"] += n
                idx[k]["receita"] += r
                if src_unit == "escova":
                    idx[k]["receita_escova"] += r
                    idx[k]["n_escova"] += n
                else:
                    idx[k]["receita_spa"] += r
                    idx[k]["n_spa"] += n
        for v in idx.values():
            v["receita"] = round(v["receita"], 2)
            v["receita_escova"] = round(v["receita_escova"], 2)
            v["receita_spa"] = round(v["receita_spa"], 2)
            if v["n_clientes"] > 0:
                v["ticket_medio_cliente"] = round(v["receita"] / v["n_clientes"], 2)
            v["_unidade"] = ("ambas" if v["n_escova"] > 0 and v["n_spa"] > 0
                             else ("escova" if v["n_escova"] > 0 else "spa"))
        return sorted(idx.values(), key=lambda z: -(z.get("receita") or 0))
    # por_dia_mes: mesclar por 'd' (dia do mes), nao por indice. Cada unidade
    # emite apenas os dias que TIVERAM transacao (github_refresh.py:954), entao
    # os dois arrays podem ter tamanhos diferentes se uma loja fechou um dia que
    # a outra operou. Antes caia no fallback `a + b` (concat), e o heatmap do
    # Calendario de Metas sobrescrevia Escova pelo SPA — ficava mostrando so o
    # SPA no consolidado. 29/10/2026. Fix: merge por 'd' somando n e v.
    if key == "por_dia_mes":
        idx = {}
        for x in (a or []) + (b or []):
            if not isinstance(x, dict): continue
            d_key = x.get("d")
            if d_key is None: continue
            if d_key not in idx:
                idx[d_key] = {"d": d_key, "n": 0, "v": 0.0}
                # preserva outros campos de identidade (dow, nome, etc.)
                for k2 in x:
                    if k2 not in ("d", "n", "v"):
                        idx[d_key][k2] = x[k2]
            idx[d_key]["n"] += int(x.get("n") or 0)
            idx[d_key]["v"] += float(x.get("v") or 0)
        for v in idx.values():
            v["v"] = round(v["v"], 2)
        return sorted(idx.values(), key=lambda z: z["d"])
    # Arrays por índice (dow, hora, etc.) — soma item-a-item se mesmo tamanho
    if key in ARRAY_POR_INDICE and len(a) == len(b):
        return [merge(x, y, path) for x, y in zip(a, b)]
    # Rankings de prof e agregações por chave (clientes/aniv/cross-sell/…):
    # agrega por nome e anota _unidade: 'escova' | 'spa' | 'ambas'.
    if key in ARRAY_RANKING_PROF or key in ARRAY_POR_CHAVE:
        # Para 'top' aninhado em cross_sell/churn_early/top_ltv, respeita o
        # pai pra escolher a chave de agregacao (cliente vs nome). Antes
        # (03/10) o merge usava 'nome' sempre em 'top' — mas cross_sell.top
        # e churn_early.top tem 'cliente', e todos caiam em k='?'.
        if key == "top" and parent in TOP_KEY_POR_PARENT:
            kname = TOP_KEY_POR_PARENT[parent]
        else:
            kname = (ARRAY_RANKING_PROF.get(key) or ARRAY_POR_CHAVE.get(key))
        if kname is None:
            # taxonomia compartilhada (categoria_native) — soma por nome +
            # guarda v_escova / v_spa pra o frontend pintar barras empilhadas
            # Esc (amarelo) × SPA (teal). Rodrigo (03/10): "aplique em todas
            # as barras".
            idx = {}
            for src_unit, items in (("escova", a or []), ("spa", b or [])):
                for x in items:
                    k = x.get("nome") or "?"
                    if k not in idx:
                        base = copy.deepcopy(x)
                        base["v"] = 0.0
                        base["n"] = 0
                        base["v_escova"] = 0.0
                        base["v_spa"] = 0.0
                        base["n_escova"] = 0
                        base["n_spa"] = 0
                        idx[k] = base
                    v = float(x.get("v") or 0)
                    n = int(x.get("n") or 0)
                    idx[k]["v"] += v
                    idx[k]["n"] += n
                    if src_unit == "escova":
                        idx[k]["v_escova"] += v
                        idx[k]["n_escova"] += n
                    else:
                        idx[k]["v_spa"] += v
                        idx[k]["n_spa"] += n
            for v in idx.values():
                v["v"] = round(v["v"], 2)
                v["v_escova"] = round(v["v_escova"], 2)
                v["v_spa"] = round(v["v_spa"], 2)
                # pct_receita precisa recalcular — merge cego preservou da Escova
                # (sera refeito em recalcular_derivados sobre o total consolidado)
            return sorted(idx.values(), key=lambda z: -(z.get("v") or 0))
        idx = {}
        origens = {}
        for x in a:
            k = x.get(kname) or "?"
            idx[k] = copy.deepcopy(x); origens[k] = ["escova"]
        for x in b:
            k = x.get(kname) or "?"
            if k in idx:
                idx[k] = merge(idx[k], x, path); origens[k].append("spa")
            else:
                idx[k] = copy.deepcopy(x); origens[k] = ["spa"]
        for k, v in idx.items():
            origs = origens[k]
            v["_unidade"] = "ambas" if len(origs) == 2 else origs[0]
        # Priorizacao por path respeita o criterio original do card. Fallback
        # para o antigo (v -> ltv) em paths nao mapeados.
        # Testamos tanto o caminho completo quanto parent+key, porque path
        # cresce com abas.anual.* e etc.
        sort_fn = None
        for sp, fn in SORT_POR_PATH.items():
            if path.endswith("." + sp) or path == sp or path.endswith(sp):
                sort_fn = fn; break
        if sort_fn is None and key in SORT_POR_PATH:
            sort_fn = SORT_POR_PATH[key]
        if sort_fn is None:
            sort_fn = lambda z: -(z.get("v") or z.get("ltv") or 0)
        resultado = sorted(idx.values(), key=sort_fn)
        # Cards de clientes do painel (top_ltv/cross_sell/churn_early) sempre
        # mostram top-50. Sem corte, o consolidado vinha com ate 100 itens
        # (50 Escova + 50 SPA deduplicados) — Rodrigo ve lista inchada e o
        # frontend corta na renderizacao, mas o payload fica desnecessariamente
        # grande. Mantem o corte em paridade com Escova/SPA individualmente.
        if parent in TOP_KEY_POR_PARENT and key == "top":
            resultado = resultado[:50]
        return resultado
    # Categorias top-level (pacotes/servicos/produtos) — merge por índice se dict com 'k'
    if len(a) == len(b) and all(isinstance(x, dict) for x in a) and all(isinstance(y, dict) for y in b):
        # tenta match por 'k' ou 'nome'
        keys_a = [x.get("k") or x.get("nome") for x in a]
        keys_b = [y.get("k") or y.get("nome") for y in b]
        if keys_a == keys_b:
            return [merge(x, y, path) for x, y in zip(a, b)]
    # Fallback: concat
    return a + b


def _derivados_trinks(k):
    """Taxa de cancelamento e ticket "do relatorio do Trinks" refeitos sobre a soma.

    08/12/2026 (Memoria, 4 noites seguidas): no consolidado o cancelamento do mes
    aparecia 9,2% = 2,1% da Escova + 7,1% do Spa (taxa_canc nao estava em
    NAO_SOMAR, entao somava), quando o certo eram 8 cancelados em 250
    atendimentos = 3,2%. E ticket_trinks, que o Placar do negocio le primeiro,
    ficava com o valor da Escova (R$ 141,17) em vez do das duas lojas (R$ 159,90).
    """
    if not isinstance(k, dict):
        return
    atend_total = k.get("atend_total") or 0
    if atend_total > 0 and k.get("atend_canc") is not None:
        k["taxa_canc"] = round((k.get("atend_canc") or 0) / atend_total * 100, 1)
    n = k.get("atend_com_pagto") or k.get("n_trans_com_pagto") or 0
    fat = k.get("faturamento_trinks")
    if fat is None:
        fat = k.get("total_recebido_trinks")
    if n > 0 and fat is not None:
        k["ticket_trinks"] = round(fat / n, 2)


def recalcular_derivados(d):
    """Após somar, alguns campos derivados precisam ser recalculados."""
    for aba_nome in ("anual", "mensal", "semanal", "diario"):
        aba = d.get("abas", {}).get(aba_nome)
        if not aba: continue
        k = aba.get("kpis") or {}
        caixa = k.get("caixa") or 0
        atend = k.get("atend_fin") or 0
        cliente_dia = k.get("cliente_dia") or 0
        n_trans = k.get("n_trans") or 0
        n_trans_pagto = k.get("n_trans_com_pagto") or n_trans
        total_recebido = k.get("total_recebido_trinks") or 0
        # TICKET MEDIO OFICIAL (bate com Trinks):
        #   total_recebido_trinks / n_trans_com_pagto
        # Formula validada no screenshot do Rodrigo em 27/10/2026.
        if n_trans_pagto > 0:
            k["ticket_medio"] = round(total_recebido / n_trans_pagto, 2)
            k["ticket_venda_trinks"] = round(total_recebido / n_trans_pagto, 2)
        if n_trans > 0:
            k["ticket_trans"] = round(caixa / n_trans, 2)
        if cliente_dia > 0:
            k["ticket_medio_interno"] = round(caixa / cliente_dia, 2)
        _derivados_trinks(k)
        # categorias.pct
        cat = aba.get("categorias") or {}
        for tipo, v in cat.items():
            if isinstance(v, dict) and caixa > 0:
                v["pct"] = round((v.get("v") or 0) / caixa * 100, 1)
        # categoria_native: recalcular pct_receita sobre o caixa consolidado
        # (merge cego preservava o pct da Escova — somava mas o percentual
        # ficava subavaliado no consolidado).
        cnat = aba.get("categoria_native") or []
        if cnat and caixa > 0:
            for c in cnat:
                if isinstance(c, dict):
                    c["pct_receita"] = round((c.get("v") or 0) / caixa * 100, 1)
        # Audit 29/10/2026: rankings de prof/serv/produto/pacote herdavam
        # ticket_medio/ticket/taxa_efetiva da Escova (via NAO_SOMAR), mesmo
        # quando o ranking agregava Escova+SPA. Agora recalcula sobre v/n
        # consolidados.
        for ranking_key in ("ranking_prof", "ranking_prof_executor",
                            "ranking_serv", "ranking_produtos",
                            "ranking_pacotes"):
            lst = aba.get(ranking_key) or []
            for item in lst:
                if not isinstance(item, dict): continue
                v = item.get("v") or 0
                n = item.get("n") or 0
                if n > 0:
                    # ticket_medio e ticket (nome varia por ranking)
                    if "ticket_medio" in item or ranking_key in ("ranking_prof", "ranking_serv", "ranking_prof_executor"):
                        item["ticket_medio"] = round(v / n, 2)
                    if "ticket" in item:
                        item["ticket"] = round(v / n, 2)
                # taxa_efetiva = comissao / v no ranking_prof_executor
                if ranking_key == "ranking_prof_executor" and v > 0:
                    com = item.get("comissao") or item.get("comissao_v") or 0
                    if com:
                        item["taxa_efetiva"] = round(com / v, 4)
                # pct_faturamento sobre o caixa consolidado
                if caixa > 0 and "pct_faturamento" in item:
                    item["pct_faturamento"] = round(v / caixa * 100, 1)
        # rentabilidade_hora: rs_hora, ticket, min_medio recalc
        rh = aba.get("rentabilidade_hora") or []
        for item in rh:
            if not isinstance(item, dict): continue
            v = item.get("v") or 0
            n = item.get("n") or 0
            min_medio = item.get("min_medio") or 0
            if n > 0 and min_medio > 0:
                # rs_hora = v / horas = v / (n * min_medio / 60)
                horas = n * min_medio / 60
                if horas > 0:
                    item["rs_hora"] = round(v / horas, 2)
            if n > 0:
                item["ticket"] = round(v / n, 2)
            if caixa > 0 and "pct_faturamento" in item:
                item["pct_faturamento"] = round(v / caixa * 100, 1)
        # Corta rentabilidade_hora pra cadeira:30 + addons no consolidado.
        # Cada unidade individual gera top-15 por rs_hora; o consolidado
        # pode ter ate 30 cadeiras distintas (15 so da Escova + 15 so do
        # SPA + sobreposicoes). Audit (31/10) achou 5 servicos sumindo no
        # mensal por conta do corte em 15 — elevar pra 30 preserva todos
        # os servicos que apareciam em qualquer uma das lojas.
        if rh:
            cad = [x for x in rh if x.get("tipo") == "cadeira"][:30]
            add = [x for x in rh if x.get("tipo") != "cadeira"]
            aba["rentabilidade_hora"] = cad + add
        # hora_media.media: media de atendimentos simultaneos por hora.
        # Somar duas lojas inflava; agora recalcula sobre n_total e dias_op.
        hm = aba.get("hora_media") or []
        dias_op = k.get("dias_op") or 1
        for item in hm:
            if not isinstance(item, dict): continue
            n_total = item.get("n_total") or 0
            if dias_op > 0 and n_total > 0:
                item["media"] = round(n_total / dias_op, 2)
        # meios_pagamento: pct precisa ser recalculado sobre o total consolidado
        # porque veio da Escova. Ordena por valor descendente.
        meios = aba.get("meios_pagamento") or []
        if meios:
            total_meios = sum((m.get("v") or 0) for m in meios if isinstance(m, dict))
            if total_meios > 0:
                for m in meios:
                    if isinstance(m, dict):
                        m["pct"] = round((m.get("v") or 0) / total_meios * 100, 1)
            # reordena por v desc (merge pode ter deixado fora de ordem)
            meios.sort(key=lambda m: -(m.get("v") or 0))
        # segmentações: pct_receita, cobertura_pct, sem_dado — merge cego do
        # NAO_SOMAR preservava os valores da Escova; aqui recalculamos sobre a
        # base consolidada. "Está somando os percentuais" (Rodrigo, 03/10): a
        # soma dos pct_receita do top passava a cobertura por causa disso.
        for seg_key in ("seg_canal", "seg_bairro", "seg_genero"):
            seg = aba.get(seg_key)
            if not isinstance(seg, dict): continue
            top = seg.get("top") or []
            sem = seg.get("sem_dado") or {}
            soma_top_r = sum((t.get("receita") or 0) for t in top)
            sem_r = sem.get("receita") or 0
            total_r = soma_top_r + sem_r
            if total_r > 0:
                for t in top:
                    t["pct_receita"] = round((t.get("receita") or 0) / total_r * 100, 1)
                seg["cobertura_pct"] = round(soma_top_r / total_r * 100, 1)
            # n absolutos de sem_dado também somam dos dois (merge cego ignorou)
            # e cobertura por N: n_com_canal / n_total
            soma_top_n = sum((t.get("n_clientes") or 0) for t in top)
            sem_n = sem.get("n") or 0
            total_n = soma_top_n + sem_n
            if total_n > 0 and total_r > 0:
                # usa receita como medida principal (padrão original); n fica informativo
                pass


# ---------------------------------------------------------------------------
# CORREÇÃO DE METAS, DIAS E TICKET DO CONSOLIDADO
#
# A soma cega folha-a-folha (merge) produzia, em 30/09/2026:
#   · "36 dias de 36" (30 do Escova + 6 do Spa) e meta de R$ 80.000 — a meta de
#     um mês CHEIO do Spa, que abriu há 6 dias;
#   · "128,7% do ritmo" e "atrasado em R$ 21 mil" na mesma tela;
#   · ticket alvo de R$ 750 por visita (meta inflada ÷ visitas projetadas com
#     dias dobrados);
#   · sazonalidade somada: peso por dia da semana passando de 100%, n de
#     sábados = 8, horas por dia = 24.
# Dia, semana e mês têm UM calendário; a meta do Spa só conta a partir da
# abertura; projeção = realizado + ritmo somado × dias que faltam.
# ---------------------------------------------------------------------------

def _d(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


def _inicio_spa(spa):
    """Desde quando a meta do Spa conta.

    Rodrigo, 28/09/2026: "20k para o mês de setembro, não rateado". A meta do
    Spa vale CHEIA no mês da abertura — o mesmo critério do Financeiro e do
    painel do próprio Spa. (Em 30/09 eu tinha ratado por conta própria; isso
    deixava o Painel em R$ 63,9 mil e o Financeiro em R$ 80 mil para o mesmo mês.)
    Para voltar a ratear, devolva a data de inauguração aqui.
    """
    return date(2000, 1, 1)


def _inauguracao_spa(spa):
    return _d((spa.get("unidade_config") or {}).get("data_inauguracao") or "2026-09-25")


def _janela(aba, hoje):
    """(ini, fim) da aba mensal/semanal/diaria no calendário comum."""
    if aba == "diario":
        return hoje, hoje
    if aba == "semanal":
        ini = hoje - timedelta(days=hoje.weekday())
        return ini, ini + timedelta(days=6)
    if aba == "mensal":
        ini = hoje.replace(day=1)
        prox = (ini.replace(day=28) + timedelta(days=4)).replace(day=1)
        return ini, prox - timedelta(days=1)
    return None, None


def _meta_spa_efetiva(spa, aba, hoje, inicio):
    """(meta_total, meta_ate_hoje) do Spa na janela, contando só depois da abertura."""
    mp = (spa.get("sazonalidade") or {}).get("meta_por_data") or {}
    ini, fim = _janela(aba, hoje)
    if ini is None:  # anual: o Spa já conta a partir da abertura
        m = (spa.get("abas", {}).get("anual", {}).get("meta") or {})
        return m.get("meta") or 0, m.get("meta_ate_hoje") or 0
    tot = ate = 0.0
    for ds, v in mp.items():
        dd = _d(ds)
        if ini <= dd <= fim and dd >= inicio:
            tot += v
            # HOJE CONTA. A regua antiga da Escova excluia o dia corrente do
            # lado da meta e o incluia no lado do caixa — quatro dias de
            # dinheiro divididos pela meta de tres. Corrigido no
            # github_refresh em 08/10/2026; aqui ficou a ultima copia do erro,
            # alimentando a coluna do Spa no cartao lado-a-lado (projetava
            # R$ 5.400 quando a conta certa dava R$ 4.274).
            if dd <= hoje:
                ate += v
    # janela toda coberta: usa a meta da própria unidade, sem a poeira de arredondar dia a dia
    if inicio <= ini:
        tot = (spa.get("abas", {}).get(aba, {}).get("meta") or {}).get("meta") or tot
    return round(tot, 2), round(ate, 2)


def _ticket_meta(k, meta, dias_rest, ritmo_vis):
    """Mesma regra do refresh (_inject_ticket_meta), sobre o total consolidado.
    Base = n_trans_com_pagto (bate com denominador do ticket_medio Trinks)."""
    v_atual = k.get("n_trans_com_pagto") or k.get("n_trans") or 0
    visitas_proj = round(v_atual + ritmo_vis * dias_rest)
    realizado = meta.get("realizado") or 0
    falta_caixa = (meta.get("meta") or 0) - realizado
    visitas_rest = max(visitas_proj - v_atual, 0)
    ticket_atual = k.get("ticket_medio") or 0
    ticket_alvo_total = (meta.get("meta") or 0) / visitas_proj if visitas_proj > 0 else 0
    if v_atual == 0 and dias_rest == 0:
        status, alvo_rest = "fechado", 0
    elif visitas_rest == 0:
        status = "encerrado_batido" if falta_caixa <= 0 else "encerrado_deficit"
        alvo_rest = 0
    else:
        status = "em_curso"
        alvo_rest = max(falta_caixa, 0) / visitas_rest
    gap = max(alvo_rest - ticket_atual, 0)
    k["ticket_meta"] = round(alvo_rest, 2)
    k["ticket_meta_periodo"] = round(ticket_alvo_total, 2)
    k["ticket_atingimento_pct"] = round(ticket_atual / max(alvo_rest, 1) * 100, 1) if alvo_rest > 0 else (100.0 if status == "encerrado_batido" else 0.0)
    k["ticket_gap_por_atend"] = round(gap, 2)
    k["visitas_projetadas"] = visitas_proj
    k["visitas_restantes"] = visitas_rest
    k["ticket_meta_status"] = status
    k["ticket_meta_deficit_caixa"] = round(max(falta_caixa, 0), 2)
    k["ticket_meta_supera_caixa"] = round(max(-falta_caixa, 0), 2)


def corrigir_historico_consolidado(c, esc, spa):
    """Reaplica NAO_SOMAR + recalc em cada entrada de historico.dias e
    historico.semanas do consolidado. Sem isto, o merge cego carrega
    dias_op=2 (soma 1+1), ticket_medio herdado da Escova, ticket_trans
    e rs_hora_salao somados. Resultado: paineis de serie historica do
    consolidado mentem ticket medio e produtividade por hora.

    A regra e identica a corrigir_consolidado() para abas.*.kpis — so
    aplicada tambem aqui, por entrada de dia/semana.
    """
    cad_e, cad_s = _n_cadeiras(esc), _n_cadeiras(spa)

    def _recalc(k, kpis_esc, kpis_spa):
        if not isinstance(k, dict):
            return
        k["utilizacao_agregada_pct"] = _ocupacao(kpis_esc, kpis_spa, cad_e, cad_s)
        # dias_op = calendario comum, nao soma dos dois calendarios.
        de = (kpis_esc or {}).get("dias_op") or 0
        ds = (kpis_spa or {}).get("dias_op") or 0
        if de or ds:
            k["dias_op"] = max(de, ds)
        caixa = k.get("caixa") or 0
        cliente_dia = k.get("cliente_dia") or 0
        n_trans = k.get("n_trans") or 0
        n_trans_pagto = k.get("n_trans_com_pagto") or n_trans
        total_recebido = k.get("total_recebido_trinks") or 0
        horas = k.get("horas_operacao_periodo") or 0
        atend_total = k.get("atend_total") or 0
        atend_canc = k.get("atend_canc") or 0
        # TICKET MEDIO OFICIAL: total_recebido_trinks / n_trans_com_pagto
        if n_trans_pagto > 0:
            k["ticket_medio"] = round(total_recebido / n_trans_pagto, 2)
            k["ticket_venda_trinks"] = round(total_recebido / n_trans_pagto, 2)
        if n_trans > 0:
            k["ticket_trans"] = round(caixa / n_trans, 2)
        if cliente_dia > 0:
            k["ticket_medio_interno"] = round(caixa / cliente_dia, 2)
        if horas > 0:
            k["rs_hora_salao"] = round(caixa / horas, 2)
        if atend_total > 0:
            k["taxa_canc"] = round(atend_canc / atend_total * 100, 1)
        _derivados_trinks(k)

    cons_hist = c.get("historico") or {}
    esc_hist = esc.get("historico") or {}
    spa_hist = spa.get("historico") or {}

    cons_dias = cons_hist.get("dias") or {}
    esc_dias = esc_hist.get("dias") or {}
    spa_dias = spa_hist.get("dias") or {}
    for data, bloco in cons_dias.items():
        ek = (esc_dias.get(data) or {}).get("kpis") or {}
        sk = (spa_dias.get(data) or {}).get("kpis") or {}
        _recalc(bloco.get("kpis"), ek, sk)

    cons_sem = cons_hist.get("semanas") or {}
    esc_sem = esc_hist.get("semanas") or {}
    spa_sem = spa_hist.get("semanas") or {}
    for semana, bloco in cons_sem.items():
        ek = (esc_sem.get(semana) or {}).get("kpis") or {}
        sk = (spa_sem.get(semana) or {}).get("kpis") or {}
        _recalc(bloco.get("kpis"), ek, sk)


def corrigir_meses_consolidado(c, esc, spa):
    """Reaplica a regra em abas.anual.meses[YYYY-MM] do consolidado.

    O merge cego erra tres coisas por mes, e nenhuma delas grita:
      · ticket_medio esta em NAO_SOMAR, entao o consolidado herdava o
        valor da ESCOVA — o ticket do Spa, que e varias vezes maior,
        sumia da conta;
      · dias_op somava os dois calendarios (31 + 31 = 62 dias de outubro);
      · taxa_canc somava duas porcentagens.

    A meta, o faturamento, os atendimentos, os clientes e os pacotes somam
    de verdade — esses o merge acerta. Aqui so refazemos os derivados.

    Mesma regra de corrigir_historico_consolidado(), por mes.
    """
    def _meses(d):
        return (((d.get("abas") or {}).get("anual") or {}).get("meses")) or {}

    cons, c_esc, c_spa = _meses(c), _meses(esc), _meses(spa)
    for ym, m in cons.items():
        if not isinstance(m, dict):
            continue
        me, ms = c_esc.get(ym) or {}, c_spa.get(ym) or {}
        # dias_op = calendario comum, nao soma dos dois calendarios
        de, ds = me.get("dias_op") or 0, ms.get("dias_op") or 0
        if de or ds:
            m["dias_op"] = max(de, ds)
        # TICKET MEDIO OFICIAL do mes: total_recebido / tx com pagamento
        n_pagto = m.get("n_trans_com_pagto") or m.get("n_trans") or 0
        recebido = m.get("total_recebido_trinks") or 0
        if n_pagto > 0 and recebido:
            m["ticket_medio"] = round(recebido / n_pagto, 2)
        # ticket na regra do relatorio do Trinks (01/12/2026)
        if (m.get("atend_com_pagto") or 0) > 0 and m.get("faturamento_trinks") is not None:
            m["ticket_trinks"] = round(m["faturamento_trinks"] / m["atend_com_pagto"], 2)
        n_trans = m.get("n_trans") or 0
        if n_trans > 0:
            m["ticket_trans"] = round((m.get("caixa") or 0) / n_trans, 2)
        # taxa_canc: media ponderada pelos atendimentos de cada unidade
        te, ts = me.get("taxa_canc"), ms.get("taxa_canc")
        ae, as_ = me.get("atend_fin") or 0, ms.get("atend_fin") or 0
        if te is not None and ts is not None and (ae + as_) > 0:
            m["taxa_canc"] = round((te * ae + ts * as_) / (ae + as_), 1)
        elif te is not None and not ms:
            m["taxa_canc"] = te
        # meta_origem e string: o merge pegou a da Escova. No consolidado a
        # meta e soma das duas, entao a procedencia e das duas.
        oe, os_ = me.get("meta_origem"), ms.get("meta_origem")
        if oe or os_:
            m["meta_origem"] = "escova:%s + spa:%s" % (oe or "sem meta", os_ or "sem meta")
        # clientes_novos/recorrentes podem vir None de uma unidade (regra da
        # casa: campo que nao foi lido nao vira zero). Se qualquer lado
        # faltou, o consolidado tambem nao sabe.
        for campo in ("clientes_novos", "clientes_recorrentes"):
            if me.get(campo) is None or (ms and ms.get(campo) is None):
                m[campo] = None


def corrigir_consolidado(c, esc, spa):
    hoje = _d(esc.get("hoje") or date.today().isoformat())
    inicio = _inicio_spa(spa)
    esc_saz, spa_saz = esc.get("sazonalidade") or {}, spa.get("sazonalidade") or {}

    # -- sazonalidade: hora (dia da semana × hora) ainda e a do Escova (SPA so
    #    tem 21 dias). Mas peso_dow do consolidado passa a ser PONDERADO pela
    #    receita anual de cada unidade, nao mais copia da Escova. Antes, o
    #    consolidado dizia Sabado 36,3% (puro Escova); SPA tem Sab 33,4%.
    saz = copy.deepcopy(esc_saz)
    esc_pw = esc_saz.get("peso_dow") or {}
    spa_pw = spa_saz.get("peso_dow") or {}
    # receita desde a abertura, a mesma base do peso_dow (em janeiro a do ano e de poucos dias)
    rec_esc, rec_spa = (sum(m.get("caixa") or 0 for m in (((d.get("abas") or {}).get("anual") or {}).get("meses") or {}).values())
                        for d in (esc, spa))
    tot_rec = rec_esc + rec_spa
    if tot_rec > 0 and spa_pw:
        peso_pond = {}
        for n in set(esc_pw.keys()) | set(spa_pw.keys()):
            pe, ps = (esc_pw.get(n) or 0), (spa_pw.get(n) or 0)
            peso_pond[n] = round((pe * rec_esc + ps * rec_spa) / tot_rec, 2)
        saz["peso_dow"] = peso_pond
        saz["_peso_dow_origem"] = (
            f"ponderado por receita desde a abertura: Escova R$ {rec_esc:,.0f} ({rec_esc/tot_rec*100:.1f}%) + "
            f"SPA R$ {rec_spa:,.0f} ({rec_spa/tot_rec*100:.1f}%). Antes era copia da Escova."
        )
    mp = {}
    mp_esc, mp_spa = esc_saz.get("meta_por_data") or {}, spa_saz.get("meta_por_data") or {}
    # uniao dos dias: 08/12 a Escova fechou e a meta do Spa sumia do total
    for ds in sorted(set(mp_esc) | {x for x in mp_spa if _d(x) >= inicio}):
        mp[ds] = round((mp_esc.get(ds) or 0) + ((mp_spa.get(ds) or 0) if _d(ds) >= inicio else 0), 2)
    saz["meta_por_data"] = mp
    soma, cont = {}, {}
    nomes = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    for ds, v in mp.items():
        n = nomes[_d(ds).weekday()]
        soma[n] = soma.get(n, 0) + v
        cont[n] = cont.get(n, 0) + 1
    saz["meta_dia_por_dow"] = {n: round(soma[n] / cont[n], 2) for n in soma}
    saz["_nota_consolidado"] = ("Forma horária (hora × dia) = Escova (tem histórico). peso_dow = ponderado por "
                                "receita anual das duas lojas. Meta diária = Escova + Spa, a do Spa cheia no mês "
                                "(sem ratear, decisão de 28/09/2026).")
    c["sazonalidade"] = saz
    c["dias_atipicos"] = copy.deepcopy(esc.get("dias_atipicos") or {})
    c["dias_op_mes"] = esc.get("dias_op_mes")

    # -- metas, projeção e ticket por aba
    for aba in ("diario", "semanal", "mensal", "anual"):
        ca, ea, sa = (x.get("abas", {}).get(aba) or {} for x in (c, esc, spa))
        if not ca:
            continue
        em, sm = ea.get("meta") or {}, sa.get("meta") or {}
        ek, sk, ck = ea.get("kpis") or {}, sa.get("kpis") or {}, ca.get("kpis") or {}
        if not em:
            continue
        spa_tot, spa_ate = _meta_spa_efetiva(spa, aba, hoje, inicio)
        meta_tot = round((em.get("meta") or 0) + spa_tot, 2)
        # meta_ate_hoje: usa SOMA das meta_ate_hoje individuais (cada
        # unidade ja aplicou peso DOW no seu calc_meta). _meta_spa_efetiva
        # soma dia-a-dia de meta_por_data mas ignora hoje em curso, o que
        # subavaliava o consolidado quando o SPA abriu no meio do periodo.
        # Rodrigo (06/10): 'faltam as metas do spa no consolidado' —
        # semanal consolidado dizia 1584 (so Escova) quando o SPA tinha 1281.
        meta_ate_sm_pref = sm.get("meta_ate_hoje") if sm.get("meta_ate_hoje") is not None else spa_ate
        meta_ate = round((em.get("meta_ate_hoje") or 0) + (meta_ate_sm_pref or 0), 2)
        real = ck.get("caixa") or 0
        rest = em.get("dias_restantes") or 0
        dias_real = max(em.get("dias_realizados") or 0, sm.get("dias_realizados") or 0)
        ritmo = real / dias_real if dias_real else 0.0  # mesma conta de "por dia aberto"
        # Projecao consolidada = SOMA das projeções individuais. Rodrigo
        # (06/10): quando o consolidado recalculava com pesos da Escova em
        # cima do caixa somado, SPA abriu ha 12 dias e Escova ha 68 — divisao
        # distorcia tudo (anual 240k+203k=443k virava 284k no consolidado).
        # A projecao certa e a soma, cada unidade com seu proprio ritmo e
        # pesos. Antes: `real + (real/peso_real) × peso_rest` com pesos
        # mistos. Agora: proj_esc + proj_spa.
        proj_esc = em.get("projecao") or 0
        proj_spa = sm.get("projecao") or 0
        proj = proj_esc + proj_spa
        metodo_e = em.get("projecao_metodo", "linear")
        metodo_s = sm.get("projecao_metodo", "linear")
        # O metodo do consolidado so e o das unidades quando AS DUAS usam o
        # mesmo. Senao e mistura, e dizer qual foi seria mentira.
        metodo_proj = metodo_e if metodo_e == metodo_s else "misto"
        # PESO NAO E SOMAVEL — mesma licao de `dias_op`.
        # Somar o peso das duas lojas dava `peso_realizado: 2.0` e
        # `peso_restante: 1.2781`, numeros que nao sao fracao de nada. Eles
        # nao entram em conta nenhuma aqui (a projecao e a soma das duas
        # projecoes), mas o painel os usava para escrever "cobrindo X% do peso
        # do periodo" na nota de baixa confianca — e esse X saia errado. Campo
        # que nao descreve nada vira null.
        peso_real = peso_rest = None
        # NO CONSOLIDADO OS DOIS PERCENTUAIS NUNCA SAO A MESMA CONTA.
        # A projecao daqui e a SOMA de duas projecoes, cada loja no seu
        # proprio ritmo; `pct_ate_hoje` e uma divisao so, sobre o caixa
        # somado. Com a Escova a 192% e o Spa a 47% na semana, a soma das
        # projecoes da 127% da meta enquanto o ritmo somado da 107% — numeros
        # diferentes, e os dois verdadeiros. Dizer que sao a mesma conta seria
        # esconder justamente a informacao util.
        mesma_conta = False
        baixa_conf = (em.get("baixa_confianca") or False) or (sm.get("baixa_confianca") or False)
        falta = meta_tot - real
        cm = ca.setdefault("meta", {})
        cm.update({
            "meta": meta_tot, "realizado": round(real, 2), "pct": round(real / max(meta_tot, 1) * 100, 1),
            "falta": round(falta, 2), "dias_realizados": dias_real, "dias_total": em.get("dias_total"),
            "dias_restantes": rest, "necessario_dia": round(falta / rest, 2) if rest else 0.0,
            "ritmo_dia": round(ritmo, 2), "projecao": round(proj, 2),
            "projecao_pct": round(proj / max(meta_tot, 1) * 100, 1),
            "projecao_metodo": metodo_proj,
            "projecao_e_mesma_conta": mesma_conta,
            "baixa_confianca": bool(baixa_conf),
            "peso_realizado": peso_real,
            "peso_restante": peso_rest,
            "meta_ate_hoje": meta_ate,
            "pct_ate_hoje": round(real / meta_ate * 100, 1) if meta_ate > 0 else None,
            "saldo_ate_hoje": round(real - meta_ate, 2),
            "_meta_escova": em.get("meta"), "_meta_spa": spa_tot,
        })
        # dias operados = calendário comum (não soma de dois calendários)
        ck["dias_op"] = max(ek.get("dias_op") or 0, sk.get("dias_op") or 0)
        ck["utilizacao_agregada_pct"] = _ocupacao(ek, sk, _n_cadeiras(esc), _n_cadeiras(spa))
        horas = ck.get("horas_operacao_periodo") or 0
        if horas > 0:
            ck["rs_hora_salao"] = round(real / horas, 2)
        # Base do ritmo = n_trans_com_pagto (bate com denominador do ticket Trinks)
        vis_dia = lambda k: (k.get("n_trans_com_pagto") or k.get("n_trans") or 0) / max(k.get("dias_op") or 1, 1)
        _ticket_meta(ck, cm, rest, vis_dia(ek) + vis_dia(sk))

    mes = c["abas"]["mensal"]["meta"]
    c["meta_mensal_valor"] = mes["meta"]
    # metas_franqueadora consolidada: Escova tem plano completo (serv_gerais/
    # fast_retoque/pacotes/produtos); SPA so tem meta_mensal cheia (nao usa
    # plano franqueadora). No consolidado, a meta do SPA cai em 'servicos_gerais'
    # (categoria larga que faz sentido pros servicos de spa). Rodrigo (06/10):
    # 'faltam as metas do spa no consolidado' — a meta franqueadora consolidada
    # estava igual a da Escova (60k) ignorando os 40k do SPA.
    mf_esc = copy.deepcopy(esc.get("metas_franqueadora") or {})
    mf_spa_total = (spa.get("abas", {}).get("mensal", {}).get("meta") or {}).get("meta") or 0
    cat_mes = (mf_esc.get("categorias_mensal") or {}).copy()
    if mf_spa_total > 0:
        cat_mes["servicos_gerais"] = round((cat_mes.get("servicos_gerais") or 0) + mf_spa_total, 2)
        mf_esc["_spa_total_rateado"] = mf_spa_total
        mf_esc["_spa_rateado_em"] = "servicos_gerais"
    mf_esc["categorias_mensal"] = cat_mes
    # meta_mensal_total agora soma Escova + SPA
    mf_esc["meta_mensal_total"] = round(sum(cat_mes.values()), 2)
    c["metas_franqueadora"] = mf_esc
    # a escala das categorias (meta consolidada ÷ meta Escova) sai do que o front calcula


def _lado(k, m):
    return {
        "faturamento": round(k.get("caixa") or 0, 2), "meta": m.get("meta"), "meta_ate_hoje": m.get("meta_ate_hoje"),
        "pct_meta_ate_hoje": m.get("pct_ate_hoje"), "projecao": m.get("projecao"),
        "visitas": k.get("cliente_dia") or 0, "ticket_medio": k.get("ticket_medio") or 0,
        "dias_op": k.get("dias_op") or 0, "dias_total": m.get("dias_total"),
    }


# ---------------------------------------------------------------------------
# MIGRAÇÃO CRUZADA (03/10/2026 · Rodrigo)
# "Preciso no consolidado algo que me ajude a migrar cliente do escova pro
# spa e vice-versa." São dois negócios no mesmo endereço — o cliente da Escova
# é o lead mais barato pro SPA e vice-versa.
# Regras:
#   - escova_para_spa: cliente que SÓ foi na Escova e tem base pra justificar
#     a mensagem (>= 2 visitas · LTV > 0 · tem telefone)
#   - spa_para_escova: cliente que SÓ foi no SPA (>= 1 visita, SPA é mais
#     esporádico) com LTV > 0 e telefone
#   - "ambas" sai dos dois (já migrou organicamente)
# Match por nome normalizado (title-case strip espaço), aproximação suficiente
# porque o Trinks exige nome completo e o top_ltv já title-case.
# ---------------------------------------------------------------------------
def _norm_nome(s):
    return (s or "").strip().lower()


# Qualidade do cadastro (clientes_cadastro.cobertura): o merge somava
# leaf-by-leaf (telefone 100% esc + 93% spa = 193%). Aqui recalculamos a
# cobertura consolidada como media PONDERADA por total de clientes de cada
# unidade, e expomos cobertura_escova / cobertura_spa pra o frontend pintar
# a divisao nas cores das unidades.
def anexar_cadastro_consolidado(c, esc, spa):
    cad_esc = (esc.get("abas", {}).get("anual", {}) or {}).get("clientes_cadastro") or {}
    cad_spa = (spa.get("abas", {}).get("anual", {}) or {}).get("clientes_cadastro") or {}
    cob_esc = cad_esc.get("cobertura") or {}
    cob_spa = cad_spa.get("cobertura") or {}
    tot_esc = int(cad_esc.get("total") or 0)
    tot_spa = int(cad_spa.get("total") or 0)
    tot = tot_esc + tot_spa
    if tot <= 0: return
    campos = set(cob_esc) | set(cob_spa)
    cob_cons = {}
    for k in campos:
        pe = float(cob_esc.get(k) or 0)
        ps = float(cob_spa.get(k) or 0)
        # ponderado: (pe * tot_esc + ps * tot_spa) / tot
        cob_cons[k] = round((pe * tot_esc + ps * tot_spa) / tot, 1)
    anual = c.setdefault("abas", {}).setdefault("anual", {})
    cad_cons = anual.setdefault("clientes_cadastro", {})
    cad_cons["cobertura"] = cob_cons
    cad_cons["cobertura_escova"] = {k: round(float(cob_esc.get(k) or 0), 1) for k in campos}
    cad_cons["cobertura_spa"]    = {k: round(float(cob_spa.get(k) or 0), 1) for k in campos}
    cad_cons["total"] = tot
    cad_cons["total_escova"] = tot_esc
    cad_cons["total_spa"] = tot_spa


def anexar_migracao_cruzada(c, esc, spa):
    esc_top = (esc.get("abas", {}).get("anual", {}).get("top_ltv", {}) or {}).get("top") or []
    spa_top = (spa.get("abas", {}).get("anual", {}).get("top_ltv", {}) or {}).get("top") or []
    esc_nomes = {_norm_nome(x.get("nome")) for x in esc_top}
    spa_nomes = {_norm_nome(x.get("nome")) for x in spa_top}
    ambas = esc_nomes & spa_nomes

    def _row(cli, origem, destino):
        return {
            "nome": cli.get("nome"),
            "ltv": cli.get("v") or 0,
            "n_visitas": cli.get("n") or 0,
            "telefone": cli.get("telefone") or "",
            "data_aniversario": cli.get("data_aniversario") or "",
            "data_aniversario_txt": cli.get("data_aniversario_txt") or "",
            "origem": origem,
            "destino": destino,
            "_unidade": origem,
        }

    e2s = [_row(x, "escova", "spa") for x in esc_top
           if _norm_nome(x.get("nome")) not in ambas
           and (x.get("n") or 0) >= 2
           and (x.get("v") or 0) > 0]
    s2e = [_row(x, "spa", "escova") for x in spa_top
           if _norm_nome(x.get("nome")) not in ambas
           and (x.get("n") or 0) >= 1
           and (x.get("v") or 0) > 0]

    e2s.sort(key=lambda z: -z["ltv"])
    s2e.sort(key=lambda z: -z["ltv"])

    anual = c.setdefault("abas", {}).setdefault("anual", {})
    anual["migracao_cruzada"] = {
        "escova_para_spa": e2s[:50],
        "spa_para_escova": s2e[:50],
        "ja_cruzam": sorted(ambas),
        "n_ja_cruzam": len(ambas),
        "n_candidatos_e2s": len(e2s),
        "n_candidatos_s2e": len(s2e),
        "nota_amostra": (
            "Base: top_ltv de cada unidade (até 50 por lado após próximo "
            "refresh completo). Cliente que já foi nas duas unidades sai da "
            "lista — já migrou organicamente."
        ),
    }


def anexar_lado_a_lado(c, esc, spa):
    hoje = _d(esc.get("hoje"))
    out = {}
    for aba in ("diario", "semanal", "mensal", "anual"):
        ea, sa, ca = (x.get("abas", {}).get(aba) or {} for x in (esc, spa, c))
        if not ca:
            continue
        spa_tot, spa_ate = _meta_spa_efetiva(spa, aba, hoje, _inicio_spa(spa))
        sm = dict(sa.get("meta") or {}); sm["meta"] = spa_tot; sm["meta_ate_hoje"] = spa_ate
        sm["pct_ate_hoje"] = round((sa.get("kpis", {}).get("caixa") or 0) / spa_ate * 100, 1) if spa_ate else None
        # A coluna do Spa no cartao lado-a-lado refazia a projecao como
        # `caixa + ritmo_dia x dias_restantes` — linear, tratando terca igual a
        # sabado, e contradizendo a conta que a propria unidade usa. Aqui a
        # meta do Spa e a EFETIVA da janela (contada so depois da abertura),
        # entao a projecao tem que ser a mesma divisao sobre essa meta: o que
        # ja se fez contra o que era esperado ate agora, aplicado a janela
        # inteira.
        # ...SALVO quando a meta efetiva e a propria meta da unidade (janela
        # inteira depois da abertura, e o ano todo). Ai a unidade ja fez a
        # conta certa e refazer so estraga: no ano ela projeta pelo ritmo do
        # mes corrente (R$ 139.209 no Spa) e a razao do ano daria R$ 110.701,
        # porque o ano carrega a meta cheia de setembro contra 6 dias de loja.
        _sm_orig = sa.get("meta") or {}
        _cx_spa = sa.get("kpis", {}).get("caixa") or 0
        _igual = (_sm_orig.get("meta") == spa_tot
                  and _sm_orig.get("meta_ate_hoje") == spa_ate)
        if _igual or not spa_ate:
            sm["projecao"] = _sm_orig.get("projecao")
        else:
            sm["projecao"] = round(_cx_spa / spa_ate * spa_tot, 2)
        sm["dias_total"] = (ea.get("meta") or {}).get("dias_total")  # um calendário só
        out[aba] = {"escova": _lado(ea.get("kpis") or {}, ea.get("meta") or {}),
                    "spa": _lado(sa.get("kpis") or {}, sm),
                    "total": _lado(ca.get("kpis") or {}, ca.get("meta") or {})}
    sup = spa.get("super_meta_mensal_valor")
    if sup and "mensal" in out:
        out["mensal"]["spa"]["super_meta"] = sup
        out["mensal"]["total"]["super_meta"] = round((out["mensal"]["total"].get("meta") or 0) - (out["mensal"]["spa"].get("meta") or 0) + sup, 2)
    c["_lado_a_lado"] = out
    ini_e = (esc.get("unidade_config") or {}).get("data_inauguracao") or "2026-07-23"
    ini_s = _inauguracao_spa(spa).isoformat()
    dias = lambda i: (hoje - _d(i)).days + 1
    c["_contexto"] = {
        "escova": {"aberta_desde": ini_e, "dias_aberta": dias(ini_e)},
        "spa": {"aberta_desde": ini_s, "dias_aberta": dias(ini_s)},
        "aviso": ("Escova aberta há %d dias, Spa há %d. Comparar mês cheio de uma loja com mês parcial da outra "
                  "inventa queda — e a meta do Spa no mês da abertura é a cheia, sem ratear." % (dias(ini_e), dias(ini_s))),
    }
    # Prazo restante e custo da antecipacao: media ponderada pelo valor das duas lojas.
    an = (c.get("stone") or {}).get("antecipacao_analise") or {}
    for tipo in ("debito", "credito"):
        ls = [(((x.get("stone") or {}).get("antecipacao_analise") or {}).get(tipo) or {}) for x in (esc, spa)]
        bruto = sum(l.get("bruto") or 0 for l in ls)
        if an.get(tipo) and bruto:
            an[tipo]["dias_medio_restante"] = round(
                sum((l.get("bruto") or 0) * (l.get("dias_medio_restante") or 0) for l in ls) / bruto, 1)
    # Agenda de recebimento: soma dia a dia (a lista generica ficava so com a da Escova).
    lados_an = [((x.get("stone") or {}).get("antecipacao_analise") or {}) for x in (esc, spa)]
    if an:
        cai = {}
        for l in lados_an:
            for i in l.get("cronograma_liberacao") or []:
                cai[i["data"]] = cai.get(i["data"], 0) + (i.get("liq", i.get("bruto")) or 0)
        an["cronograma_liberacao"] = [{"data": d, "liq": round(v, 2)} for d, v in sorted(cai.items())]
        an["agenda_real"] = all(l.get("agenda_real") for l in lados_an)
        for tipo in ("debito", "credito"):  # taxa e prazo medidos: media pelo valor em aberto
            ls = [l.get(tipo) or {} for l in lados_an]
            peso = sum(l.get("bruto") or 0 for l in ls)
            if an.get(tipo) and peso:
                for k in ("mdr_pct", "dias_medio_recebimento", "prazo_dias"):
                    an[tipo][k] = round(sum((l.get("bruto") or 0) * (l.get(k) or 0) for l in ls) / peso, 2)
    tot = an.get("total") or {}
    if tot.get("liq_espera"):
        tot["custo_pct"] = round((tot.get("custo_antecipacao") or 0) / tot["liq_espera"] * 100, 2)
    # Conexao de cartao so numa loja: o total das duas seria o numero de uma so.
    gap = (c.get("stone") or {}).get("gap_trinks_stone")
    lados = [(((x.get("stone") or {}).get("gap_trinks_stone") or {}).get("cartao_conexao") or {}) for x in (esc, spa)]
    if gap and any(lados) and not all("conexao_ate" in x for x in lados):
        gap["cartao_conexao"] = {"erro": 1}
    # Lista "Em aberto" (stone_em_aberto.json): junta as duas lojas, com a loja em cada linha.
    ab = [(((x.get("stone") or {}).get("gap_trinks_stone") or {}).get("em_aberto")) for x in (esc, spa)]
    if gap is not None and any(ab):
        if not all(ab) or any(a.get("erro") for a in ab):
            gap["em_aberto"] = {"erro": 1, "lojas": [n for n, a in zip(("Escova", "Spa"), ab) if not a or a.get("erro")]}
        else:
            gap["em_aberto"] = {
                "conferido_em": min(a["conferido_em"] for a in ab), "base": " · ".join(dict.fromkeys(a.get("base", "") for a in ab)),
                "itens": [dict(i, loja=n) for n, a in zip(("Escova", "Spa"), ab) for i in a["itens"]],
                **{k: sum(a[k] for a in ab) for k in ("aberto_n", "par_n")},
                **{k: round(sum(a[k] for a in ab), 2) for k in ("aberto_v", "par_v")}}
    # Lista unica de pendencias da aba Stone: as duas lojas, com a loja em cada linha.
    pe = [(((x.get("stone") or {}).get("gap_trinks_stone") or {}).get("pendencias")) for x in (esc, spa)]
    if gap is not None and any(pe):
        if not all(pe) or any(p.get("erro") for p in pe):
            gap["pendencias"] = {"erro": 1, "lojas": [n for n, p in zip(("Escova", "Spa"), pe) if not p or p.get("erro")]}
        else:
            from stone_pendencias import resumo as _resumo_pend
            itens_pe = [dict(i, loja=n, id=f"{n[0]}{i['id']}") for n, p in zip(("Escova", "Spa"), pe) for i in p["itens"]]
            gap["pendencias"] = {"itens": itens_pe, **_resumo_pend(itens_pe),
                                 "conferido_em": min((p["conferido_em"] for p in pe if p["conferido_em"]), default=None),
                                 "base": " · ".join(dict.fromkeys(p.get("base", "") for p in pe)),
                                 "manual_erro": any(p.get("manual_erro") for p in pe),
                                 "manual_ausente": any(p.get("manual_ausente") for p in pe)}
    # A frase do card e os alertas da aba Stone vinham prontos da Escova; refaz sobre a soma das lojas.
    rk = ((c.get("stone") or {}).get("nao_conciliado") or {}).get("riscos")
    if rk:
        from insights import _insights_stone
        from stone_processor import _totais_riscos
        rk.update(_totais_riscos(rk["itens"], rk["recebido_xp_n"], rk["recebido_xp_v"], bool(rk.get("xp_cobre_ate"))))
        c.setdefault("insights", {})["stone"] = _insights_stone(c["stone"])
    st = (esc.get("stone") or {})
    c["_frescor"] = {
        "escova_dashboard": esc.get("gerado_em"), "spa_dashboard": spa.get("gerado_em"),
        "stone_extrato_ate": st.get("periodo_fim"),
    }



def _dpct(atual, ant):
    if not ant: return None
    return round((atual - ant) / ant * 100, 1)


def corrigir_comparacoes_consolidado(c, esc, spa):
    """Variações contra o período anterior, recalculadas sobre a SOMA das duas lojas.

    Os campos *_delta_pct estão em NAO_SOMAR, então o merge copiava os da
    Escova: em 12/11/2026 o consolidado mostrava faturamento -37,4% (o da
    Escova) quando a soma das lojas dava R$ 18.564 contra R$ 32.141, -42,2%.
    O bloco base_comparacao era ainda pior: razão de peso e variação ajustada
    eram SOMADAS (-15,4% + -40,5% = -55,9%), e periodo_ant_ref.dias_op e
    janela_dias dobravam (o card dizia "vs 01-20/mês passado").

    Mesma fórmula do github_refresh.py (delta bruto + secundário por dia com
    movimento). A variação ajustada pelos dias da semana combina o ajuste de
    cada loja: soma(caixa) ÷ soma(caixa_anterior ÷ razão_de_peso) − 1, que é
    exatamente o ajustado de cada loja quando a outra não existe.
    O ticket do período anterior é total recebido ÷ comandas pagas das duas
    lojas; se faltar algum dos dois, fica None ("não vejo") em vez de herdar o
    da Escova.
    """
    for aba in ("mensal", "semanal", "diario"):
        kc = (((c.get("abas") or {}).get(aba)) or {}).get("kpis")
        ke = (((esc.get("abas") or {}).get(aba)) or {}).get("kpis") or {}
        ks = (((spa.get("abas") or {}).get(aba)) or {}).get("kpis") or {}
        if not kc: continue
        re_, rs_ = ke.get("periodo_ant_ref") or {}, ks.get("periodo_ant_ref") or {}
        ref = kc.get("periodo_ant_ref")
        if isinstance(ref, dict):
            for campo in ("caixa", "atend_fin", "cliente_dia", "faturamento_apurado"):
                if campo in re_ or campo in rs_:
                    ref[campo] = (re_.get(campo) or 0) + (rs_.get(campo) or 0)
            ref["dias_op"] = max(re_.get("dias_op") or 0, rs_.get("dias_op") or 0) or None
            # tamanho da janela é de calendário, igual nas duas lojas: não soma (somado dava "01-20")
            if "janela_dias" in re_ or "janela_dias" in rs_:
                ref["janela_dias"] = re_.get("janela_dias") or rs_.get("janela_dias")
            rec = [r.get("total_recebido_trinks") for r in (re_, rs_)]
            com = [r.get("n_trans_com_pagto") for r in (re_, rs_)]
            if None not in rec + com and sum(com):
                ref["total_recebido_trinks"], ref["n_trans_com_pagto"] = round(sum(rec), 2), sum(com)
                ref["ticket_medio"] = round(sum(rec) / sum(com), 2)
                ref.pop("_ticket_obs", None)
            else:
                ref["ticket_medio"] = None
                ref["_ticket_obs"] = "não recomposto no consolidado: faltam total recebido e comandas pagas do período anterior"
        ant = ref if isinstance(ref, dict) else {}
        dias_atu, dias_ant = kc.get("dias_op") or 0, ant.get("dias_op") or 0
        perdia = lambda a, b: (_dpct(a / dias_atu, b / dias_ant) if dias_atu and dias_ant and b else None)
        kc["caixa_delta_pct"] = _dpct(kc.get("caixa") or 0, ant.get("caixa") or 0)
        kc["caixa_delta_bruto_pct"] = kc["caixa_delta_pct"]
        kc["atend_delta_pct"] = _dpct(kc.get("atend_fin") or 0, ant.get("atend_fin") or 0)
        kc["cliente_dia_delta_pct"] = _dpct(kc.get("cliente_dia") or 0, ant.get("cliente_dia") or 0)
        kc["caixa_delta_perdia_pct"] = perdia(kc.get("caixa") or 0, ant.get("caixa") or 0)
        kc["atend_delta_perdia_pct"] = perdia(kc.get("atend_fin") or 0, ant.get("atend_fin") or 0)
        kc["cliente_dia_delta_perdia_pct"] = perdia(kc.get("cliente_dia") or 0, ant.get("cliente_dia") or 0)
        kc["ticket_delta_pct"] = (_dpct(kc.get("ticket_medio") or 0, ant["ticket_medio"])
                                  if ant.get("ticket_medio") else None)
        if isinstance(kc.get("dias_com_movimento"), dict):
            kc["dias_com_movimento"] = {"atual": dias_atu, "anterior": dias_ant}

        be, bs = ke.get("base_comparacao") or {}, ks.get("base_comparacao") or {}
        bc = kc.get("base_comparacao")
        if isinstance(bc, dict) and (be or bs):
            soma_atual = soma_ant = soma_ant_ajust = 0.0
            for k_u, b_u, r_u in ((ke, be, re_), (ks, bs, rs_)):
                a_u = r_u.get("caixa") or 0
                if not a_u: continue
                raz = b_u.get("razao_peso") or 1.0
                soma_atual += k_u.get("caixa") or 0
                soma_ant += a_u
                soma_ant_ajust += a_u / raz
            razao = round(soma_ant / soma_ant_ajust, 2) if soma_ant_ajust else None
            bc["razao_peso"] = razao
            bc["comparavel"] = razao is not None and abs(razao - 1) <= 0.15
            bc["caixa_delta_ajustado_pct"] = round((soma_atual / soma_ant_ajust - 1) * 100, 1) if soma_ant_ajust else None
            # pesos e composição são do calendário de cada loja: fica o da Escova (referência)
            for campo in ("peso_semana_atual_pct", "peso_semana_anterior_pct", "composicao_atual", "composicao_anterior"):
                if campo in be: bc[campo] = copy.deepcopy(be[campo])


# ---------------------------------------------------------------------------
# PESSOAS UNICAS no consolidado (01/12/2026). Quem frequenta Escova e Spa tem um registro em
# cada uma (ids diferentes por unidade), e o merge somava os dois: total_base 1.043 = 817 + 226
# quando ~40 a 60 pessoas estavam nas duas. Aqui as contagens de PESSOAS sao recalculadas
# juntando os registros da mesma pessoa. Chave: CPF; sem CPF, nome completo + telefone iguais;
# senao fica separado (nunca junta so por telefone: mae e filha dividem numero).
# Sem os arquivos de resumo (primeira rodada depois da mudanca), mantem a soma e avisa.
# ---------------------------------------------------------------------------
def _carregar_json(caminho):
    if not os.path.exists(caminho):
        return None
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def _chave_pessoa(unidade, cid, ficha):
    ficha = ficha or {}
    cpf = "".join(ch for ch in str(ficha.get("cpf") or "") if ch.isdigit())
    if len(cpf) == 11:
        return "cpf:" + cpf
    nome = " ".join(str(ficha.get("nome") or "").lower().split())
    tel = ficha.get("telefone")
    tel = tel[0] if isinstance(tel, list) and tel else (tel or "")
    tel = "".join(ch for ch in str(tel) if ch.isdigit())[-9:]
    if nome and len(tel) >= 8:
        return "np:" + nome + "|" + tel
    return unidade + ":" + str(cid)


def corrigir_pessoas_unicas(c, esc, spa):
    base = os.path.dirname(os.path.abspath(ESC))
    pasta_spa = os.path.dirname(os.path.abspath(SPA))
    res = {"escova": _carregar_json(os.path.join(base, "pessoas_resumo.json")),
           "spa": _carregar_json(os.path.join(pasta_spa, "pessoas_resumo.json"))}
    if res["escova"] is None or res["spa"] is None:
        print("[pessoas] resumo por cliente ausente: consolidado segue com a SOMA das lojas")
        return
    det = {"escova": _carregar_json(os.path.join(base, "clientes_detalhes.json")) or {},
           "spa": _carregar_json(os.path.join(pasta_spa, "clientes_detalhes.json")) or {}}
    for u in det:
        det[u] = det[u].get("payload", det[u]) if isinstance(det[u], dict) else {}
    try:
        hoje = date.fromisoformat(str(c.get("hoje"))[:10])
    except Exception:
        hoje = date.today()
    pessoas = {}
    for u in ("escova", "spa"):
        for r in res[u]:
            k = _chave_pessoa(u, r["id"], det[u].get(str(r["id"])))
            p = pessoas.setdefault(k, {"unid": set(), "ult": "", "dias": 0, "lin": 0, "novo": True, "ltv": 0.0})
            p["unid"].add(u)
            p["ult"] = max(p["ult"], r["ult"])
            p["dias"] += r["dias"]
            p["lin"] += r["lin"]
            p["novo"] = p["novo"] and bool(r["novo"])
            p["ltv"] += r["ltv"]
    n = len(pessoas)
    if n <= 0:
        return
    soma = len(res["escova"]) + len(res["spa"])
    ambas = sum(1 for p in pessoas.values() if len(p["unid"]) > 1)

    def janela(dias):
        lim = (hoje - timedelta(days=dias)).isoformat()
        return sum(1 for p in pessoas.values() if p["ult"] >= lim)
    a30, a60, a90 = janela(30), janela(60), janela(90)
    uma_vez = sum(1 for p in pessoas.values() if p["lin"] == 1)
    visitas = sum(p["dias"] for p in pessoas.values())
    ltv_total = sum(p["ltv"] for p in pessoas.values())
    anual = c.setdefault("abas", {}).setdefault("anual", {})
    s = anual.setdefault("clientes_snapshot", {})
    s.update({
        "total_base": n, "ativos_30d": a30, "ativos_60d": a60, "ativos_90d": a90,
        "dormentes_60d": n - a60,
        "novos_30d": sum(1 for p in pessoas.values() if p["novo"]),
        "n_uma_vez": uma_vez, "n_recorrentes": n - uma_vez,
        "pct_recorrentes": round((n - uma_vez) / n * 100, 1),
        "ltv_medio": round(ltv_total / n, 2),
        "freq_media_visitas": round(visitas / n, 2),
        "soma_das_lojas": soma, "pessoas_nas_duas_lojas": ambas,
        # quem e cliente das duas lojas faz aniversario uma vez so
        "n_aniv_14d": len(anual.get("aniversariantes") or []),
    })
    tl = anual.get("top_ltv")
    if isinstance(tl, dict):
        tl["total_clientes"] = n
        tl["uma_vez"] = uma_vez
        tl["duas_mais"] = n - uma_vez
    print(f"[pessoas] consolidado: {n} pessoas unicas (soma das lojas {soma}; {ambas} nas duas)")


def consolidar_balcao(c, esc, spa):
    """Quem vendeu pacote e produto, somando as duas lojas pelo id da pessoa.

    O merge genérico ficava só com a lista da Escova (11/12/2026): o consolidado
    mostrava o total das duas lojas e as vendedoras de uma.
    """
    campos = ("pacotes_n", "pacotes_v", "produtos_n", "produtos_v", "total_v")
    por_janela = {}
    for janela in ("dia", "semana", "mes", "ano"):
        pessoas = {}
        for unidade, dados in (("escova", esc), ("spa", spa)):
            for linha in dados["balcao_vendedor"]["por_janela"][janela]:
                p = pessoas.get(linha["id"])
                if p is None:
                    pessoas[linha["id"]] = {**linha, "_unidade": unidade}
                    continue
                for k in campos:
                    p[k] = round(p[k] + linha[k], 2)
                p["_unidade"] = "ambas"
                p["funcao"] = p["funcao"] or linha["funcao"]
                if linha["identificado"] and not p["identificado"]:
                    p["nome"], p["identificado"] = linha["nome"], True
        por_janela[janela] = sorted(pessoas.values(), key=lambda p: -p["total_v"])
    c["balcao_vendedor"] = {**esc["balcao_vendedor"], "por_janela": por_janela}


def anexar_parte_escova(c, esc):
    """Pacotes, produtos e retoque têm meta só na Escova (Rodrigo, 11/12/2026).

    O painel compara essas metas com a venda da Escova, guardada aqui por janela,
    e mostra a do Spa à parte. Somadas, pacotes davam 82% no ano em vez de 63%.
    """
    for nome, aba in c["abas"].items():
        origem = esc["abas"][nome]
        aba["_escova"] = {
            **{k: origem.get(k) for k in ("categorias", "descontos", "pacotes_por_categoria", "pacotes_sem_categoria_v")},
            "kpis": {k: origem["kpis"].get(k) for k in ("atend_fin", "dias_op")},
            "realizado": origem["meta"].get("realizado"),
            "projecao": origem["meta"].get("projecao"),
        }


def main():
    if not os.path.exists(ESC):
        raise SystemExit("Escova payload não existe.")
    if not os.path.exists(SPA):
        raise SystemExit("SPA payload não existe (rode scripts/build_spa_dashboard.py primeiro).")

    with open(ESC) as f: escova = json.load(f)
    with open(SPA) as f: spa = json.load(f)

    consolidado = merge(escova, spa)
    recalcular_derivados(consolidado)
    corrigir_consolidado(consolidado, escova, spa)
    corrigir_comparacoes_consolidado(consolidado, escova, spa)
    corrigir_historico_consolidado(consolidado, escova, spa)
    corrigir_meses_consolidado(consolidado, escova, spa)
    anexar_lado_a_lado(consolidado, escova, spa)
    anexar_parte_escova(consolidado, escova)
    anexar_cadastro_consolidado(consolidado, escova, spa)
    anexar_migracao_cruzada(consolidado, escova, spa)
    corrigir_pessoas_unicas(consolidado, escova, spa)
    # Bloco ausente numa loja: não publica lista pela metade; a auditoria acusa.
    if all((d.get("balcao_vendedor") or {}).get("por_janela") for d in (escova, spa)):
        consolidar_balcao(consolidado, escova, spa)
    else:
        consolidado.pop("balcao_vendedor", None)
        print("[consolida] AVISO: balcao_vendedor ausente numa das lojas; consolidado sem a lista")

    consolidado["_consolidado"] = True
    consolidado["_fontes"] = ["escova", "spa"]

    # TAXA PLANA NAO EXISTE NA HOLDING.
    # O merge trouxe `comissao_producao_pct: 0.25` do Spa, e o card de
    # Profissionais passou a anunciar "taxa plana da unidade (25%)" no
    # consolidado — enquanto a coluna de comissao somava R$ 59.018 sobre
    # R$ 161.289, que e 36,59%. O cartao se contradizia: a legenda dizia 25%,
    # o dinheiro dizia 36,6%. Foi assim que o Rodrigo perguntou, em 18/10/2026,
    # "por que a comissao do Spa esta acima de 36%" — nao estava: o Spa esta em
    # 25,00% em todas as janelas, e os 36,6% eram as DUAS lojas somadas.
    #
    # Taxa plana e propriedade de uma loja (a Escova nem tem; o Spa tem 25%).
    # Somadas, o que existe e uma media ponderada pelo mix — que o card calcula
    # sozinho a partir do data/comissoes.json quando nao ha taxa plana. Zerar
    # aqui e o que faz o consolidado mostrar a taxa de verdade.
    uc = consolidado.get("unidade_config")
    if isinstance(uc, dict):
        uc["comissao_producao_pct"] = None
        uc["_nota_comissao"] = ("Sem taxa plana: a holding soma duas estruturas "
                                "diferentes (Escova por categoria, Spa 25%). O "
                                "painel pondera pelo mix real.")

    os.makedirs(DST_DIR, exist_ok=True)
    with open(DST, "w") as f:
        json.dump(consolidado, f, indent=2, ensure_ascii=False)
    print(f"[consolida] gerado {DST}")
    esc_c = (escova.get("abas", {}).get("anual", {}).get("kpis", {}).get("caixa") or 0)
    spa_c = (spa.get("abas", {}).get("anual", {}).get("kpis", {}).get("caixa") or 0)
    con_c = (consolidado.get("abas", {}).get("anual", {}).get("kpis", {}).get("caixa") or 0)
    print(f"[consolida] Anual · Escova R$ {esc_c:,.2f} + SPA R$ {spa_c:,.2f} = Consolidado R$ {con_c:,.2f}")


if __name__ == "__main__":
    main()
