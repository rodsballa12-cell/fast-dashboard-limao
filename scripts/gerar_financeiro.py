# -*- coding: utf-8 -*-
"""Lê a aba DRE do painel Excel (blocos FAST ESCOVA e FAST SPA) e gera
data/financeiro.json (Escova) + data/spa/financeiro.json (SPA) +
data/consolidado/financeiro.json (soma).

Estrutura da aba DRE do Rodrigo:
  - Linha 4: cabeçalho com datetime de cada mês (2026-05 até 2031-04)
  - Bloco FAST ESCOVA · linhas 8-22 (título em 7)
  - Bloco FAST SPA · linhas 25-40 (título ~24)
  - Consolidado ~ linhas 43-46 (calculamos aqui em vez de ler)

Cada bloco tem as mesmas 15 linhas de DRE (receita_bruta até EBITDA). O
script detecta o início de cada bloco pelo marcador "FAST ESCOVA"/"FAST SPA"
em coluna A/B, então tolera pequenos deslocamentos no layout.

Setembro projetado Escova: receita ~R$ 52.992 · EBITDA ~-R$ 5.901.
SPA abre 25/09/2026 — projeções vêm do próprio Excel.
"""
import json, os, datetime, re, unicodedata, sys
import openpyxl

PAINEL = r"C:\Users\rods_\OneDrive\Franquia - FAST\Claude\Painel_Gestao_Financeira_SIIBELLO.xlsx"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_ESCOVA = os.path.join(ROOT, "data", "financeiro.json")
OUT_SPA = os.path.join(ROOT, "data", "spa", "financeiro.json")
OUT_CONS = os.path.join(ROOT, "data", "consolidado", "financeiro.json")


def _meta_mensal(unidade: str, padrao: float, ym: str = None) -> float:
    """Meta mensal vem do config.json — fonte única.

    Até 14/09/2026 este número estava fixo em DOIS scripts
    (gerar_financeiro.py e build_spa_financeiro.py), os dois com 60000. O SPA
    herdou a meta da Escova e ninguém zerou; a auditoria de coerência pegou
    quando o payload do SPA aparecia marcado _pre_abertura com meta cheia.
    Duas fontes da verdade sempre divergem — agora é uma.

    Mês a mês (30/09/2026): `meta_mensal_por_mes[YYYY-MM]` vence sobre
    `meta_mensal`. Sem isso o financeiro do Spa lia a provisória de R$ 50.000
    enquanto o painel de operação já lia R$ 20.000 (set) / R$ 25.000 (out), e o
    consolidado mostrava meta de R$ 110.000.
    """
    try:
        with open(os.path.join(ROOT, "data", "config.json"), encoding="utf-8") as fh:
            u = json.load(fh)["unidades"][unidade]
        ym = ym or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3))).strftime("%Y-%m")
        v = (u.get("meta_mensal_por_mes") or {}).get(ym)
        if not isinstance(v, (int, float)):
            v = u.get("meta_mensal")
        return float(v) if v is not None else padrao
    except Exception:
        return padrao

META_MES_ESCOVA = _meta_mensal("escova", 60000.00)
META_MES_SPA = _meta_mensal("spa", 20000.00)

# Carrega config pra puxar salário da gerente (separa do pessoal_clt consolidado do Excel)
def _load_cfg():
    cfg_path = os.path.join(ROOT, "data", "config.json")
    try:
        with open(cfg_path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}
CFG = _load_cfg()
# Fator de encargos CLT: regra do Rodrigo de 02/12/2026 (aba Premissas).
FATOR_ENCARGOS_CLT = float((CFG.get("pessoal_clt") or {}).get("fator_encargos_clt") or 1.30)
# Parte da gerente de cada loja: lida da planilha (Premissas B118 x rateio m2 B82/B83)
# em main().
GERENTE_UNIDADE = {}
# Cortes decididos: linha do painel -> 1o mes sem o custo ("AAAA-MM"), lido em main()
# (Premissas B150/B151). Vai no JSON para a auditoria nao acusar custo sumido.
CORTES = {}
# Royalty (Premissas B79/B80), lido em main(): % da receita com minimo por loja.
ROYALTY = {}


def _load_comissoes(dashboard_path):
    """Carrega regras de comissão do Trinks BackOffice + calcula taxa efetiva
    ponderada usando o mix de categorias da unidade (dashboard_data.json próprio)."""
    cpath = os.path.join(ROOT, "data", "comissoes.json")
    try:
        with open(cpath, encoding="utf-8") as f: cfg = json.load(f)
    except Exception:
        return 0.32
    try:
        with open(dashboard_path, encoding="utf-8") as f: dash = json.load(f)
    except Exception:
        return cfg.get("regra_padrao_pct") or 0.32
    cats = (dash.get("abas", {}).get("anual", {}).get("categoria_native") or [])
    if not cats:
        return cfg.get("regra_padrao_pct") or 0.32
    def _norm(s): return (s or "").lower().strip()
    mapa = {_norm(k): v for k, v in (cfg.get("por_categoria") or {}).items()}
    default = cfg.get("regra_padrao_pct") or 0.32
    total_rec = sum(c.get("v", 0) for c in cats)
    total_com = sum(c.get("v", 0) * mapa.get(_norm(c.get("nome")), default) for c in cats)
    if total_rec <= 0: return default
    return total_com / total_rec


# Mapa relativo ao TÍTULO do bloco:
# offset 0 = linha do título; +1..+15 = linhas de dados
# (bate com Escova: título 7, dados 8-22)
LINHAS_RELATIVAS = {
    1:  ("receita_bruta",        "(+) Receita Bruta"),
    2:  ("impostos",             "(-) Impostos (Simples 7%)"),
    3:  ("inadimplencia",        "(-) Inadimplência — não se aplica"),   # zerada no Excel em 16/09 (Rodrigo: não temos inadimplência)
    4:  ("receita_liquida",      "(=) Receita Líquida"),
    5:  ("comissoes",            "(-) Comissões"),
    6:  ("royalty",              "(-) Royalty (max 2500 ou 7%)"),
    7:  ("cmv",                  "(-) CMV/insumos 12%"),
    8:  ("marketing_local",      "(-) Marketing local mínimo"),
    9:  ("margem_contribuicao",  "(=) Margem Contribuição"),
    10: ("aluguel_iptu",         "(-) Aluguel + IPTU (rateio)"),
    11: ("trinks_sults",         "(-) Sistemas, utilidades, seguro e outros"),
    12: ("pessoal_clt",          "(-) Pessoal CLT"),
    13: ("beleza_boost",         "(-) Beleza Boost gestão"),
    14: ("midia",                "(-) Mídia"),
    15: ("ebitda",               "(=) EBITDA"),
}

# DRE do MÊS EM CURSO lado a lado (Rodrigo 02/12/2026): "o que a DRE tem com o
# faturado até o momento" × "o que o Excel projeta para o mês". As duas colunas
# saem EXATAMENTE das células do Excel — nada de reescalar no painel.
#   realizado = bloco P&L ("🟦 FAST ESCOVA" / "🟥 FAST SPA" depois da linha 120),
#               coluna do mês: receita do Trinks até hoje + custos que a DRE já aloca
#   projetado = grade do topo (bloco "DRE mensal"), coluna do mês
DRE_MES_LINHAS = [  # (id, rótulo, offset no P&L, offset na grade)
    ("receita",      "(+) Receita bruta",                 1, 1),
    ("simples",      "(−) Simples Nacional",              2, 2),
    ("comissoes",    "(−) Comissões",                     4, 5),
    ("royalty",      "(−) Royalty",                       5, 6),
    ("cmv",          "(−) CMV (estoque amortizado)",      6, 7),
    ("margem",       "(=) Margem de contribuição",        8, 9),
    ("aluguel",      "(−) Aluguel + IPTU",                9, 10),
    ("sistemas",     "(−) Sistemas, utilidades e outros", 10, 11),
    ("pessoal",      "(−) Pessoal",                       11, 12),
    ("beleza_boost", "(−) Beleza Boost",                  12, 13),
    ("midia",        "(−) Mídia",                         13, 14),
    ("ebitda",       "(=) Resultado (EBITDA)",            14, 15),
]


def _dash(caminho):
    if not os.path.exists(caminho):
        return {}
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def _dre_ate_hoje(proj, dash, chave):
    """DRE até hoje de um mês sem coluna no P&L (jan/27 em diante), ou None.

    Mesma regra do P&L: variável acompanha o faturado do Trinks, fixo entra pelos
    dias corridos. `proj` é {id: valor} da grade do Excel."""
    m = (((dash.get("abas") or {}).get("mensal") or {}).get("meta")) or {}
    # último dia fechado no histórico, o mesmo relógio do atualiza_painel.py (feriado fechado conta como dia corrido)
    dias = [d for d in ((dash.get("historico") or {}).get("dias") or {}) if d[:7] == chave]
    if not dias or str(dash.get("hoje"))[:7] != chave or m.get("realizado") is None or not m.get("dias_total") or not proj["receita"]:
        return None
    pv = m["realizado"] / proj["receita"]
    pf = int(max(dias)[8:10]) / m["dias_total"]
    var, fixo = ("simples", "comissoes", "royalty", "cmv"), ("aluguel", "sistemas", "pessoal", "beleza_boost", "midia")
    real = {"receita": m["realizado"], **{i: proj[i] * pv for i in var}, **{i: proj[i] * pf for i in fixo}}
    real["margem"] = sum(real[i] for i in ("receita",) + var)
    real["ebitda"] = real["margem"] + sum(real[i] for i in fixo)
    return real


def _dre_mes_corrente(ws, cols_meses, tit_grade, marca_pl, dash):
    """{chave, status_pl, linhas:[{id,cat,real,proj}]} do mês corrente, ou None."""
    hoje = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))
    col = next((c for c, am in cols_meses.items() if am == (hoje.year, hoje.month)), None)
    if not col:
        return None
    tit_pl = next((r for r in range(110, 200)
                   if str(ws.cell(r, 1).value or "").strip().startswith(marca_pl)), None)
    if not tit_pl:
        return None
    chave = f"{hoje.year}-{hoje.month:02d}"
    # O P&L só tem 2026: em jan/27 a mesma coluna é o "Total 2026".
    rotulo = f"{'jan fev mar abr mai jun jul ago set out nov dez'.split()[hoje.month - 1]}/{hoje.year % 100}"
    tem_pl = any(str(ws.cell(r, col).value or "").strip().lower() == rotulo for r in range(110, tit_pl))
    calc = None
    if not tem_pl:
        calc = _dre_ate_hoje({i: num(ws.cell(tit_grade + o_gr, col).value) for i, _, _, o_gr in DRE_MES_LINHAS}, dash, chave)
        if calc is None:
            print(f"[dre mês] {chave}: sem coluna no P&L e sem faturado do Trinks deste mês - DRE até hoje fica de fora")
            return None
        print(f"[dre mês] {chave}: sem coluna no P&L - DRE até hoje calculada pela grade e pelo Trinks")
    linhas = [{"id": i, "cat": rot,
               "real": round(calc[i] if calc else num(ws.cell(tit_pl + o_pl, col).value), 2),
               "proj": round(num(ws.cell(tit_grade + o_gr, col).value), 2)}
              for i, rot, o_pl, o_gr in DRE_MES_LINHAS]
    status = "" if tem_pl else "EM CURSO (real + competência estimada)"
    for r in range(110, tit_pl) if tem_pl else ():
        v = str(ws.cell(r, col).value or "").strip()
        if v.upper().startswith(("REAL", "EM CURSO", "PROJ")):
            status = v
    return {"chave": chave,
            "status_pl": status,
            "linhas": linhas}


def _dre_mes_somar(a, b):
    if not a or not b:  # uma loja só não é o consolidado
        return None
    pb = {l["id"]: l for l in b["linhas"]}
    return {"chave": a["chave"], "status_pl": a["status_pl"],
            "linhas": [{"id": l["id"], "cat": l["cat"],
                        "real": round(l["real"] + pb[l["id"]]["real"], 2),
                        "proj": round(l["proj"] + pb[l["id"]]["proj"], 2)} for l in a["linhas"]]}


MES_NUM = {
    "jan":1, "janeiro":1, "fev":2, "fevereiro":2, "mar":3, "marco":3, "março":3,
    "abr":4, "abril":4, "mai":5, "maio":5, "jun":6, "junho":6,
    "jul":7, "julho":7, "ago":8, "agosto":8, "set":9, "setembro":9,
    "out":10, "outubro":10, "nov":11, "novembro":11, "dez":12, "dezembro":12,
}


def _norm_txt(s):
    if not s: return ""
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.lower().strip()


def detectar_meses(ws):
    """Varre linha 4 (cabeçalho de meses) procurando datetime."""
    achados = {}
    for c in range(2, ws.max_column + 1):
        v = ws.cell(4, c).value
        if isinstance(v, (datetime.datetime, datetime.date)):
            achados[c] = (v.year, v.month)
    return achados


def detectar_titulo_bloco(ws, texto_alvo):
    """Procura o marcador do bloco (ex 'FAST ESCOVA' ou 'FAST SPA') nas
    primeiras colunas. Retorna a linha do título ou None."""
    alvo = _norm_txt(texto_alvo)
    # scan linhas 1-60 e colunas 1-3
    for row in range(1, 60):
        for col in range(1, 4):
            v = _norm_txt(ws.cell(row, col).value)
            if v and alvo in v and "spa" not in v.replace(alvo, "") if "escova" in alvo else alvo in v:
                # ajusta: para 'fast spa' pega match direto
                if alvo == "fast spa" and "fast spa" in v:
                    return row
                if alvo == "fast escova" and "fast escova" in v:
                    return row
    return None


def num(x):
    return float(x) if isinstance(x, (int, float)) else 0.0


def monta_mes(ws, col, ano, mes, linha_titulo, meta_mes, comissao_pct, loja_label):
    """Constrói o dict de um mês lendo as 15 linhas do bloco a partir do título."""
    v = {chave: num(ws.cell(linha_titulo + off, col).value)
         for off, (chave, _) in LINHAS_RELATIVAS.items()}

    receita_bruta   = v["receita_bruta"]
    receita_liquida = v["receita_liquida"]
    impostos   = abs(v["impostos"])
    inad       = abs(v["inadimplencia"])
    # Desde 16/09 a DRE do Excel já traz a comissão certa: mês fechado = tabela
    # oficial × produção real; projeção = premissa revisada (aba Premissas,
    # bloco 10). Antes o gerador trocava a comissão por receita × taxa ponderada
    # sobre a receita bruta inteira, o que superestimava (a tabela vale sobre
    # serviços, não sobre pacote vendido e produto).
    comissoes  = abs(v["comissoes"])
    ebitda     = v["ebitda"]
    comissao_pct = comissoes / receita_bruta if receita_bruta > 0 else comissao_pct
    royalty    = abs(v["royalty"])
    cmv        = abs(v["cmv"])
    mkt_local  = abs(v["marketing_local"])
    aluguel    = abs(v["aluguel_iptu"])
    trinks     = abs(v["trinks_sults"])
    pessoal    = abs(v["pessoal_clt"])
    beleza_bst = abs(v["beleza_boost"])
    midia      = abs(v["midia"])

    def _row(cat, real, esp=None, nota="", prov=False, extra=None):
        d = {"cat": cat, "real": real, "esp": esp if esp is not None else real,
             "nota": nota, "prov": prov}
        if extra: d.update(extra)
        return d

    # Pessoal = o que está na planilha, sem piso do painel. O piso antigo (encargos
    # 1,75, regra de 15/10) somava custo que não existe por cima da
    # regra de 02/12/2026 (encargos 1,30), que já está no Excel.
    unid_key = "spa" if "SPA" in loja_label.upper() else "escova"
    status_mes = str(ws.cell(3, col).value or "")
    pago = status_mes.upper().startswith("REAL (PAGO")
    estimado = "ESTIMATIVA" in status_mes.upper()
    sem_gerente = f"{ano}-{mes:02d}" >= CORTES["Gerente (PJ · CNPJ)"]
    gerente_painel = 0.0 if sem_gerente else min(GERENTE_UNIDADE[unid_key], pessoal)
    equipe_painel = pessoal - gerente_painel
    nota_equipe = ("pago no mês (razão XP + Stone do Spa)" + (" · parte estimada" if estimado else "")
                   if pago else "total pessoal do Excel menos gerente")

    rec = receita_bruta
    grupos = [
        {"id": "VARIAVEL", "titulo": "Custos variáveis — acompanham a venda",
         "linhas": [
             _row("Comissão sobre produção", comissoes, comissoes,
                  f"{comissao_pct*100:.1f}% da receita (tabela oficial do Trinks sobre serviços)", False,
                  {"esp_pct": round(comissao_pct, 4), "real_delta_pct": comissoes/max(rec,1)}),
             _row("Produtos e insumos (CMV)", cmv, cmv,
                  (f"estoque comprado amortizado em 12 meses · {cmv/max(rec,1)*100:.1f}% da receita"
                   if pago else f"{cmv/max(rec,1)*100:.1f}% da receita ({loja_label})"), False,
                  {"esp_pct": round(cmv/max(rec,1), 4), "real_delta_pct": cmv/max(rec,1)}),
             _row("Impostos sobre venda — Simples", impostos, impostos,
                  ("guia do DAS paga" if pago and not estimado and (ano, mes) <= (2026, 9)
                   else f"{impostos/max(rec,1)*100:.2f}% da receita · provisionado por competência".replace(".", ",", 1)),
                  not (pago and (ano, mes) <= (2026, 9)),
                  {"esp_pct": impostos/max(rec,1), "real_pct": impostos/max(rec,1)}),
             # Royalty acompanha a venda (7%), igual à margem do Excel. Até 22/12/2026
             # estava nos custos fixos e inflava o ponto de equilíbrio.
             _row("Royalty", royalty, royalty,
                  ("pago à franqueadora" if pago and not estimado
                   else "7% da receita, mínimo de R$ 2.500 por loja · provisionado"),
                  not (pago and not estimado),
                  {"esp_pct": royalty/max(rec,1), "real_delta_pct": royalty/max(rec,1)}),
         ]},
        {"id": "PESSOAL", "titulo": "Pessoal fixo — CLT + PJ",
         "linhas": [
             _row("Gerente (PJ · CNPJ)", gerente_painel, gerente_painel,
                  "sem gerente neste mês (data de saída na aba Premissas)" if sem_gerente else
                  f"R$ {gerente_painel:,.0f}/mês · parte da gerente única PJ (rateio por m² da planilha) · sem encargos"),
             _row("Recepção + limpeza + encargos", equipe_painel, equipe_painel, nota_equipe),
         ]},
        {"id": "OCUPACAO", "titulo": "Ocupação — rateio do imóvel",
         "linhas": [
             _row("Aluguel + IPTU", aluguel, aluguel,
                  "rateio 2 lojas"),
             _row("Sistemas, utilidades, seguro e outros", trinks, trinks,
                  "rateio 2 lojas · inclui saídas ainda sem natureza"),
         ]},
        {"id": "COMERCIAL", "titulo": "Comercial e franquia",
         "linhas": [
             _row("Mídia paga", midia, midia,
                  "rateio · varia por fase"),
             _row("Beleza Boost (gestão)", beleza_bst, beleza_bst,
                  f"100% {loja_label}"),
             _row("Marketing local mínimo", mkt_local, mkt_local,
                  "mínimo contratual"),
         ]},
    ]

    def soma(g, key):
        return sum((l[key] or 0.0) for l in g["linhas"])

    for g in grupos:
        g["sub_real"] = soma(g, "real")
        g["sub_esp"] = soma(g, "esp")
    gi = {g["id"]: g for g in grupos}

    var_real = gi["VARIAVEL"]["sub_real"]
    fixo_real = sum(gi[k]["sub_real"] for k in ("PESSOAL", "OCUPACAO", "COMERCIAL"))
    real_total = var_real + fixo_real
    prov = sum(l["real"] for g in grupos for l in g["linhas"] if l["prov"])

    return {
        "ano": ano, "mes": mes, "chave": f"{ano}-{mes:02d}",
        "receita_bruta": receita_bruta,
        "receita_liquida": receita_liquida,
        "receita_real": receita_bruta,
        "receita_meta": meta_mes,
        "ebitda": ebitda,
        "margem_contribuicao": v["margem_contribuicao"],
        "grupos": grupos,
        "var_real": var_real, "var_esp": var_real,
        "fixo_real": fixo_real, "fixo_esp": fixo_real,
        "custo_real": real_total, "custo_esp": real_total,
        "res_real": ebitda,
        "res_caixa": ebitda + prov,
        "provisoes_nao_debitadas": prov,
    }


def _consolidar_mes(m_esc, m_spa):
    """Soma dois meses. Se um dos lados for None (bloco vazio no Excel), usa o outro."""
    def val(a, b, key): return (a[key] if a else 0) + (b[key] if b else 0)
    ref = m_esc or m_spa
    # % da receita de cada loja [Escova, Spa]: no ritmo do mês o peso das lojas não é o
    # da meta, e aplicar o % médio fazia o consolidado não fechar com a soma das duas.
    def pct_lojas(v_esc, v_spa):
        return [v / m["receita_bruta"] if m and m["receita_bruta"] > 0 else 0.0
                for v, m in ((v_esc, m_esc), (v_spa, m_spa))]
    grupos_c = []
    for i, g_ref in enumerate(ref["grupos"]):
        g_esc = m_esc["grupos"][i] if m_esc else None
        g_spa = m_spa["grupos"][i] if m_spa else None
        linhas_c = []
        for j, l_ref in enumerate(g_ref["linhas"]):
            l_esc = g_esc["linhas"][j] if g_esc else None
            l_spa = g_spa["linhas"][j] if g_spa else None
            l = {
                "cat": l_ref["cat"],
                "real": (l_esc["real"] if l_esc else 0) + (l_spa["real"] if l_spa else 0),
                "esp":  (l_esc["esp"]  if l_esc else 0) + (l_spa["esp"]  if l_spa else 0),
                "nota": l_ref.get("nota",""),
                "prov": l_ref.get("prov", False),
            }
            for k in ("esp_pct","real_pct","real_delta_pct"):
                if k in l_ref: l[k] = l_ref[k]
            if g_ref["id"] == "VARIAVEL":
                l["pct_lojas"] = pct_lojas(l_esc["real"] if l_esc else 0, l_spa["real"] if l_spa else 0)
            linhas_c.append(l)
        grupos_c.append({
            "id": g_ref["id"], "titulo": g_ref["titulo"], "linhas": linhas_c,
            "sub_real": sum(l["real"] for l in linhas_c),
            "sub_esp":  sum(l["esp"]  for l in linhas_c),
        })
    ebitda_c = val(m_esc, m_spa, "ebitda")
    prov_c = val(m_esc, m_spa, "provisoes_nao_debitadas")
    return {
        "ano": ref["ano"], "mes": ref["mes"], "chave": ref["chave"],
        "receita_bruta":   val(m_esc, m_spa, "receita_bruta"),
        "receita_liquida": val(m_esc, m_spa, "receita_liquida"),
        "receita_real":    val(m_esc, m_spa, "receita_real"),
        "receita_meta":    val(m_esc, m_spa, "receita_meta"),
        "ebitda": ebitda_c,
        "margem_contribuicao": val(m_esc, m_spa, "margem_contribuicao"),
        "grupos": grupos_c,
        "var_real":  val(m_esc, m_spa, "var_real"),
        "var_pct_lojas": pct_lojas(m_esc["var_real"] if m_esc else 0, m_spa["var_real"] if m_spa else 0),
        "var_esp":   val(m_esc, m_spa, "var_esp"),
        "fixo_real": val(m_esc, m_spa, "fixo_real"),
        "fixo_esp":  val(m_esc, m_spa, "fixo_esp"),
        "custo_real":val(m_esc, m_spa, "custo_real"),
        "custo_esp": val(m_esc, m_spa, "custo_esp"),
        "res_real":  ebitda_c,
        "res_caixa": ebitda_c + prov_c,
        "provisoes_nao_debitadas": prov_c,
    }


def _empacotar(meses, loja_label, meta_mes, caixa_conta=0.0, a_receber_stone=0.0,
               caixa_conta_obs=None, a_receber_ate=None, caixa_ate=None):
    hoje = datetime.date.today()
    chave_hoje = f"{hoje.year}-{hoje.month:02d}"
    principal = meses.get(chave_hoje)
    if not principal or principal["receita_bruta"] == 0:
        candidatos = sorted([k for k in meses if meses[k]["receita_bruta"] > 0 and k <= chave_hoje])
        if candidatos:
            principal = meses[candidatos[-1]]
        else:
            principal = meses.get(chave_hoje) or next(iter(meses.values()))

    mes_fechado_chave = None
    for k in sorted(meses, reverse=True):
        if k < chave_hoje and meses[k]["receita_bruta"] > 0:
            mes_fechado_chave = k; break

    rec_p = principal["receita_bruta"]
    fixo_p = principal["fixo_real"]
    var_pct_p = principal["var_real"] / max(rec_p, 1)
    mc_pct_p = 1 - var_pct_p
    be_mes = fixo_p / max(mc_pct_p, 0.01)

    return {
        "gerado_em": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "baseline": hoje.isoformat(),
        "custos_ate": hoje.isoformat(),
        "mes_corrente_chave": chave_hoje if chave_hoje in meses else None,
        "mes_principal_chave": principal["chave"],
        "mes_fechado_chave": mes_fechado_chave,
        "loja": loja_label,
        "kpis": {
            "caixa_conta": caixa_conta,
            # None = nao separavel por loja (ha UMA conta corrente da holding).
            # Zero aqui mentia: dizia que o Spa nao tem dinheiro.
            "caixa_conta_obs": caixa_conta_obs,
            # Data do extrato, não a da geração: o caixa só anda quando o extrato entra.
            "caixa_ate": caixa_ate,
            "a_receber_stone": a_receber_stone,
            "a_receber_ate": a_receber_ate,
            "resultado_mes": principal["res_real"],
            "resultado_mes_caixa": principal["res_caixa"],
            "receita_mes": principal["receita_bruta"],
            "meta_mes": meta_mes,
        },
        "meses": meses,
        "resultado": {
            **principal,
            "res_esp_mesma_receita": principal["res_real"],
            "res_esp_na_meta": None,
            "be_modelo_1loja": be_mes,
            "mc_real": principal["margem_contribuicao"],
            "mc_esp": principal["margem_contribuicao"],
        },
        "premissas": {
            # lidas do mês principal da DRE (premissas revisadas em 16/09 · aba Premissas, bloco 10)
            "comissao": round(principal["grupos"][0]["linhas"][0]["real"] / rec_p, 4) if rec_p else None,
            "insumos": round(principal["grupos"][0]["linhas"][1]["real"] / rec_p, 4) if rec_p else None,
            "simples": round(principal["grupos"][0]["linhas"][2]["real"] / rec_p, 4) if rec_p else None,
            "royalty": round(principal["grupos"][0]["linhas"][3]["real"] / rec_p, 4) if rec_p else None,
            "royalty_regra": ROYALTY or None,
            "cortes": CORTES,
            "inadimplencia": 0.0,
        },
        "equilibrio": {
            "fatura_hoje": rec_p,
            "custo_fixo_mes": fixo_p,
            "cenarios": [
                {"nome": "Projetado do Excel", "comissao": None, "mc": mc_pct_p},
                {"nome": "Se comissão subir para 40%", "comissao": 0.40,
                 "mc": mc_pct_p - (0.40 - principal["grupos"][0]["linhas"][0]["real"] / max(rec_p, 1))},
            ],
        },
    }


def _data_br(txt):
    """'... (14/12/2026 20:48) ...' -> '2026-12-14'; None sem data."""
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", str(txt or ""))
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def _ler_caixa(wb):
    """Conta corrente e Reserva Stone do rodapé da Conta_XP, pelo rótulo (o rodapé anda quando o razão cresce)."""
    ws = wb["Conta_XP"]
    cc = reserva = 0.0
    ate = None
    for r in range(ws.max_row, 1, -1):
        rot = _norm_txt(ws.cell(r, 2).value)
        v = ws.cell(r, 5).value
        if not isinstance(v, (int, float)):
            continue
        if not cc and rot.startswith("conta corrente xp"):
            cc = float(v)
            ate = _data_br(ws.cell(r, 8).value)
        if not reserva and rot.startswith("stone — reserva"):
            reserva = float(v)
    return round(cc, 2), round(reserva, 2), ate


def _ler_caixa_spa(wb):
    """Conta Stone do Spa: fim do bloco "STONE SPA" da Conta_XP (stone_spa_razao.py).
    Desde 20/10/2026 o Spa gere o próprio caixa nessa conta (decisão do Rodrigo).
    Devolve (saldo da conta, Reserva, "dd/mm/aaaa hh:mm") ou None sem o bloco."""
    ws = wb["Conta_XP"]
    conta = reserva = ate = None
    for r in range(1, ws.max_row + 1):
        rot = _norm_txt(ws.cell(r, 1).value)
        v = ws.cell(r, 5).value
        if rot.startswith("saldo da conta stone spa") and isinstance(v, (int, float)):
            conta, ate = float(v), str(ws.cell(r, 2).value or "").removeprefix("em ").strip()
        elif rot.startswith("reserva stone do spa") and isinstance(v, (int, float)):
            reserva = float(v)
    if conta is None:
        return None
    return round(conta, 2), round(reserva or 0.0, 2), ate


def _detectar_titulo(ws, chaves_norm):
    """Linha do título de um bloco da DRE (ex.: '🟦 DRE FAST ESCOVA').

    Só aceita a linha se a de baixo for '(+) Receita Bruta' — o que define um
    bloco. Antes aceitava a palavra solta: em 16/09 'escova' casou com a nota
    da linha 2 ('Estrutura: Escova → Spa → Consolidado'), o gerador leu tudo
    5 linhas acima e a Escova saiu com receita zero em todos os meses.
    Chaves em ordem de prioridade: a mais específica é testada na aba inteira
    antes da seguinte.
    """
    for k in chaves_norm:
        for row in range(1, 80):
            abaixo = _norm_txt(ws.cell(row + 1, 1).value)
            if "receita bruta" not in abaixo:
                continue
            for col in range(1, 4):
                v = _norm_txt(ws.cell(row, col).value)
                if v and k in v:
                    return row
    return None


def _monitor_encargos(wb):
    """Fator de encargos CLT observado no caixa, mês a mês (monitoramento pedido
    por Rodrigo em 15/10/2026). Caixa de folha CLT + encargos + VR/VT + transporte
    (fora rescisão) dividido pelo salário bruto CLT da equipe informada. Só vale
    como medida em mês fechado com equipe estável (de out/26 em diante); o caixa
    de um mês traz parte do anterior (encargos pagos no dia 4), então olhe a média."""
    import collections
    try:
        ws = wb["Conta_XP"]
    except KeyError:
        return None
    cats = {"OPEX (Folha CLT)", "OPEX (Encargos — folha CLT)", "OPEX (VR/VT)", "OPEX (Ajuda de custo — transporte)"}
    por_mes = collections.defaultdict(float)
    for r in range(16, ws.max_row + 1):
        d, val, cat = ws.cell(r, 1).value, ws.cell(r, 4).value, ws.cell(r, 7).value
        if isinstance(d, (datetime.datetime, datetime.date)) and isinstance(val, (int, float)) and val < 0 and cat in cats:
            por_mes[f"{d.year}-{d.month:02d}"] += -val
    u = CFG.get("unidades") or {}
    brutos = (sum((u.get("escova", {}).get("recepcao_custo_mensal") or {}).get("clt_salarios_brutos") or [])
              + float((u.get("spa", {}).get("recepcao_custo_mensal") or {}).get("clt_salario_bruto") or 0)
              + float(((CFG.get("pessoal_clt") or {}).get("faxineira") or {}).get("salario_bruto") or 0))
    hoje = datetime.date.today()
    chave_hoje = f"{hoje.year}-{hoje.month:02d}"
    meses = {}
    for k in sorted(por_mes):
        if k < "2026-09":
            continue
        estavel = k >= "2026-10"
        meses[k] = {
            "caixa_folha_clt": round(por_mes[k], 2),
            "salario_bruto_clt_equipe": brutos if estavel else None,
            "fator_observado": round(por_mes[k] / brutos, 3) if (estavel and brutos) else None,
            "mes_fechado": k < chave_hoje,
            "equipe_estavel": estavel,
        }
    return {
        "fator_em_uso": FATOR_ENCARGOS_CLT,
        "salario_bruto_clt_equipe": brutos,
        "meses": meses,
        "leitura": ("fator_observado = caixa de folha CLT (folha + encargos + VR/VT + transporte, sem rescisão) "
                    "÷ salário bruto CLT da equipe. Comparar com fator_em_uso só em mês fechado. "
                    "Caixa de um mês inclui parte do anterior."),
    }


def main():
    if not os.path.exists(PAINEL):
        print(f"❌ Painel não encontrado: {PAINEL}"); sys.exit(1)
    wb = openpyxl.load_workbook(PAINEL, data_only=True)
    if "DRE" not in wb.sheetnames:
        print(f"❌ Aba 'DRE' não existe. Disponíveis: {wb.sheetnames}"); sys.exit(1)
    ws = wb["DRE"]

    pr = wb["Premissas"]
    g_total, r_esc, r_spa, roy, roy_min = (num(pr[c].value) for c in ("B118", "B82", "B83", "B79", "B80"))
    if min(g_total, r_esc, r_spa, roy, roy_min) <= 0:
        print("❌ Premissas B79/B80/B82/B83/B118 vazias ou ilegíveis: não gravo DRE pela metade."); sys.exit(1)
    GERENTE_UNIDADE["escova"] = round(g_total * r_esc, 2)
    GERENTE_UNIDADE["spa"] = round(g_total * r_spa, 2)
    for lin, rotulo, cat in ((150, "Gerente", "Gerente (PJ · CNPJ)"), (151, "Beleza Boost", "Beleza Boost (gestão)")):
        fim = pr.cell(lin, 2).value
        if not hasattr(fim, "year") or rotulo not in str(pr.cell(lin, 1).value):
            print(f"❌ Premissas B{lin} (1º mês sem {rotulo}) vazia ou fora do lugar: não gravo DRE pela metade."); sys.exit(1)
        CORTES[cat] = f"{fim.year}-{fim.month:02d}"
    ROYALTY.update(pct=roy, minimo_por_loja=roy_min)

    cols_meses = detectar_meses(ws)
    if not cols_meses:
        print("❌ Não achei cabeçalhos de mês na linha 4"); sys.exit(1)
    print(f"[dre] {len(cols_meses)} meses detectados de {min(cols_meses.values())} a {max(cols_meses.values())}")

    # Detecta início dos blocos
    linha_titulo_escova = _detectar_titulo(ws, ["fast escova", "escova"]) or 7
    linha_titulo_spa    = _detectar_titulo(ws, ["fast spa", "spa"]) or 24
    # Garante que SPA venha depois de Escova
    if linha_titulo_spa <= linha_titulo_escova:
        # scan após Escova
        for row in range(linha_titulo_escova + 16, 80):
            for col in range(1, 4):
                v = _norm_txt(ws.cell(row, col).value)
                if v and "spa" in v: linha_titulo_spa = row; break
            if linha_titulo_spa > linha_titulo_escova: break
    print(f"[dre] título Escova linha {linha_titulo_escova} · SPA linha {linha_titulo_spa}")

    # Comissão ponderada — cada unidade tem seu dashboard_data.json
    dash_escova = os.path.join(ROOT, "data", "dashboard_data.json")
    dash_spa    = os.path.join(ROOT, "data", "spa", "dashboard_data.json")
    com_escova = _load_comissoes(dash_escova)
    com_spa    = _load_comissoes(dash_spa)
    print(f"[dre] comissão Escova {com_escova*100:.2f}% · SPA {com_spa*100:.2f}%")

    # Meta de CADA mês, não a de hoje. Até 03/11/2026 todo mês recebia a meta
    # do mês corrente: quando a Escova subiu para R$ 70.000 em novembro, o
    # Financeiro passaria a medir julho a outubro com a régua nova (e, sem
    # rodar, seguia mostrando R$ 60.000 em novembro). Mesma regra do painel de
    # operação: tabela por mês vence, senão vale a meta geral. Mês anterior à
    # inauguração tem meta zero (a régua geral ali inventaria meta para loja
    # que não existia — o Spa sairia com R$ 50.000 em julho).
    def _meta_do_mes(unidade, padrao, ano, mes):
        abre = str(((CFG.get("unidades") or {}).get(unidade) or {}).get("data_inauguracao") or "")[:7]
        ym = f"{ano}-{mes:02d}"
        return 0.0 if abre and ym < abre else _meta_mensal(unidade, padrao, ym)

    # Escova
    meses_escova = {}
    for col, (ano, mes) in cols_meses.items():
        meta_m = _meta_do_mes("escova", META_MES_ESCOVA, ano, mes)
        m = monta_mes(ws, col, ano, mes, linha_titulo_escova, meta_m, com_escova, "Fast Escova")
        meses_escova[m["chave"]] = m

    # SPA
    meses_spa = {}
    for col, (ano, mes) in cols_meses.items():
        meta_m = _meta_do_mes("spa", META_MES_SPA, ano, mes)
        m = monta_mes(ws, col, ano, mes, linha_titulo_spa, meta_m, com_spa, "Fast SPA")
        meses_spa[m["chave"]] = m

    # Consolidado
    meses_cons = {k: _consolidar_mes(meses_escova.get(k), meses_spa.get(k))
                  for k in sorted(set(meses_escova) | set(meses_spa))}

    def _print_resumo(nome, meses):
        print(f"\n[{nome}] Resumo por mês:")
        print(f"  {'MÊS':<10} {'RECEITA':>12} {'CUSTOS':>12} {'EBITDA':>12}")
        for k in sorted(meses):
            m = meses[k]
            if m["receita_bruta"] > 0 or m["custo_real"] > 0:
                print(f"  {k:<10} {m['receita_bruta']:>12,.2f} {m['custo_real']:>12,.2f} {m['res_real']:>12,.2f}")

    _print_resumo("escova", meses_escova)
    _print_resumo("spa",    meses_spa)
    _print_resumo("consol", meses_cons)

    # Empacotar e salvar
    # Caixa lido do rodapé da Conta_XP pelo rótulo (antes: fixo no código com os valores de 28/08).
    # A comissão NÃO é mais sobrescrita pela taxa ponderada: a DRE já traz a real/revisada.
    caixa_cc, reserva_stone, caixa_ate = _ler_caixa(wb)

    # "a receber" é o que a Stone ainda vai liquidar (vem do extrato processado),
    # não a Reserva aplicada. Cada loja tem o SEU extrato: até 20/10/2026 só o da
    # Escova era lido, e o Spa saía com R$ 0,00 no DRE -- o que o painel já
    # desmentia na mesma tela, porque o card lê o extrato direto. Zero não era
    # conta vazia, era número que ninguém foi buscar.
    def _a_receber(caminho):
        try:
            with open(caminho, encoding="utf-8") as fh:
                nc = ((json.load(fh).get("stone") or {}).get("nao_conciliado") or {})
            return round(float(nc.get("a_receber_d30") or 0.0), 2), nc.get("a_receber_ate") or nc.get("extrato_cobre_ate")
        except (OSError, ValueError):
            return 0.0, None

    a_receber, a_receber_ate = _a_receber(dash_escova)
    a_receber_spa, a_receber_spa_ate = _a_receber(dash_spa)

    d_escova = _empacotar(meses_escova, "FAST ESCOVA LIMÃO", META_MES_ESCOVA,
                          caixa_conta=caixa_cc, a_receber_stone=a_receber,
                          a_receber_ate=a_receber_ate, caixa_ate=caixa_ate)

    # Caixa do Spa é None, não zero: existe UMA conta corrente da holding, e o
    # saldo dela aparece inteiro na Escova. Separar por loja não é possível com
    # uma conta só -- e dizer "R$ 0,00" fazia o card afirmar que o Spa está sem
    # dinheiro. Mesma família do rótulo que contradizia a própria coluna.
    # Desde 20/10/2026 o Spa tem caixa próprio: a conta Stone do Spa recebe e
    # paga comissões, recepção e Beleza Boost do Spa (bloco STONE SPA da Conta_XP).
    # Mesmo critério da Escova: só a conta, a Reserva Stone fica à parte.
    spa_cx = _ler_caixa_spa(wb)
    if spa_cx:
        caixa_spa = spa_cx[0]
        caixa_spa_ate = _data_br(spa_cx[2])
        obs_spa = (f"conta Stone do Spa · extrato até {spa_cx[2]} · "
                   f"Reserva Stone R$ {spa_cx[1]:,.2f} à parte").replace(",", "X").replace(".", ",").replace("X", ".")
    else:
        caixa_spa_ate = None
        caixa_spa, obs_spa = None, "bloco STONE SPA ainda não gravado na Conta_XP"
    d_spa = _empacotar(meses_spa, "FAST SPA LIMÃO", META_MES_SPA,
                       caixa_conta=caixa_spa, a_receber_stone=a_receber_spa,
                       caixa_conta_obs=obs_spa,
                       a_receber_ate=a_receber_spa_ate, caixa_ate=caixa_spa_ate)
    # Pré-abertura é uma data, não um estado fixo: o Spa abriu em 25/09/2026 e a
    # marca continuava ligada, com número real no payload — a auditoria de
    # coerência acusava a contradição (30/09).
    _abre = ((CFG.get("unidades") or {}).get("spa") or {}).get("data_inauguracao")
    _hoje = datetime.date.today().isoformat()
    _aberta = bool(_abre) and _hoje >= str(_abre)[:10]
    d_spa["_pre_abertura"] = not _aberta
    d_spa["_data_inauguracao"] = _abre
    d_spa["_fonte_receita"] = ("Painel: receita real do Trinks nos meses fechados e projeção da DRE nos demais."
                               if _aberta else "Projeção Excel (Rodrigo) — Spa ainda não abriu.")

    # O a-receber do consolidado é a soma dos dois extratos (antes vinha só da
    # Escova, e a holding reportava R$ 8.435,50 a menos). O caixa, sim, é o da
    # conta única -- não é soma, é a mesma conta.
    d_cons = _empacotar(meses_cons, "FAST LIMÃO CONSOLIDADO", META_MES_ESCOVA + META_MES_SPA,
                        caixa_conta=round(caixa_cc + (caixa_spa or 0.0), 2),
                        caixa_conta_obs=(f"conta XP + conta Stone do Spa" if caixa_spa is not None else None),
                        caixa_ate=min((d for d in (caixa_ate, caixa_spa_ate) if d), default=None),
                        a_receber_stone=round(a_receber + a_receber_spa, 2),
                        a_receber_ate=min([d for d in (a_receber_ate, a_receber_spa_ate) if d] or [None])
                                      if (a_receber_ate or a_receber_spa_ate) else None)
    d_cons["premissas"]["comissao"] = (round(sum(m["grupos"][0]["linhas"][0]["real"] for m in [meses_cons.get(d_cons["mes_principal_chave"])] if m) / max(d_cons["resultado"]["receita_real"], 1), 4)
                                       if d_cons.get("mes_principal_chave") in meses_cons else d_escova["premissas"]["comissao"])

    d_cons["monitor_encargos"] = _monitor_encargos(wb)

    dm_e = _dre_mes_corrente(ws, cols_meses, linha_titulo_escova, "🟦 FAST ESCOVA", _dash(dash_escova))
    dm_s = _dre_mes_corrente(ws, cols_meses, linha_titulo_spa, "🟥 FAST SPA", _dash(dash_spa))
    d_escova["dre_mes_corrente"], d_spa["dre_mes_corrente"] = dm_e, dm_s
    d_cons["dre_mes_corrente"] = _dre_mes_somar(dm_e, dm_s)
    if d_cons["dre_mes_corrente"]:
        _l = {l["id"]: l for l in d_cons["dre_mes_corrente"]["linhas"]}
        print(f"[dre mês] {d_cons['dre_mes_corrente']['chave']} · receita até hoje "
              f"R$ {_l['receita']['real']:,.2f} × projetada R$ {_l['receita']['proj']:,.2f} · "
              f"resultado R$ {_l['ebitda']['real']:,.2f} × R$ {_l['ebitda']['proj']:,.2f}")

    # Estoque (Rodrigo 27/10/2026): compra de material não é CAPEX nem despesa.
    # Se a leitura quebrar, o bloco vai com o erro em vez de sumir — a
    # auditoria de coerência acusa as duas coisas.
    try:
        import estoque as _estoque
        est = _estoque.ler(wb, regra_amortizacao=(CFG.get("estoque") or {}).get("amortizacao"))
    except Exception as exc:  # noqa: BLE001
        est = {u: {"status": "erro_leitura", "erro": f"{type(exc).__name__}: {exc}"}
               for u in ("escova", "spa", "consolidado")}
    d_escova["estoque"], d_spa["estoque"], d_cons["estoque"] = est["escova"], est["spa"], est["consolidado"]
    print(f"[estoque] {est['consolidado'].get('status')} · compras "
          f"R$ {est['consolidado'].get('compras', {}).get('total', 0):,.2f}")

    for path, payload, tag in [
        (OUT_ESCOVA, d_escova, "escova"),
        (OUT_SPA,    d_spa,    "spa"),
        (OUT_CONS,   d_cons,   "consolidado"),
    ]:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # Só a hora mudou: não regrava, senão cada rodada da noite viraria um commit.
        try:
            with open(path, encoding="utf-8") as f:
                igual = {**json.load(f), "gerado_em": None} == {**json.loads(json.dumps(payload)), "gerado_em": None}
        except (OSError, ValueError):
            igual = False
        if not igual:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)
        p = payload["resultado"]
        print(f"\n✓ [{tag}] gerado: {path}")
        print(f"    {len(payload['meses'])} meses · principal: {p['chave']} (R$ {p['receita_bruta']:,.2f})")


if __name__ == "__main__":
    main()
