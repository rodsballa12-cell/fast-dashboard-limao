r"""Refresh completo do dashboard para GitHub Actions.

Puxa dados frescos da API Trinks e grava data/dashboard_data.json.
Não depende de xlsx pré-existentes — faz extract, calcula agregações e escreve JSON direto.

Multi-unidade: seleciona qual unidade rodar via env TRINKS_UNIT ou arg --unidade.
Cada unidade tem seu par de credenciais (TRINKS_API_KEY_<UNIT>, TRINKS_ESTABELECIMENTO_ID_<UNIT>).
Compat: se TRINKS_API_KEY (sem sufixo) existir e TRINKS_UNIT nao definido, roda ESCOVA (comportamento antigo).

Requer:
  Escova:  TRINKS_API_KEY (ou TRINKS_API_KEY_ESCOVA), TRINKS_ESTABELECIMENTO_ID (ou ..._ESCOVA)
  SPA:     TRINKS_API_KEY_SPA, TRINKS_ESTABELECIMENTO_ID_SPA
"""
from __future__ import annotations

import json
import os
import sys
import time
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

BASE_URL = "https://api.trinks.com"
MIN_INTERVAL = 1.05
# META_MENSAL default (Escova) — sobrescrito abaixo pelo config por unidade
META_MENSAL = 60000
DIAS_OP_MES = 26
DOW_NOMES = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

# --- Multi-unidade: escolhida via arg CLI ou env TRINKS_UNIT (default escova) ---
_argv = sys.argv[1:]
UNIT = "escova"
if "--unidade" in _argv:
    UNIT = _argv[_argv.index("--unidade") + 1].lower()
elif os.environ.get("TRINKS_UNIT"):
    UNIT = os.environ["TRINKS_UNIT"].lower()
UNIT_SUBDIR = "" if UNIT == "escova" else f"{UNIT}/"

REPO_ROOT = Path(__file__).resolve().parent.parent
# Dados por-unidade (Escova = raiz de data/, SPA = data/spa/, etc)
DATA_UNIT = REPO_ROOT / "data" / UNIT_SUBDIR.rstrip("/") if UNIT_SUBDIR else REPO_ROOT / "data"
DATA_UNIT.mkdir(parents=True, exist_ok=True)
OUT_JSON = DATA_UNIT / "dashboard_data.json"
CLIENTES_CACHE = DATA_UNIT / "clientes_detalhes.json"
PROF_CACHE = DATA_UNIT / "profissionais_cache.json"
CLIENTES_LISTA_CACHE = DATA_UNIT / "clientes_lista_cache.json"
SERV_CACHE = DATA_UNIT / "servicos_cache.json"
AGEND_DET_CACHE = DATA_UNIT / "agend_detail_cache.json"
# Config e regras de comissao sao SHARED (mesma franqueadora)
CONFIG_JSON = REPO_ROOT / "data" / "config.json"
# Stone extrato por-unidade. NAO existe fallback para o arquivo da Escova: um
# extrato descreve UMA conta, e o que nao esta nele nao e divergencia, e outra
# loja. O fallback existia como "cai gracioso se ausente" e ficou inofensivo
# enquanto o SPA nao faturava. Quando o SPA abriu (25/09/2026) ele passou a
# conciliar o dinheiro da Escova contra as vendas do SPA: 130 creditos sem par,
# R$ 16.328 anunciados como "nao conciliado" que eram simplesmente da outra
# loja. E o consolidado somava os dois blocos identicos — 890 lancamentos onde
# ha 445, e taxa de PIX de 1,286 (0,643 + 0,643).
# Sem arquivo proprio a unidade fica SEM bloco Stone, que e a leitura honesta.
STONE_CSV = DATA_UNIT / "stone_extrato.csv"

# TTLs de cache (economia de API)
TTL_PROF_HORAS = 24 * 7   # profs quase nunca mudam
TTL_CLI_LISTA_HORAS = 24  # lista básica de clientes (só id/nome/tel) — 1×/dia suficiente
# CATALOGO: 24h, nao 7 dias (18/10/2026).
# "Catalogo muda raro" era verdade enquanto ninguem estava corrigindo preco.
# Em 18/10 o Rodrigo foi atualizar cinco cadastros no Trinks e eu nao tinha
# como conferir: o cache da Escova era de 15/10 e so releria em 22/10. Tive de
# apagar os arquivos de cache a mao e disparar a rotina — duas vezes no mesmo
# dia. Conferencia que depende de alguem lembrar de limpar cache nao e
# conferencia.
# Custa duas chamadas por dia (cota de 10.000/mes, uso em ~1.500) e faz
# qualquer mudanca de preco aparecer no painel no dia seguinte.
TTL_CATALOGO_HORAS = 24
TTL_AGEND_DET_HORAS = 72     # detalhe cancelado (quem/quando) não muda após 3d

# TIMEZONE: todo o pipeline opera em Brasília (UTC-3, sem DST desde 2019).
# Container do GitHub Actions roda em UTC, então nunca usar date.today() ou
# datetime.now() sem timezone — sempre datetime.now(BRT).
BRT = timezone(timedelta(hours=-3))


def parse_trinks_dt(s):
    """Parse defensivo de dataHoraInicio do Trinks.

    Hoje Trinks retorna ISO naive tipo "2026-08-22T17:32:00" (BRT local).
    Se um dia mudar pra vir com 'Z' ou '+00:00' (UTC), converte pra BRT antes
    de devolver — protege .date(), .hour, comparações etc contra shift de 3h
    silencioso. Aceita None e retorna None.
    """
    if not s:
        return None
    dt = datetime.fromisoformat(s.replace("Z", "+00:00")) if isinstance(s, str) else s
    if dt.tzinfo is not None:
        # veio com timezone → converte pra BRT e joga fora o tzinfo
        # (código atual assume naive-BRT em todas as comparações)
        dt = dt.astimezone(BRT).replace(tzinfo=None)
    return dt

# Config da loja (cadeiras físicas, horas de operação, mapping serviço→cadeira)
try:
    _cfg = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
except Exception:
    _cfg = {}
_unit_cfg = (_cfg.get("unidades") or {}).get(UNIT) or {}
# META_MENSAL por unidade (le do config.unidades.<UNIT>.meta_mensal).
# Fallback pro default de 60000 (Escova) se ausente.
try:
    _meta_unit = _unit_cfg.get("meta_mensal")
    if _meta_unit:
        META_MENSAL = float(_meta_unit)
except Exception:
    pass  # META_MENSAL fica com o default 60000
# Overrides POR MES: se config tem meta_mensal_por_mes[YYYY-MM], vence sobre
# META_MENSAL geral. Usado quando a meta muda de mes a mes (ex: SPA cresce
# 20/30/40/50k set→dez). Chaves comecando com _ sao descrição, ignoradas.
META_MENSAL_POR_MES = {}
try:
    _por_mes = _unit_cfg.get("meta_mensal_por_mes") or {}
    for _k, _v in _por_mes.items():
        if not _k.startswith("_") and isinstance(_v, (int, float)):
            META_MENSAL_POR_MES[_k] = float(_v)
except Exception:
    pass
# META_MENSAL_BASE guarda a meta geral ANTES do override do mes corrente.
# Sem ela, o historico por mes (`abas.anual.meses`) atribuia a meta DE HOJE a
# todo mes passado sem override: numa unidade cuja meta sobe de mes a mes, um
# mes antigo apareceria com a regua de hoje.
META_MENSAL_BASE = META_MENSAL
# Sobrescreve META_MENSAL pelo override do mes corrente (se existir)
try:
    _hoje_key = datetime.now(BRT).strftime("%Y-%m")
    if _hoje_key in META_MENSAL_POR_MES:
        META_MENSAL = META_MENSAL_POR_MES[_hoje_key]
        print(f"[meta] mes corrente {_hoje_key} · override META_MENSAL = R${META_MENSAL:.2f}")
except Exception:
    pass
# SUPER META do mês (acima da meta): config.unidades.<U>.super_meta_mensal_por_mes[YYYY-MM].
# Ausente = sem super meta no mês. Não altera a meta; só aparece ao lado dela.
SUPER_META_MENSAL = None
try:
    _sm = (_unit_cfg.get("super_meta_mensal_por_mes") or {}).get(datetime.now(BRT).strftime("%Y-%m"))
    if isinstance(_sm, (int, float)):
        SUPER_META_MENSAL = float(_sm)
        print(f"[meta] super meta do mes = R${SUPER_META_MENSAL:.2f}")
except Exception:
    pass
# Cadeiras/salas: primeiro tenta config da unidade, depois global (Escova legacy)
CADEIRAS_FIS = _unit_cfg.get("cadeiras") or _cfg.get("cadeiras") or {"cabelo": 5, "maquiagem": 3, "unhas": 6}
HORAS_OPERACAO_DIA = _cfg.get("horas_operacao_dia", 12)
# Jornada de operação por dow (0=seg .. 6=dom). Default: 12h seg-sáb, 0 dom.
_horas_dow_cfg = _cfg.get("horas_operacao_por_dow") or {}
HORAS_POR_DOW = {i: float(_horas_dow_cfg.get(str(i), HORAS_OPERACAO_DIA if i < 6 else 0)) for i in range(7)}
# Data em que a loja passou (ou passará) a operar aos domingos. Se None ou futuro, dom = fechado.
_dom_ini_str = _cfg.get("data_inicio_domingo")
DATA_INICIO_DOM = date.fromisoformat(_dom_ini_str) if _dom_ini_str else None
# Feriados operam 9h-15h (6h · igual domingo). Datas ISO ausentes = dia normal.
_feriados_cfg = (_cfg.get("feriados_6h") or {}).get("datas") or []
FERIADOS_6H = {date.fromisoformat(s) for s in _feriados_cfg if isinstance(s, str)}
HORAS_FERIADO = float((_cfg.get("feriados_6h") or {}).get("horas", 6))
# Keywords de classificacao serviço→cadeira: primeiro unidade, depois global
CADEIRA_KEYWORDS = _unit_cfg.get("cadeira_por_servico_keywords") or _cfg.get("cadeira_por_servico_keywords") or {}
# Nome da cadeira "default" pra quando a unidade tem so 1 tipo (SPA: 'sala' pra tudo).
# Se definido, TODO servico cai nesse tipo (curto-circuito de CADEIRA_KEYWORDS).
CADEIRA_UNICA = _unit_cfg.get("cadeira_unica")
# Data de inauguracao: dias antes disso não operam (bloqueia meta em dias que nem existiam)
_data_inaug_str = _unit_cfg.get("data_inauguracao")
DATA_INAUGURACAO = date.fromisoformat(_data_inaug_str) if _data_inaug_str else None
# Dias em que a loja nao abriu: zero hora na capacidade da ocupacao (meta nao muda).
DIAS_FECHADOS = {date.fromisoformat(x) for x in (_unit_cfg.get("dias_fechados") or [])}
# Sub-categorizacao paralela ao Trinks (SPA: quebra 'Corporal' em Massagem/Drenagem/etc).
# Cada regra: {nome, keywords[]}. Ordem importa — primeira que casa vence. Servico sem
# match cai na categoria Trinks original (fallback conservador).
_subcat_cfg = (_unit_cfg.get("subcategorias") or {}).get("regras") or []
SUBCATEGORIAS_REGRAS = []
if _subcat_cfg:
    import unicodedata as _uni
    def _norm_kw(s):
        return "".join(ch for ch in _uni.normalize("NFKD", str(s or "").upper()) if not _uni.combining(ch))
    for _r in _subcat_cfg:
        SUBCATEGORIAS_REGRAS.append({
            "nome": _r.get("nome") or "?",
            "keywords_norm": [_norm_kw(k) for k in (_r.get("keywords") or []) if k]
        })


def _reclassifica_servico(nome_serv, cat_original):
    """Se SUBCATEGORIAS_REGRAS estiver definida, procura keyword no nome do servico
    e retorna a subcategoria; senao retorna cat_original (comportamento atual)."""
    if not SUBCATEGORIAS_REGRAS or not nome_serv:
        return cat_original
    import unicodedata as _uni
    n = "".join(ch for ch in _uni.normalize("NFKD", nome_serv.upper()) if not _uni.combining(ch))
    for r in SUBCATEGORIAS_REGRAS:
        for kw in r["keywords_norm"]:
            if kw in n:
                return r["nome"]
    return cat_original  # sem match → mantem categoria original


def horas_no_dia(d: date) -> float:
    """Jornada em horas para a data d. Feriados listados = HORAS_FERIADO (6h);
    caso contrario, HORAS_POR_DOW[weekday]. Domingo antes de DATA_INICIO_DOM = 0.
    Dias antes de DATA_INAUGURACAO da unidade tambem = 0."""
    if d in DIAS_FECHADOS:
        return 0
    if DATA_INAUGURACAO and d < DATA_INAUGURACAO:
        return 0.0
    if d in FERIADOS_6H:
        return HORAS_FERIADO
    if d.weekday() == 6:
        if DATA_INICIO_DOM is None or d < DATA_INICIO_DOM:
            return 0.0
    return HORAS_POR_DOW[d.weekday()]


# NOTA: rateio de meta pro mes inaugural foi DESATIVADO em 28/09/2026.
# Rodrigo pediu: "20k para o mes de setembro, nao rateado" (mesmo em 6 dias
# operacionais de 26 no mes normal). Prefere ver meta cheia definida por ele
# no config. Setembro SPA = R$ 20k (cheia), out 30k, nov 40k, dez 50k — todos
# via meta_mensal_por_mes acima. Se um dia quiser rateio automatico de novo,
# basta reativar aqui.

# === METAS DA FRANQUEADORA (fixas, por categoria) ===
# Franqueadora define meta MENSAL por recepcionista pra 3 categorias específicas.
# Multiplicamos por N recepcionistas pra chegar no total da loja. O resto do
# META_MENSAL (60k) vai pra "serviços gerais" (escova + demais serviços que não
# são Fast Retoque). "Fast Retoque" é serviço com meta SEPARADA (não vai no bolo).
_metas_fr = _cfg.get("metas_franqueadora") or {}
N_RECEPCIONISTAS = int(_metas_fr.get("recepcionistas") or 1)
_por_rec = _metas_fr.get("por_recepcionista_mensal") or {}
METAS_CATEGORIA_MENSAL = {k: float(v) * N_RECEPCIONISTAS for k, v in _por_rec.items()}
# servicos_gerais = META_MENSAL - (pacotes + fast_retoque + produtos)
_subtotal_franq = sum(METAS_CATEGORIA_MENSAL.values())
FAST_RETOQUE_KEYWORDS = [k.upper() for k in (_metas_fr.get("fast_retoque_keywords") or ["RETOQUE"])]


def is_fast_retoque(nome_servico: str) -> bool:
    if not nome_servico: return False
    n = nome_servico.upper()
    return any(kw in n for kw in FAST_RETOQUE_KEYWORDS)


def opera_no_dia(d: date) -> bool:
    """True se a loja opera nesse dia (respeita inicio de domingo e feriados)."""
    return horas_no_dia(d) > 0


def dias_operacionais_no_mes(ano: int, mes: int) -> int:
    ultimo = monthrange(ano, mes)[1]
    return sum(1 for d in range(1, ultimo + 1) if opera_no_dia(date(ano, mes, d)))


def classificar_cadeira(nome_serv):
    """Retorna o tipo de cadeira/sala pelo nome do serviço.
    Se a unidade tem CADEIRA_UNICA definida (SPA=sala), TODO servico cai nesse tipo.
    Senao usa CADEIRA_KEYWORDS. Fallback: 'outro'."""
    if CADEIRA_UNICA:
        return CADEIRA_UNICA
    if not nome_serv: return "outro"
    n = nome_serv.upper()
    for tipo, kws in CADEIRA_KEYWORDS.items():
        for kw in kws:
            if kw.upper() in n:
                return tipo
    return "outro"


class QuotaExhaustedError(RuntimeError):
    """Cota mensal Trinks esgotada. Retry inútil até virar mês — degrada com graça."""
    pass


class Trinks:
    def __init__(self):
        # Resolve credenciais por unidade. Escova aceita sufixo _ESCOVA ou legacy sem sufixo.
        suf = UNIT.upper()
        api_key = os.environ.get(f"TRINKS_API_KEY_{suf}")
        eid = os.environ.get(f"TRINKS_ESTABELECIMENTO_ID_{suf}")
        if UNIT == "escova":
            api_key = api_key or os.environ.get("TRINKS_API_KEY")
            eid = eid or os.environ.get("TRINKS_ESTABELECIMENTO_ID")
        if not api_key or not eid:
            raise SystemExit(
                f"[github_refresh] unidade={UNIT}: faltam credenciais "
                f"(TRINKS_API_KEY_{suf} + TRINKS_ESTABELECIMENTO_ID_{suf}). "
                f"Setar como GH Secrets antes de rodar."
            )
        # User-Agent: alguns WAFs bloqueiam requests sem UA (retornando 500 em vez de 403)
        self.headers = {
            "X-Api-Key": api_key,
            "estabelecimentoId": eid,
            "Accept": "application/json",
            "User-Agent": "FAST-Dashboard-Limao/1.0 (+https://github.com/rodsballa12-cell/fast-dashboard-limao)",
        }
        self.s = requests.Session()
        self._last = 0.0

    def _throttle(self):
        dt = time.time() - self._last
        if dt < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - dt)
        self._last = time.time()

    def get(self, path, params=None, retries=6):
        url = BASE_URL + path
        last_status = None
        for i in range(retries):
            self._throttle()
            try:
                r = self.s.get(url, headers=self.headers, params=params, timeout=45)
            except requests.exceptions.RequestException as e:
                # Timeout/conexão — backoff exponencial (2, 4, 8, 16, 32, 64s)
                delay = 2 ** (i + 1)
                print(f"[trinks] {path} tentativa {i+1}/{retries} · {type(e).__name__}: {e} · aguarda {delay}s")
                time.sleep(delay)
                continue
            last_status = r.status_code
            if r.status_code == 429:
                # 429 pode ser rate-limit por segundo (backoff resolve) OU cota mensal
                # esgotada (backoff não resolve, só desperdiça GH minutes). Duas tentativas
                # rápidas — se ainda 429, propaga QuotaExhaustedError pro caller decidir.
                if i >= 1:
                    raise QuotaExhaustedError(f"429 persistente em {path} — provavelmente cota mensal esgotada")
                delay = 10 * (i + 1)
                print(f"[trinks] {path} 429 rate-limit · aguarda {delay}s (tentativa {i+1}/2)")
                time.sleep(delay); continue
            if 500 <= r.status_code < 600:
                # Log corpo da resposta na PRIMEIRA tentativa pra revelar o que Trinks retorna
                if i == 0:
                    body_preview = (r.text or "")[:500].replace("\n", " ")
                    print(f"[trinks] {path} {r.status_code} · body: {body_preview!r}")
                delay = 10 * (i + 1)
                print(f"[trinks] {path} {r.status_code} · aguarda {delay}s")
                time.sleep(delay); continue
            if r.status_code == 404:
                return {"data": [], "totalPages": 0}
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"Falha após {retries}: {url} (último status: {last_status})")

    def paginate(self, path, params=None):
        params = dict(params or {}); params.setdefault("pageSize", 100)
        page = 1
        while True:
            params["page"] = page
            p = self.get(path, params)
            data = p.get("data", [])
            if not data: return
            for it in data: yield it
            if page >= (p.get("totalPages") or 1): return
            page += 1

    def consumo(self):
        # Não-fatal: se o endpoint de cota falhar, retornar estrutura vazia
        # em vez de matar o pipeline inteiro (só telemetria).
        try:
            return self.get("/v1/consumo")
        except Exception as e:
            print(f"[consumo] falhou (não-fatal): {e}")
            return {"plano": "desconhecido", "cotaTotal": 0, "totalUtilizado": 0, "saldoRestante": 0}


def brl_round(v): return round(float(v or 0), 2)


# Categorias de servico que apareceram sem taxa de comissao cadastrada e
# cairam na regra padrao. Preenchido por `_taxa_cat` dentro de `analisar()`,
# lido por `main()` ao montar o payload. Ver o comentario em `_taxa_cat`.
CATS_SEM_TAXA: dict[str, str] = {}
# A regra padrao que o `_taxa_cat` aplica quando a categoria nao esta mapeada.
# Tambem de modulo, e pelo mesmo motivo: quem escreve e `analisar()`, quem le
# e `main()`. O scripts/checa_nomes.py pegou este aqui — era o SEGUNDO erro de
# escopo do mesmo conserto, e o refresh teria quebrado de novo.
TAXA_PADRAO: list[float] = [0.30]


# Venda agregada (reuniao com o comercial da franquia, 15/12/2026): das visitas
# com o servico principal, quantas levaram um servico da categoria agregada no
# mesmo dia. Escova: meta da franquia 40% (Rodrigo, 15/12). Spa: sem meta.
# Credito vai para quem fez o servico principal.
AGREGACAO = {
    "escova": {"principal": {"ESCOVA"}, "agregado": {"TRATAMENTO"},
               "fora": ("ADICIONAL", "FAST LAVAGEM", "INCLUIDO"),
               "rotulo_principal": "escova", "rotulo_agregado": "tratamento", "meta_pct": 40},
    # Spa separado em massagem e facial (Rodrigo, 15/12): cada visita numa linha só.
    "spa": {"principal": {"CORPORAL"}, "agregado": {"ADICIONAIS"},
            "fora": ("ADICIONAL PACOTE",),
            "rotulo_principal": "massagem", "rotulo_agregado": "adicional", "meta_pct": None},
    # Unha (Rodrigo, 15/12): mãos/pés que levou velaterapia, gel, blindagem,
    # plástica ou francesinha. Sem meta da franquia ainda.
    "escova_unha": {"principal": set(), "agregado": set(), "fora": ("RETIRADA",),
                    "principal_nomes": {"MÃOS", "PÉS", "PÉS E MÃOS"},
                    "agregado_tem": ("VELATERAPIA", "GEL", "BLINDAGEM", "PLÁSTICA", "FRANCESINHA"),
                    "rotulo_principal": "mãos ou pés", "rotulo_agregado": "adicional de unha", "meta_pct": None},
    # Facial do Spa (Rodrigo, 15/12): limpeza/facial que levou adicional
    # (máscara de LED, spa dos lábios etc.). Sem meta da franquia ainda.
    "spa_facial": {"principal": {"FACIAL"}, "agregado": {"ADICIONAIS"}, "fora": ("ADICIONAL PACOTE",),
                   "rotulo_principal": "facial", "rotulo_agregado": "adicional", "meta_pct": None},
}
# Quais regras rodam em cada loja.
AGREGACAO_POR_LOJA = {"escova": ("escova", "escova_unha"), "spa": ("spa", "spa_facial")}


def calc_agregacao(fin, servicos_catg, regra):
    """fin = agendamentos finalizados do periodo; servicos_catg = id -> categoria."""
    if not servicos_catg:
        print("[agregacao] AVISO: catalogo de servicos vazio; card Venda agregada sem dados")
    def _tipo(a):
        s = a.get("servico") or {}
        nome = (s.get("nome") or "").upper()
        if any(f in nome for f in regra["fora"]):
            return None
        if nome in regra.get("principal_nomes", ()):
            return "p"
        if any(t in nome for t in regra.get("agregado_tem", ())):
            return "a"
        cat = (servicos_catg.get(s.get("id")) or "").upper()
        return "p" if cat in regra["principal"] else ("a" if cat in regra["agregado"] else None)

    visitas = defaultdict(list)
    for a in fin:
        cid = (a.get("cliente") or {}).get("id")
        if cid is not None and a.get("dataHoraInicio"):
            visitas[(cid, a["dataHoraInicio"][:10])].append(a)
    prof = defaultdict(lambda: [0, 0]); mes = defaultdict(lambda: [0, 0]); agreg = Counter()
    for (_, dia), itens in visitas.items():
        princ = sorted((i for i in itens if _tipo(i) == "p"), key=lambda i: i["dataHoraInicio"])
        if not princ:
            continue
        ag = [i for i in itens if _tipo(i) == "a"]
        nome = ((princ[0].get("profissional") or {}).get("nome") or "").strip().title() or "—"
        for alvo in (prof[nome], mes[dia[:7]]):
            alvo[0] += 1; alvo[1] += bool(ag)
        agreg.update(i["servico"]["nome"] for i in ag)
    _l = lambda d: [{"nome": k, "n": n, "c": c} for k, (n, c) in d.items()]
    return {
        "rotulo_principal": regra["rotulo_principal"], "rotulo_agregado": regra["rotulo_agregado"],
        "meta_pct": regra["meta_pct"],
        "visitas": sum(n for n, _ in mes.values()), "com_agregado": sum(c for _, c in mes.values()),
        "por_prof": sorted(_l(prof), key=lambda x: -x["n"]),
        "por_mes": sorted(_l(mes), key=lambda x: x["nome"]),
        "agregados_top": [{"nome": k, "n": v} for k, v in agreg.most_common(8)],
    }


def analisar(agend, transac, ini: date, fim: date):
    """Retorna dict com kpis, categorias, hora_abs, dow, ranking_prof, ranking_serv, meios_pagamento, por_dia_mes, rentabilidade_hora, clientes_top."""
    ag = [a for a in agend if a.get("dataHoraInicio") and ini <= parse_trinks_dt(a["dataHoraInicio"]).date() <= fim]
    fin = [a for a in ag if (a.get("status") or {}).get("nome") == "Finalizado"]
    canc = [a for a in ag if (a.get("status") or {}).get("nome") == "Cancelado"]
    em_at = [a for a in ag if (a.get("status") or {}).get("nome") == "Em atendimento"]

    # venda conta na data de REFERENCIA, como no relatorio do Trinks (01/12/2026)
    tr = [t for t in transac if (t.get("dataReferencia") or t.get("dataHora"))
          and ini <= data_da_venda(t).date() <= fim]

    # TOTAL RECEBIDO TRINKS (bate EXATO com Relatorio Movimentacoes Financeiras).
    # Formula validada 27/10/2026 com screenshot detalhado:
    #   Total Recebido = Servicos + Produtos + Pacotes + Clube
    #                    + Vale-Presente + Credito Cliente (entradas de saldo)
    #                    + Pre-Pago (negativo quando consumo)
    #                    - Descontos
    # Escova out/26: 41.026 + 297 + 7.313 + (710 CC - 450 Pre) - 307 = 48.589 ✓
    # Qtde Atendimentos com pagamento = transacoes com Total Recebido > 0
    # (exclui "Cliente utilizou pacote" cujo Total=0, igual o Trinks faz)
    # Ticket Medio = Total Recebido / Qtde Atendimentos com pagamento
    #              = 48.589 / 359 = R$ 135,35 ✓
    def _total_recebido_trinks(_t):
        # Servicos no Trinks usam .preco (nao valorUnitario). Validado via
        # mesma logica em analisar() linha ~566: "preco_s = float(s.get('preco')
        # or 0); serv_v += preco_s". Produtos e pacotes usam valorUnitario * q.
        _serv = sum(float(_s.get("preco") or 0) for _s in (_t.get("servicos") or []))
        _prod = sum(float(_p.get("valorUnitario") or 0) * int(_p.get("quantidade") or 1)
                    for _p in (_t.get("produtos") or []))
        _pac = sum(float(_p.get("valorUnitario") or 0) * int(_p.get("quantidade") or 1)
                   for _p in (_t.get("pacotes") or []))
        _desc = float(_t.get("descontos") or 0)
        # Formas internas somam com sinal preservado:
        # Credito Cliente/Vale-Presente positivo quando cliente adiciona saldo,
        # negativo quando consome. Pre-Pago negativo quando usa saldo (quase
        # sempre). Clube positivo quando venda de assinatura.
        INTERNAS_KW = ("crédito de cliente", "credito de cliente", "pré-pago",
                       "pre-pago", "voucher", "vale-presente", "vale presente",
                       "clube")
        _saldo = 0.0
        for _fp in (_t.get("formasPagamentos") or []):
            _nome = (_fp.get("descricao") or _fp.get("nome") or "").lower().strip()
            if any(_kw in _nome for _kw in INTERNAS_KW):
                _saldo += float(_fp.get("valor") or 0)
        return _serv + _prod + _pac + _saldo - _desc

    total_recebido = sum(_total_recebido_trinks(_t) for _t in tr)
    # DENOMINADOR separado do numerador: no Trinks, "Qtde Atendimentos com
    # pagamento" conta tx onde CLIENTE PAGOU ALGO (qualquer forma com valor>0),
    # mesmo que seja saldo pre-pago (que faz Total Recebido == 0 nessa linha
    # porque Serv e abatido pelo Pre-Pago). Validado 27/10 com screenshot:
    # 400 tx brutas - 41 "Cliente utilizou pacote" (sem nenhuma forma de
    # pagamento) = 359. Minha versao anterior usava total_recebido_t > 0 como
    # filtro e excluia 216 — errado, pq tx paga 100% com credito tem
    # total_recebido_t == 0 mas E atendimento com pagamento.
    def _tem_pagto(_t):
        return any(float(_fp.get("valor") or 0) != 0
                   for _fp in (_t.get("formasPagamentos") or []))
    tr_pagantes = [t for t in tr if _tem_pagto(t)]
    n_pagantes = len(tr_pagantes)

    # REGRA DO RELATORIO DO TRINKS (conferida em 01/12/2026 contra um mes
    # fechado da Escova extraido a mao do Trinks; os quatro numeros bateram):
    #   faturamento        = soma do totalPagar de cada venda
    #   atend. com pagto   = vendas com totalPagar > 0 (a venda paga so com
    #                        credito de cliente ou vale ja foi paga antes)
    #   pacotes            = VENDAS que tem pacote (duas no mesmo cupom = 1)
    #   ticket medio       = faturamento / atendimentos com pagamento
    # O `caixa` continua sendo o fluxo de dinheiro (sem voucher/credito/vale)
    # e segue alimentando meta e ritmo; estes quatro sao os do relatorio.
    faturamento_trinks = sum(float(t.get('totalPagar') or 0) for t in tr)
    atend_com_pagto = sum(1 for t in tr if float(t.get('totalPagar') or 0) > 0)
    pacotes_vendas = sum(1 for t in tr if t.get('pacotes'))
    ticket_trinks = (faturamento_trinks / atend_com_pagto) if atend_com_pagto else 0
    ticket_medio_trinks = (total_recebido / n_pagantes) if n_pagantes > 0 else 0

    # KPIs base
    receita_serv = sum(float(a.get("valor") or 0) for a in fin)
    # Dia com venda paga tambem e dia de operacao, mesmo sem horario
    # finalizado na agenda (12/12/2026). O 08/12 ficou fora da lista dia a dia
    # e da conta "falta por dia" por quatro noites: so contavam dias com
    # agendamento finalizado. Mesmo criterio de "loja aberta" do Rodrigo
    # (primeiro dia com venda paga no Trinks).
    dias_com_op = len({parse_trinks_dt(a["dataHoraInicio"]).date() for a in fin}
                      | {data_da_venda(t).date() for t in tr if float(t.get("totalPagar") or 0) > 0})
    unicos = len({(a.get("cliente") or {}).get("id") for a in fin if (a.get("cliente") or {}).get("id")})
    # clientes-dia = ticket médio do Trinks (1 cliente em 1 dia = 1 visita)
    # mesmo cliente com N serviços no mesmo dia conta como 1; se voltar noutro dia, +1
    cliente_dia = {((a.get("cliente") or {}).get("id"),
                    parse_trinks_dt(a["dataHoraInicio"]).date())
                   for a in fin if (a.get("cliente") or {}).get("id")}
    n_cliente_dia = len(cliente_dia)

    # Categorias + caixa via transações
    caixa = 0.0
    pac_v = pac_n = 0
    prod_v = prod_n = 0
    serv_v = serv_n = 0
    # Rankings por SKU + por prof executor de venda de produto/pacote.
    # Trinks devolve nome, valorUnitario, quantidade e IdProfissionalQueRealizouAVenda
    # em cada item de produtos/pacotes. Antes era so somado em prod_v/pac_v —
    # sem visibilidade de qual produto vende mais e quem vende.
    ranking_prod_sku = defaultdict(lambda: {"n": 0, "v": 0.0})     # {nome: {n, v}}
    ranking_pac_sku = defaultdict(lambda: {"n": 0, "v": 0.0})      # {nome: {n, v}}
    prof_prod_v = defaultdict(float)     # {prof_id: valor produtos vendidos}
    prof_prod_n = defaultdict(int)       # {prof_id: qtd itens produtos}
    prof_pac_v = defaultdict(float)      # {prof_id: valor pacotes vendidos}
    prof_pac_n = defaultdict(int)
    # Fast Retoque: subset de serviços com meta específica da franqueadora.
    # Continua contando dentro de serv_v (pra compat) mas também separado.
    fast_retoque_v = 0.0; fast_retoque_n = 0
    descontos = 0.0
    trocos = 0.0
    mp_c = Counter(); mp_v = defaultdict(float)
    # PARCELAS por meio: {(meio, parcelas): {"n": count, "v": valor_total}}
    parcelas_agg = defaultdict(lambda: {"n": 0, "v": 0.0})
    # CATEGORIA nativa Trinks vinda de transacao.servicos[].categoria
    categoria_native = defaultdict(lambda: {"n": 0, "v": 0.0})
    # Pacotes classificados por keyword no nome (Trinks não devolve categoria explícita)
    pacotes_por_categoria = defaultdict(float)
    hora_c = defaultdict(int); hora_v = defaultdict(float)

    # Catálogo servicos (id → preco / categoria). Usado pra valorizar serviços
    # consumidos via pacote pré-pago (preco=0 na transação — o pagamento ja
    # aconteceu quando o pacote foi vendido, mas o serviço EXECUTADO merece
    # ser contado no faturamento por categoria + no ranking prof executor).
    # Sem esse fallback, prof que só atende via pacote (MIRIAN) e as
    # categorias delas ficam invisíveis no ranking.
    servicos_cat_preco = {}   # id → preco catalogo
    servicos_catg = {}        # id → categoria (nome)
    try:
        _sc = json.loads(SERV_CACHE.read_text(encoding="utf-8"))
        for _s in (_sc.get("payload") or []):
            if _s.get("id"):
                servicos_cat_preco[_s["id"]] = float(_s.get("preco") or 0)
                servicos_catg[_s["id"]] = _s.get("categoria") or ""
    except Exception as e:
        print(f"[analisar] aviso: catalogo serviços indisponível ({e}); consumo via pacote nao contara")

    # Formas de pagamento que NAO sao entrada de caixa real — sao registros
    # internos do Trinks (saldos de cliente sendo movimentados). O dinheiro
    # entrou no caixa quando o PACOTE foi vendido (via Mastercard/Visa/etc);
    # essas formas so aparecem depois pra amortizar a movimentacao interna
    # (positivas = consumo de credito; negativas = credito nascendo com a venda).
    # Ignorar as duas mantem "caixa" = "Total Recebido" que o Trinks exibe.
    # Rodrigo (09/10): Vale-Presente tambem e movimentacao interna — o dinheiro
    # entrou quando o vale foi vendido (via cartao/pix); hoje aparece como
    # 'Vale-Presente' no uso, sem novo dinheiro de verdade. Antes somava e
    # inflava o caixa do SPA (ex: R$ 99 hoje 09/10 que foi vale usado).
    FORMAS_INTERNAS = ("crédito de cliente", "credito de cliente", "pré-pago", "pre-pago",
                       "voucher", "vale-presente", "vale presente")
    # faturamento_bruto = soma de TODAS as formas de pagamento, incluindo as
    # internas (credito, vale-presente, voucher). Serve pra bater com o
    # relatorio Financeiro do Trinks ("Ticket medio por venda" = faturamento /
    # n_trans). O painel usa `caixa` (sem internas) pra fluxo real, mas o
    # Rodrigo precisa da leitura Trinks tambem pra conferencia (27/10/2026).
    faturamento_bruto = 0.0
    for t in tr:
        for fp in (t.get("formasPagamentos") or []):
            v = float(fp.get("valor") or 0)
            faturamento_bruto += v
            _nome_lower = (fp.get("descricao") or fp.get("nome") or "").lower().strip()
            if any(kw in _nome_lower for kw in FORMAS_INTERNAS):
                continue  # nao e caixa real, e movimentacao interna de saldo
            caixa += v
            nome = fp.get("nome") or "outros"
            mp_c[nome] += 1; mp_v[nome] += v
            # Parcelas: 1 = à vista, >1 = parcelado (relevante pra cash-flow cartão)
            parc = int(fp.get("parcelas") or 1)
            parcelas_agg[(nome, parc)]["n"] += 1
            parcelas_agg[(nome, parc)]["v"] += v
        for p in (t.get("pacotes") or []):
            q = int(p.get("quantidade") or 1)
            v_pac = float(p.get("valorUnitario") or 0) * q
            pac_v += v_pac
            pac_n += q
            _nome = (p.get("nome") or "").strip()
            if _nome:
                ranking_pac_sku[_nome]["n"] += q
                ranking_pac_sku[_nome]["v"] += v_pac
            _prof_venda = p.get("IdProfissionalQueRealizouAVenda")
            if _prof_venda:
                prof_pac_v[_prof_venda] += v_pac
                prof_pac_n[_prof_venda] += q
            # Tenta classificar o pacote numa categoria nativa Trinks pelo nome
            # (o Trinks não devolve categoria explícita pro pacote, só o nome tipo
            # "4 MÃOS + 2 PÉS"). Se casar, distribui em pacotes_por_categoria.
            _nome_pac = (p.get("nome") or "").lower()
            _cat_pac = None
            if any(k in _nome_pac for k in ("mão","mãos","mao","maos","pé","pés","pe ","pes","unha")):
                _cat_pac = "Unhas"
            elif any(k in _nome_pac for k in ("escova","chapinha","babyliss","penteado","secagem")):
                _cat_pac = "Escova"
            elif any(k in _nome_pac for k in ("maquiag","make","noiva")):
                _cat_pac = "Maquiagem"
            elif any(k in _nome_pac for k in ("retoque",)):
                _cat_pac = "Retoque"
            elif any(k in _nome_pac for k in ("hidrat","tratamento","botox","queratin","reconstru","cauter","selagem")):
                _cat_pac = "Tratamento"
            elif any(k in _nome_pac for k in ("harmoniz","progressiv","aliment","alisamento")):
                _cat_pac = "Harmonização"
            if _cat_pac:
                pacotes_por_categoria[_cat_pac] += float(p.get("valorUnitario") or 0) * q
        for p in (t.get("produtos") or []):
            q = int(p.get("quantidade") or 1)
            v_prd = float(p.get("valorUnitario") or 0) * q
            prod_v += v_prd
            prod_n += q
            _nome = (p.get("nome") or "").strip()
            if _nome:
                ranking_prod_sku[_nome]["n"] += q
                ranking_prod_sku[_nome]["v"] += v_prd
            _prof_venda = p.get("IdProfissionalQueRealizouAVenda")
            if _prof_venda:
                prof_prod_v[_prof_venda] += v_prd
                prof_prod_n[_prof_venda] += q
        for s in (t.get("servicos") or []):
            preco_s = float(s.get("preco") or 0)
            nome_s = s.get("nome") or ""
            # serv_v + categoria_native SEM valorizacao de pacote consumido
            # (soma = caixa). A valorizacao de pacote fica isolada no
            # ranking_prof_executor mais abaixo, pra bater com Trinks
            # Relatorio de Comissoes sem inflar as demais visualizacoes.
            serv_v += preco_s
            serv_n += 1
            if is_fast_retoque(nome_s):
                fast_retoque_v += preco_s
                fast_retoque_n += 1
            cat = s.get("categoria") or ""
            if isinstance(cat, dict): cat = cat.get("nome") or ""
            cat = (cat or "sem categoria").strip().title()
            # Reclassifica se a unidade tem subcategorias configuradas (SPA)
            cat = _reclassifica_servico(nome_s, cat)
            categoria_native[cat]["n"] += 1
            categoria_native[cat]["v"] += preco_s
        descontos += float(t.get("descontos") or 0)
        trocos += float(t.get("troco") or 0)
        dt = parse_trinks_dt(t["dataHora"])
        hora_c[dt.hour] += 1
        hora_v[dt.hour] += float(t.get("totalPagar") or 0)

    # UMA CONTA SO (01/12/2026). Ate aqui `caixa` somava as formas de pagamento
    # sem voucher/credito/vale, e o ticket e o placar tinham cada um a sua
    # formula: o mesmo mes aparecia com tres faturamentos diferentes conforme a
    # aba. Duas extracoes reais do Trinks (Escova out ate 26/10 e Escova nov
    # fechado) bateram EXATAS com a soma do totalPagar e com 'vendas com
    # totalPagar > 0' — e nenhuma das contas antigas bateu nas duas. Entao o
    # faturamento de todas as abas passa a ser este; a soma por forma de
    # pagamento continua so nos meios de pagamento.
    caixa = faturamento_trinks
    # Formatar parcelas pro payload
    parcelas_list = sorted(
        [{"meio": meio, "parcelas": p, "n": v["n"], "v": brl_round(v["v"])}
         for (meio, p), v in parcelas_agg.items()],
        key=lambda x: (-x["v"], x["meio"], x["parcelas"])
    )
    # Categoria nativa formatada e ordenada por receita
    categoria_native_list = sorted(
        [{"nome": k, "n": v["n"], "v": brl_round(v["v"]),
          "pct_receita": round(v["v"] / max(caixa, 1) * 100, 1)}
         for k, v in categoria_native.items()],
        key=lambda x: -x["v"]
    )

    # rankings — inclui ticket médio e minutos ocupados
    # v (receita) vem das TRANSAÇÕES agrupadas por prof executor — mesma fonte de
    # categoria_native.v, garantindo que sum(ranking_prof.v) == sum(categoria_native.v).
    # n (atendimentos) e min (duração) vêm dos AGENDAMENTOS finalizados (fonte
    # confiável de contagem e ocupação de cadeira).
    prof_meta = defaultdict(lambda: {"n": 0, "min": 0})
    for a in fin:
        nome = ((a.get("profissional") or {}).get("nome") or "").strip().title() or "—"
        prof_meta[nome]["n"] += 1
        prof_meta[nome]["min"] += int(a.get("duracaoEmMinutos") or 0)

    # Mapa id → nome pra resolver prof executor das transações.
    # Prioridade: (1) prof_map cache global (TODAS as profs, incluindo desligadas
    # que ainda tenham histórico) → (2) fin do período → (3) "Prof desligado #ID"
    # Antes o cache global era carregado só na segunda passada (LATE, linha ~402),
    # tarde demais pro prof_v_exec deste bloco. Resultado: prof desligada que
    # executou serviço no periodo mas nao tinha agendamento finalizado no
    # periodo virava "Prof desligado #12345" no ranking_prof (agend).
    _prof_id_nome_early = dict(getattr(analisar, "_prof_id_nome_cache", None) or {})
    try:
        _cache_prof_early = json.loads(PROF_CACHE.read_text(encoding="utf-8"))
        _prof_map_early = (_cache_prof_early.get("payload") or {}).get("prof_map") or {}
        for k, v in _prof_map_early.items():
            _prof_id_nome_early[int(k)] = v
            _prof_id_nome_early[str(k)] = v
    except Exception:
        pass  # se cache indisponível, cai pro fallback dos fin do período
    for a in fin:
        pid = (a.get("profissional") or {}).get("id")
        pnome = (a.get("profissional") or {}).get("nome") or ""
        if pid and not _prof_id_nome_early.get(pid):
            _prof_id_nome_early[pid] = pnome.strip().title()

    # A venda e a agenda usam numeros de cadastro diferentes para a mesma
    # profissional. Cadastro de venda sem nome: cruza com o agendamento da
    # mesma cliente, no mesmo dia, no mesmo servico (Sabrina, 06/12/2026:
    # 7 atendimentos a R$ 0 e R$ 371 num "Prof desligado #ID").
    _idx_ag = defaultdict(list)
    for a in fin:
        pn = ((a.get("profissional") or {}).get("nome") or "").strip().title()
        if pn and a.get("dataHoraInicio"):
            _idx_ag[((a.get("cliente") or {}).get("id"), a["dataHoraInicio"][:10],
                     (a.get("servico") or {}).get("id"))].append(pn)
    _votos = defaultdict(Counter)
    for tx in tr:
        cid, dia = (tx.get("cliente") or {}).get("id"), (tx.get("dataHora") or "")[:10]
        for s in (tx.get("servicos") or []):
            eid = s.get("idProfissionalQueRealizouServico")
            if eid and not _prof_id_nome_early.get(eid):
                for pn in _idx_ag.get((cid, dia, s.get("id")), []):
                    _votos[eid][pn] += 1
    for eid, c in _votos.items():
        _prof_id_nome_early[eid] = c.most_common(1)[0][0]

    prof_v_exec = defaultdict(float)
    for tx in tr:
        for s in (tx.get("servicos") or []):
            exec_id = s.get("idProfissionalQueRealizouServico")
            nome_exec = _prof_id_nome_early.get(exec_id) if exec_id else None
            if not nome_exec:
                nome_exec = f"Prof desligado #{exec_id}" if exec_id else "(serviço sem prof)"
            prof_v_exec[nome_exec] += float(s.get("preco") or 0)

    all_prof_names = set(prof_meta.keys()) | set(prof_v_exec.keys())
    prof = {}
    for nome in all_prof_names:
        prof[nome] = {
            "n": prof_meta.get(nome, {"n": 0})["n"],
            "v": prof_v_exec.get(nome, 0.0),
            "min": prof_meta.get(nome, {"min": 0})["min"],
        }
    n_prof_ativos = len(prof_meta)  # profissionais que atenderam alguém no período
    ranking_prof_full = sorted(
        [{"nome": k, "n": v["n"], "v": brl_round(v["v"]),
          "ticket_medio": brl_round(v["v"] / max(v["n"], 1)),
          "horas_trab": round(v["min"] / 60, 1)} for k, v in prof.items()],
        key=lambda x: -x["v"]
    )
    # Envia lista completa — frontend limita a exibição a top 12 mas soma tudo pra
    # TOTAL EQUIPE fechar com receita_serv total.
    ranking_prof = ranking_prof_full
    ranking_prof_total_n = len(ranking_prof_full)

    # === PROFISSIONAL EXECUTOR (idProfissionalQueRealizouServico) ===
    # Vem da TRANSAÇÃO (não do agendamento). Base pra reconciliar com Trinks
    # BackOffice · Relatório de Comissões (que usa Data de Pagamento) e com o
    # extrato Stone. Comissão é paga sobre pagamento efetivo, não agendamento.
    exec_agg = defaultdict(lambda: {"n": 0, "v": 0.0})
    exec_por_serv_receita = defaultdict(float)  # {(id_exec, nome_serv): valor}
    # Map id_prof → nome. Prioridade:
    #   1) cache global profissionais_cache.json.payload.prof_map (contém TODAS
    #      as profs · ativas e desligadas, com IDs primário e secundário)
    #   2) agend Finalizados do período (fallback rápido)
    #   3) "Prof desligado #ID" (última linha — evita expor ID cru)
    # Bug anterior: só usava fonte (2), então quando uma prof executava serviço
    # sem ter agend Finalizado no período (ex: comanda passou pra outra), sumia
    # do ranking OU virava "Prof desligado". Agora garante nome sempre.
    prof_id_nome = {}
    try:
        _cache_prof = json.loads(PROF_CACHE.read_text(encoding="utf-8"))
        _prof_map = (_cache_prof.get("payload") or {}).get("prof_map") or {}
        # prof_map tem chaves string; API devolve int. Aceita ambos.
        for k, v in _prof_map.items():
            prof_id_nome[int(k)] = v
            prof_id_nome[str(k)] = v
    except Exception as e:
        print(f"[analisar] aviso: prof_map global indisponível ({e}); usando fallback dos Finalizados")
    for a in fin:
        pid = (a.get("profissional") or {}).get("id")
        pnome = (a.get("profissional") or {}).get("nome") or ""
        if pid and pid not in prof_id_nome:
            prof_id_nome[pid] = pnome.strip().title()
    # Mesmo cruzamento venda x agenda do ranking acima (Sabrina, 06/12/2026).
    for eid, c in _votos.items():
        if not prof_id_nome.get(eid):
            prof_id_nome[eid] = c.most_common(1)[0][0]

    # Catálogo servicos ja carregado la em cima (servicos_cat_preco / servicos_catg).
    # Reutilizado aqui pro ranking executor.
    servicos_cat = servicos_cat_preco

    # Regras de comissao POR CATEGORIA (fonte data/comissoes.json — exportado
    # do Trinks BackOffice servicosDoEstabelecimento.csv). Usado pra calcular
    # comissao EXATA por prof aplicando a taxa oficial de cada categoria
    # sobre o mix real do prof (nao taxa media).
    cfg_com = {"por_categoria": {}, "regra_padrao_pct": 0.30}
    try:
        _cfg = json.loads((REPO_ROOT / "data" / "comissoes.json").read_text(encoding="utf-8"))
        cfg_com["por_categoria"] = {k.lower().strip(): v for k, v in (_cfg.get("por_categoria") or {}).items()}
        cfg_com["regra_padrao_pct"] = _cfg.get("regra_padrao_pct", 0.30)
        TAXA_PADRAO[0] = cfg_com["regra_padrao_pct"]
    except Exception as e:
        print(f"[analisar] aviso: comissoes.json indisponível ({e}); comissao usara 30% flat")

    # CATEGORIA SEM TAXA CAI NO PADRAO DE 30% — E NINGUEM FICA SABENDO.
    # Em 18/10/2026 o Spa aparecia com taxa efetiva de 29,64% contra 25% da
    # DRE, e a conversa ja ia para "a comissao do Spa esta mais alta do que a
    # DRE provisiona". Nao estava: 92,8% da base executada do Spa cai em
    # CORPORAL (R$ 10.618) e ADICIONAIS (R$ 1.477), dois nomes que nao existem
    # no comissoes.json — e o fallback de 30% subiu a conta em R$ 605 no mes.
    # O proprio arquivo diz "SPA uniforme 25% em todas as categorias".
    # ADICIONAIS e o caso mais cruel: a tabela tem "Adicional", no singular.
    # Uma letra.
    # Na Escova o erro vai para o outro lado: MAKE (R$ 2.072) cai nos 30%
    # quando "Maquiagem" esta mapeada a 40%.
    # O fallback continua — melhor uma taxa plausivel que zero — mas agora
    # deixa rastro no payload, e a auditoria cobra.
    # CATS_SEM_TAXA e de modulo de proposito: `analisar()` roda uma vez por
    # janela (dia, semana, mes, ano) e `main()` monta o payload depois. Um dict
    # local morreria no fim de cada chamada — e foi exatamente esse o erro de
    # 18/10/2026, que derrubou o refresh com NameError. De modulo, ele junta o
    # que faltou em todas as janelas, que e o que a auditoria quer ver.
    def _taxa_cat(nome_cat):
        chave = (nome_cat or "").lower().strip()
        if chave and chave not in cfg_com["por_categoria"]:
            CATS_SEM_TAXA[chave] = (nome_cat or "").strip()
        return cfg_com["por_categoria"].get(chave, cfg_com["regra_padrao_pct"])

    exec_via_pacote_v = defaultdict(float)  # rastreia quanto veio de pacote
    exec_por_cat = defaultdict(lambda: defaultdict(float))  # {nome_exec: {cat: v}}
    exec_comissao = defaultdict(float)  # comissao calculada por prof (taxa cat × v)
    for tx in tr:
        for s in (tx.get("servicos") or []):
            exec_id = s.get("idProfissionalQueRealizouServico")
            if not exec_id: continue
            nome_exec = prof_id_nome.get(exec_id)
            if not nome_exec:
                # Prof desligado (ID não retorna em /v1/profissionais).
                # Marcador claro em vez de "ID 723073" cru.
                nome_exec = f"Prof desligado #{exec_id}"
            v = float(s.get("preco") or 0)
            via_pacote = False
            if v == 0:
                # Fallback catálogo: serviço consumido via pacote pré-pago.
                v = servicos_cat.get(s.get("id"), 0)
                if v > 0:
                    via_pacote = True
                    exec_via_pacote_v[nome_exec] += v
            # Categoria: preferir a que vem na transacao, fallback pro catalogo
            cat_nome = s.get("categoria") or servicos_catg.get(s.get("id"), "")
            exec_agg[nome_exec]["n"] += 1
            exec_agg[nome_exec]["v"] += v
            exec_por_cat[nome_exec][cat_nome or "sem"] += v
            exec_comissao[nome_exec] += v * _taxa_cat(cat_nome)
            exec_por_serv_receita[(nome_exec, s.get("nome") or "sem")] += v
    ranking_prof_executor = sorted(
        [{"nome": k, "n_serv": v["n"], "v": brl_round(v["v"]),
          "v_via_pacote": brl_round(exec_via_pacote_v.get(k, 0)),
          "comissao": brl_round(exec_comissao.get(k, 0)),
          "taxa_efetiva": round(exec_comissao.get(k, 0) / max(v["v"], 1), 4),
          "por_cat": {cat: brl_round(vv) for cat, vv in exec_por_cat.get(k, {}).items()},
          "ticket_medio_serv": brl_round(v["v"] / max(v["n"], 1))}
         for k, v in exec_agg.items()],
        key=lambda x: -x["v"]
    )

    # === Utilização de CADEIRA FÍSICA (por tipo) ===
    # Modelo PJ: capacidade é do imóvel, não das profissionais.
    # Denominador: N cadeiras físicas × horas de operação × dias operados
    # Numerador: soma de duração dos atendimentos que usam esse tipo de cadeira
    ocup_por_cadeira = {tipo: 0.0 for tipo in CADEIRAS_FIS}
    ocup_por_cadeira["outro"] = 0.0
    for a in fin:
        s = (a.get("servico") or {}).get("nome") or ""
        min_a = int(a.get("duracaoEmMinutos") or 0)
        tipo = classificar_cadeira(s)
        ocup_por_cadeira[tipo] += min_a / 60

    # Capacidade DOW-aware: soma horas reais de cada dia operado no período
    # (dom = 6h vs seg-sáb = 12h). Antes usava 12h flat → distorcia domingo pra baixo.
    #
    # A janela é limitada aos dias que REALMENTE existiram como operação:
    #  - não conta dia futuro: na aba mensal, dia 2 do mês somava os 30 dias do mês
    #    inteiro e a utilização aparecia como 0,3% em vez de ~5%;
    #  - não conta dia anterior à abertura: a aba anual somava jan–jun, quando o
    #    salão nem existia, e mostrava 1,1% de utilização — o equivalente a 104h
    #    por cadeira por dia operado, que é impossível.
    # A data de abertura sai do próprio dado (primeiro atendimento registrado),
    # sem constante cravada.
    _hoje = datetime.now(BRT).date()
    _agora = datetime.now(BRT)
    _primeiro_atend = min(
        (parse_trinks_dt(a["dataHoraInicio"]).date()
         for a in agend if a.get("dataHoraInicio")),
        default=None,
    )
    _ini_cap = max(ini, _primeiro_atend) if _primeiro_atend else ini
    _fim_cap = min(fim, _hoje)
    # Hora provável de abertura (padrão salão 09h). Pra ficar exato, mover pra config.
    _HORA_ABERTURA = int(_cfg.get("hora_abertura", 9))
    horas_operacao_periodo = 0.0
    _cur = _ini_cap
    while _cur <= _fim_cap:
        if opera_no_dia(_cur) and _cur not in DIAS_FECHADOS:
            capacidade_dia = horas_no_dia(_cur)
            # Se for HOJE e o dia ainda não fechou, pro-rateia pelas horas decorridas
            # desde a abertura. Antes: o Diário mostrava 3% ocupação às 10h porque o
            # denominador era 12h (jornada inteira) mas ainda só passou 1h.
            if _cur == _hoje:
                horas_decorridas = max(0.0, (_agora.hour + _agora.minute/60.0) - _HORA_ABERTURA)
                capacidade_dia = min(capacidade_dia, horas_decorridas)
            horas_operacao_periodo += capacidade_dia
        _cur += timedelta(days=1)

    cadeiras_detalhe = {}
    for tipo, n_cad in CADEIRAS_FIS.items():
        cap_h = n_cad * horas_operacao_periodo
        oc_h = ocup_por_cadeira.get(tipo, 0)
        util_pct = min(100, oc_h / max(cap_h, 1) * 100)
        cadeiras_detalhe[tipo] = {
            "n_cadeiras": n_cad,
            "capacidade_horas": round(cap_h, 1),
            "horas_ocupadas": round(oc_h, 1),
            "utilizacao_pct": round(util_pct, 1),
        }
    # Agregado
    total_ocup = sum(ocup_por_cadeira.values())
    total_cap = sum(v["capacidade_horas"] for v in cadeiras_detalhe.values())
    util_agregada = min(100, total_ocup / max(total_cap, 1) * 100)

    # === R$/hora útil do salão ===
    rs_hora_salao = caixa / max(horas_operacao_periodo, 1)

    # === Densidade horária (média atendimentos simultâneos por hora do dia) ===
    # Pra cada atendimento, alocar sua duração nas horas afetadas
    from collections import defaultdict as _dd
    ocup_por_hora = _dd(float)  # {hora: horas-cliente totais nessa hora do dia}
    for a in fin:
        dt = a.get("dataHoraInicio")
        min_a = int(a.get("duracaoEmMinutos") or 0)
        if not dt or min_a <= 0: continue
        try:
            inicio = parse_trinks_dt(dt)
        except Exception:
            continue
        # Distribuir min_a entre as horas afetadas
        restante = min_a
        pos = inicio
        while restante > 0:
            h = pos.hour
            fim_hora = pos.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            gap_min = (fim_hora - pos).total_seconds() / 60
            uso = min(restante, gap_min)
            ocup_por_hora[h] += uso / 60
            restante -= uso
            pos = fim_hora
    # Média por hora (dividido por dias operados no período)
    dias_ref = max(dias_com_op, 1)
    densidade_hora = [
        {"h": h, "media_simultaneos": round(ocup_por_hora.get(h, 0) / dias_ref, 2)}
        for h in range(8, 21)
    ]

    serv = defaultdict(lambda: {"n": 0, "v": 0.0, "min": 0})
    for a in fin:
        s = (a.get("servico") or {}).get("nome") or "sem"
        serv[s]["n"] += 1
        serv[s]["v"] += float(a.get("valor") or 0)
        serv[s]["min"] += int(a.get("duracaoEmMinutos") or 0)
    ranking_serv = sorted(
        [{"nome": k, "n": v["n"], "v": brl_round(v["v"]), "min": v["min"]} for k, v in serv.items()],
        key=lambda x: -x["v"]
    )[:12]

    # Rentabilidade por hora de CADEIRA
    # Serviços com duração muito baixa (<15 min médio) são add-ons/produtos aplicados
    # em paralelo a outro serviço — não consomem cadeira exclusiva. Marcados como
    # tipo="addon" e mostrados em seção separada (não competem no ranking R$/h).
    MIN_CADEIRA_EXCLUSIVA = 15  # abaixo disso = add-on/aplicação, não ocupa cadeira
    rent_hora = []
    # B3 · pct_faturamento agora usa serv_v (bruto de serviços) como denominador em vez
    # de caixa. O numerador (v["v"]) também é serv bruto, então a soma dos pct fecha
    # em 100% entre serviços. Antes dividia serv/caixa e nunca fechava (produto/pacote
    # ficavam de fora do numerador).
    total_serv_ref = max(serv_v, 1)
    for k, v in serv.items():
        if v["min"] > 0:
            min_medio = round(v["min"] / max(v["n"], 1))
            horas_total = v["min"] / 60
            pct_fat = v["v"] / total_serv_ref * 100
            conf = "alta" if v["n"] >= 5 else ("media" if v["n"] >= 3 else "baixa")
            tipo = "addon" if min_medio < MIN_CADEIRA_EXCLUSIVA else "cadeira"
            rent_hora.append({
                "nome": k, "n": v["n"], "v": brl_round(v["v"]),
                "min_medio": min_medio,
                "ticket": brl_round(v["v"] / max(v["n"], 1)),
                "rs_hora": brl_round(v["v"] / v["min"] * 60),
                "horas_total": round(horas_total, 1),
                "pct_faturamento": round(pct_fat, 1),
                "confianca": conf,
                "tipo": tipo,  # "cadeira" (serviço exclusivo) | "addon" (paralelo a outro)
            })
    # Ordena: cadeira primeiro (por R$/h desc), depois addons (por valor desc)
    rent_hora.sort(key=lambda x: (0 if x["tipo"] == "cadeira" else 1, -x["rs_hora"] if x["tipo"]=="cadeira" else -x["v"]))
    # Limita a 15 cadeira + todos add-ons (add-ons são poucos: aplicações, tratamentos rápidos)
    cadeira_top = [x for x in rent_hora if x["tipo"] == "cadeira"][:15]
    addons_all  = [x for x in rent_hora if x["tipo"] == "addon"]
    rent_hora = cadeira_top + addons_all

    # por_dow: mesmo motivo que por_dia_mes — usa CAIXA (transações), não só receita_serv.
    # Helper: mesmo criterio de caixa (soma formas de pagto positivas nao-internas).
    # Antes usavamos totalPagar, mas Tx onde o cliente paga 100% com Credito de
    # Cliente tem totalPagar=0, causando divergencia entre por_dia_mes/por_dow
    # e o caixa agregado. Agora as tres metricas usam a mesma logica.
    def _caixa_tx(_tx):
        # mesma conta do faturamento (01/12/2026): valor a pagar da venda
        return float(_tx.get('totalPagar') or 0)
        _tot = 0.0
        for _fp in (_tx.get("formasPagamentos") or []):
            _v = float(_fp.get("valor") or 0)
            _nome = (_fp.get("descricao") or _fp.get("nome") or "").lower().strip()
            if any(_kw in _nome for _kw in FORMAS_INTERNAS):
                continue
            _tot += _v
        return _tot

    by_dow = defaultdict(lambda: {"n": 0, "v": 0.0})
    for t in tr:
        dt = parse_trinks_dt(t["dataHora"])
        by_dow[DOW_NOMES[dt.weekday()]]["n"] += 1
        by_dow[DOW_NOMES[dt.weekday()]]["v"] += _caixa_tx(t)
    dow_list = [{"nome": n, "n": by_dow[n]["n"], "v": brl_round(by_dow[n]["v"])} for n in DOW_NOMES]

    # por_dia_mes: mesma logica de caixa (soma das formas de pagto reais,
    # excluindo Credito de Cliente/Pre-Pago). Alinhado com kpis.caixa mensal.
    by_day = defaultdict(lambda: {"n": 0, "v": 0.0})
    for t in tr:
        dt = parse_trinks_dt(t["dataHora"])
        by_day[dt.day]["n"] += 1
        by_day[dt.day]["v"] += _caixa_tx(t)
    dia_list = [{"d": d, "n": by_day[d]["n"], "v": brl_round(by_day[d]["v"])} for d in sorted(by_day)]

    cli_c = Counter((a.get("cliente") or {}).get("nome") for a in fin if (a.get("cliente") or {}).get("nome"))
    top_cli = [{"nome": (k or "").title(), "n": v} for k, v in cli_c.most_common(10)]

    meios = sorted(
        [{"nome": k, "n": mp_c[k], "v": brl_round(mp_v[k]), "pct": round(mp_v[k] / max(caixa, 1) * 100, 1)} for k in mp_c],
        key=lambda x: -x["v"]
    )
    hora_abs = [{"h": h, "n": hora_c.get(h, 0), "v": brl_round(hora_v.get(h, 0))} for h in range(8, 21)]

    # faturamento_apurado agora e ALIAS de caixa (mesma metrica). Preservado
    # como campo pra compat com HTML antigo cacheado que ainda referencia
    # k.faturamento_apurado — sempre entrega o mesmo valor que k.caixa, sem
    # divergencia. A base pra comissao segue no ranking_prof_executor.v
    # (soma dos servicos executados por prof) — calculada separado.
    return {
        "kpis": {
            "caixa": brl_round(caixa),
            "faturamento_apurado": brl_round(caixa),
            "faturamento_bruto_trinks": brl_round(faturamento_bruto),
            "receita_serv": brl_round(receita_serv),
            "atend_fin": len(fin),
            "atend_canc": len(canc),
            "atend_total": len(ag),
            "n_trans": len(tr),
            "ticket_trans": brl_round(caixa / max(len(tr), 1)),
            "n_trans_com_pagto": atend_com_pagto,
            "faturamento_trinks": brl_round(faturamento_trinks),
            "atend_com_pagto": atend_com_pagto,
            "pacotes_vendas": pacotes_vendas,
            "ticket_trinks": brl_round(ticket_trinks),
            # 01/12/2026: igual ao faturamento (regra do relatorio do Trinks);
            # a formula por componentes ficou em total_recebido_componentes.
            "total_recebido_trinks": brl_round(faturamento_trinks),
            "total_recebido_componentes": brl_round(total_recebido),
            # TICKET MEDIO OFICIAL (bate EXATO com Relatorio Movimentacoes
            # Financeiras do Trinks). Formula validada 27/10/2026:
            #   total_recebido = servicos + produtos + pacotes + clube
            #                    + vale-presente + credito_cliente + pre-pago(sinal)
            #                    - descontos
            #   atend_pagantes = tx com total_recebido > 0
            #   ticket_medio = total_recebido / atend_pagantes
            # Escova out/26: 48.589 / 359 = R$ 135,35 ✓
            "ticket_medio": brl_round(ticket_trinks),
            # Legados preservados para auditoria (nao expostos na UI).
            "ticket_medio_interno": brl_round(caixa / max(n_cliente_dia, 1)),
            "ticket_venda_trinks": brl_round(ticket_trinks),
            "cliente_dia": n_cliente_dia,
            "taxa_canc": round(len(canc) / max(len(ag), 1) * 100, 1),
            "dias_op": dias_com_op,
            # clientes do periodo = pessoas com VENDA no periodo, como o Trinks
            # conta (01/12/2026). A contagem pela agenda ficou em clientes_agenda.
            "clientes_unicos": len({(t.get("cliente") or {}).get("id") for t in tr
                                    if (t.get("cliente") or {}).get("id") is not None}),
            "clientes_agenda": unicos,
            "em_atendimento": len(em_at),
            "n_prof_ativos": n_prof_ativos,
            "rs_hora_salao": brl_round(rs_hora_salao),
            "horas_operacao_periodo": round(horas_operacao_periodo, 0),
            "utilizacao_agregada_pct": round(util_agregada, 1),
        },
        "cadeiras_utilizacao": cadeiras_detalhe,
        "agregacao": {r: calc_agregacao(fin, servicos_catg, AGREGACAO[r]) for r in AGREGACAO_POR_LOJA.get(UNIT, ())},
        "densidade_hora": densidade_hora,
        # B1 · pct das categorias usa o BRUTO como denominador (numerador = valor bruto
        # de pacote/serviço/produto, então dividir por `caixa` líquido inflava a soma
        # acima de 100%). Agora `pct` soma exatamente 100% entre pac+serv+prod.
        "categorias": {
            "pacotes":   {"v": brl_round(pac_v),  "n": pacotes_vendas, "itens": pac_n,  "pct": round(pac_v  / max(pac_v + serv_v + prod_v, 1) * 100, 1)},
            "servicos":  {"v": brl_round(serv_v), "n": serv_n, "pct": round(serv_v / max(pac_v + serv_v + prod_v, 1) * 100, 1)},
            "produtos":  {"v": brl_round(prod_v), "n": prod_n, "pct": round(prod_v / max(pac_v + serv_v + prod_v, 1) * 100, 1)},
            "fast_retoque":    {"v": brl_round(fast_retoque_v), "n": fast_retoque_n,
                                "pct": round(fast_retoque_v / max(pac_v + serv_v + prod_v, 1) * 100, 1)},
            "servicos_gerais": {"v": brl_round(serv_v - fast_retoque_v), "n": max(serv_n - fast_retoque_n, 0),
                                "pct": round(max(serv_v - fast_retoque_v, 0) / max(pac_v + serv_v + prod_v, 1) * 100, 1)},
        },
        "meios_pagamento": meios,
        "hora_abs": hora_abs,
        "por_dow": dow_list,
        "por_dia_mes": dia_list,
        "ranking_prof": ranking_prof,
        "ranking_prof_total_n": ranking_prof_total_n,
        "ranking_prof_executor": ranking_prof_executor,
        "ranking_serv": ranking_serv,
        # Rankings de SKU (produto e pacote) — quais vendem mais no periodo.
        # Enriquecidos com nome do prof que efetuou a venda quando disponivel.
        "ranking_produtos": sorted(
            [{"nome": k, "n": v["n"], "v": brl_round(v["v"]),
              "ticket_medio": brl_round(v["v"]/max(v["n"],1))}
             for k, v in ranking_prod_sku.items()],
            key=lambda x: -x["v"]
        ),
        "ranking_pacotes": sorted(
            [{"nome": k, "n": v["n"], "v": brl_round(v["v"]),
              "ticket_medio": brl_round(v["v"]/max(v["n"],1))}
             for k, v in ranking_pac_sku.items()],
            key=lambda x: -x["v"]
        ),
        # Prof que mais vende produtos/pacotes (upsell champions). Nome resolvido
        # via prof_map_global (agora via analisar._prof_id_nome_cache).
        "upsell_produtos": sorted(
            [{"nome": (getattr(analisar, "_prof_id_nome_cache", {}) or {}).get(pid) or (getattr(analisar, "_prof_id_nome_cache", {}) or {}).get(str(pid)) or f"ID {pid}",
              "prof_id": pid, "n": prof_prod_n[pid], "v": brl_round(prof_prod_v[pid])}
             for pid in prof_prod_v],
            key=lambda x: -x["v"]
        ),
        "upsell_pacotes": sorted(
            [{"nome": (getattr(analisar, "_prof_id_nome_cache", {}) or {}).get(pid) or (getattr(analisar, "_prof_id_nome_cache", {}) or {}).get(str(pid)) or f"ID {pid}",
              "prof_id": pid, "n": prof_pac_n[pid], "v": brl_round(prof_pac_v[pid])}
             for pid in prof_pac_v],
            key=lambda x: -x["v"]
        ),
        "rentabilidade_hora": rent_hora,
        "clientes_top": top_cli,
        "descontos": brl_round(descontos),
        "trocos": brl_round(trocos),
        "parcelas": parcelas_list,
        "categoria_native": categoria_native_list,
        "pacotes_por_categoria": {k: brl_round(v) for k, v in pacotes_por_categoria.items()},
        "pacotes_sem_categoria_v": brl_round(pac_v - sum(pacotes_por_categoria.values())),
    }


def marcar_dias_atipicos(historico_dias, min_amostras=3, lim_alto=2.0, lim_baixo=0.45):
    """Marca dias fora do padrão do PRÓPRIO dia da semana.

    A referência de cada dia é a mediana dos outros dias na mesma posição da
    semana, não a mediana geral. Testei com a mediana geral primeiro e ela
    acusou 01, 08, 15, 22 e 29/08 como anômalos — que são simplesmente todos
    os sábados de agosto. Sábado vale 41,9% do faturamento da semana e terça
    4,3%: contra a média geral, todo sábado é outlier e nenhuma terça nunca é.

    Devolve {data: {ratio, tipo, mediana_dow}} só para os dias marcados.
    """
    from statistics import median
    por_dow = defaultdict(list)
    for iso, bloco in historico_dias.items():
        caixa = (bloco.get("kpis") or {}).get("caixa") or 0
        if caixa > 0:
            por_dow[date.fromisoformat(iso).weekday()].append(caixa)

    marcados = {}
    for iso, bloco in historico_dias.items():
        caixa = (bloco.get("kpis") or {}).get("caixa") or 0
        if caixa <= 0:
            continue
        amostras = por_dow[date.fromisoformat(iso).weekday()]
        if len(amostras) < min_amostras:
            continue                      # poucos dados: não dá para dizer o que é normal
        med = median(amostras)
        if not med:
            continue
        ratio = caixa / med
        if ratio >= lim_alto or ratio <= lim_baixo:
            marcados[iso] = {
                "ratio": round(ratio, 2),
                "tipo": "alto" if ratio >= lim_alto else "baixo",
                "mediana_dow": brl_round(med),
                "caixa": brl_round(caixa),
            }
    return marcados


def peso_janela(ini: date, fim: date, peso_dow):
    """Fatia do faturamento de uma semana que os dias desta janela representam.

    peso_dow é indexado por weekday() e soma 1. Uma janela de sáb+dom+seg
    carrega muito mais expectativa de caixa que uma de ter+qua+qui, e comparar
    as duas pelo total bruto mede o calendário, não o negócio.
    """
    total, dias = 0.0, []
    cur = ini
    while cur <= fim:
        total += peso_dow.get(cur.weekday(), 0) or 0
        dias.append(DOW_NOMES[cur.weekday()])
        cur += timedelta(days=1)
    return total, dias


def calc_meta(caixa, meta, dias_real, dias_total, peso_realizado=None, peso_restante=None,
              meta_corrida=None, projecao_forcada=None, metodo_rotulo=None,
              baixa_confianca_extra=False, dias_restantes=None):
    """KPIs de meta do período, com a meta proporcional aos dias já corridos.

    'pct' compara o realizado com a meta do período INTEIRO. No dia 3 de 30 ele
    sempre dá ~3%, o que não diz nada: claro que 3 dias não pagam 30. Por isso
    existe 'meta_ate_hoje' — a fatia da meta que caberia aos dias já corridos,
    na mesma competência. É contra ela que dá para saber se o mês está indo bem.

    Projeção ponderada por DOW (Rodrigo, 03/10):
      - Sem peso: projeção = ritmo × dias_total · ingênua, trata todo DOW igual.
        Sábado faz 37,6% do movimento, terça 6,2% — projetar com base em dois
        dias de terça extrapola um sábado como se fosse igual.
      - Com peso_realizado + peso_restante (soma do peso_dow dos dias corridos
        e dos que faltam), a projeção vira: realizado + (realizado /
        peso_realizado) × peso_restante · "o que já saiu por unidade de peso,
        aplicado ao peso que ainda vem". Alinha com meta_por_data e deixa de
        inflar projeção quando os primeiros dias caíram em DOW forte.

    Também expõe `projecao_metodo` ('ponderado' | 'linear') e
    `baixa_confianca` (dias_real < 3 ou peso_realizado baixo) para o frontend
    marcar visualmente projeções frágeis.

    POR QUE `meta_corrida` EXISTE (08/10/2026)
    O Rodrigo olhou o quadro de metas e disse "me parecem números irreais".
    Estava certo, e eram tres defeitos distintos, cada um enganando para um
    lado diferente:

    1. O PESO DOS DIAS CORRIDOS PARAVA EM ONTEM, O CAIXA INCLUIA HOJE.
       `peso_realizado` da semana cobria segunda a quarta; `caixa` trazia
       quinta. Quatro dias de dinheiro divididos por tres dias de meta. Na
       semana (3 de 7 dias) isso inflou a projecao da Escova para R$ 32.058 —
       2,05x a melhor semana da historia da loja (R$ 15.630), exigindo
       R$ 24.526 em sexta+sabado+domingo quando o melhor DIA de sempre foi
       R$ 7.564. No mes (7 de 31 dias) o mesmo erro quase nao aparecia.

    2. DUAS REGUAS NO MESMO PAINEL. A projecao usava `peso_dow`; o card do dia
       e a meta do mes usavam `meta_por_data`, que carrega tambem o peso da
       semana-do-mes. Na Escova as duas quase coincidem. No Spa nao: o
       `peso_dow` dele e quase achatado (curva modelada, 15 dias de loja), e o
       mes saiu em 110,1% quando a regua do proprio painel dava 97,6% — uma
       leitura manda escalar, a outra manda socorrer.

    3. `projecao_pct` E `pct_ate_hoje` ERAM O MESMO NUMERO. Nao por acaso: com
       projecao = caixa/peso_corrido x peso_total, projecao/meta reduz
       exatamente a caixa/meta_ate_hoje. O painel mostrava uma conta duas
       vezes com nomes diferentes — e ver o mesmo numero em dois lugares faz
       parecer confirmado. Agora `projecao_e_mesma_conta` diz quando e o caso.

    Com `meta_corrida` (soma de `meta_por_data` dos dias ja corridos INCLUINDO
    hoje) os dois lados da divisao passam a cobrir o mesmo conjunto de dias e a
    usar a mesma regua. `projecao_forcada` existe para o ANO, onde nenhuma
    media serve: a Escova saiu de R$ 731/dia em julho para R$ 2.067 em outubro,
    e qualquer media olhando para tras de uma loja que triplicou subestima — o
    painel dizia 68,6% do ano quando o ritmo de hoje aponta 91,5%.
    """
    pct = caixa / max(meta, 1) * 100
    falta = meta - caixa
    # `dias_restantes` vem do calendario (dias de porta aberta que ainda vem).
    # "total - vendidos" erra quando a loja fechou num dia ja passado: em
    # 08/12/2026 a Escova nao abriu e o dia fechado virava um "dia que falta",
    # diluindo quanto falta vender por dia no mes e na semana.
    dias_rest = (max(dias_total - dias_real, 0) if dias_restantes is None
                 else max(int(dias_restantes), 0))
    necessario = falta / max(dias_rest, 1) if dias_rest else 0
    ritmo = caixa / max(dias_real, 1)

    usa_corrida = meta_corrida is not None and meta_corrida > 0
    usa_ponderado = (not usa_corrida and peso_realizado is not None
                     and peso_realizado > 0 and peso_restante is not None)
    if usa_corrida:
        # A conta honesta: "quanto do que era esperado ate agora eu fiz" x
        # "tudo o que e esperado na janela". Mesmos dias nos dois lados.
        proj = caixa / meta_corrida * meta
        metodo = metodo_rotulo or "meta_por_data"
    elif usa_ponderado:
        proj = caixa + (caixa / peso_realizado) * peso_restante
        metodo = "ponderado"
    else:
        proj = ritmo * dias_total
        metodo = "linear"
    if projecao_forcada is not None:
        proj = projecao_forcada
        metodo = metodo_rotulo or "ritmo_do_mes_corrente"

    # Baixa confiança: menos de 3 dias de amostra OU peso realizado representa
    # menos de 15% do peso total do período. Primeiros dias de mês geralmente
    # caem em DOW fracos (segunda-terça) ou fortes (sábado) e distorcem.
    peso_total = (peso_realizado or 0) + (peso_restante or 0)
    pct_peso_corrido = (peso_realizado / peso_total * 100) if peso_total > 0 else None
    if usa_corrida:
        # Menos de 15% da meta da janela ja cobrada = amostra curta demais.
        fatia = meta_corrida / max(meta, 1) * 100
        baixa_confianca = dias_real < 3 or fatia < 15
    else:
        baixa_confianca = dias_real < 3 or (
            pct_peso_corrido is not None and pct_peso_corrido < 15
        )
    baixa_confianca = bool(baixa_confianca or baixa_confianca_extra)
    # Janela sem dias restantes nao esta sendo projetada: a "projecao" E o
    # realizado. Marcar o dia fechado como "projecao fragil" era ruido fixo em
    # todo cartao de Meta Diaria.
    if dias_rest == 0:
        baixa_confianca = False

    # Meta proporcional. Sem dias corridos ou sem dias totais não há fatia a
    # cobrar, e devolver 0 aqui produziria "realizado infinitamente acima".
    # Com peso disponível, a meta_ate_hoje usa fatia de PESO (não de dias):
    # mais justa quando o período corrido pegou DOWs fracos ou fortes.
    if dias_real > 0 and dias_total > 0:
        if usa_corrida:
            meta_ate_hoje = meta_corrida
        elif usa_ponderado and peso_total > 0:
            meta_ate_hoje = meta * peso_realizado / peso_total
        else:
            meta_ate_hoje = meta * dias_real / dias_total
        pct_ate_hoje = round(caixa / meta_ate_hoje * 100, 1) if meta_ate_hoje > 0 else None
        saldo_ate_hoje = brl_round(caixa - meta_ate_hoje)
    else:
        meta_ate_hoje = pct_ate_hoje = saldo_ate_hoje = None

    return {
        "meta": meta, "realizado": brl_round(caixa), "pct": round(pct, 1),
        "falta": brl_round(falta), "dias_realizados": dias_real, "dias_total": dias_total,
        "dias_restantes": dias_rest, "necessario_dia": brl_round(necessario),
        "ritmo_dia": brl_round(ritmo), "projecao": brl_round(proj),
        "projecao_pct": round(proj / max(meta, 1) * 100, 1),
        "projecao_metodo": metodo,
        # Quando a projecao e so o ritmo-ate-agora aplicado a janela inteira,
        # `projecao_pct` e `pct_ate_hoje` sao a MESMA conta. Dizer isso evita
        # que o leitor trate os dois como confirmacao um do outro.
        "projecao_e_mesma_conta": bool(usa_corrida and projecao_forcada is None),
        "baixa_confianca": bool(baixa_confianca),
        "peso_realizado": round(peso_realizado, 4) if peso_realizado is not None else None,
        "peso_restante": round(peso_restante, 4) if peso_restante is not None else None,
        "meta_ate_hoje": brl_round(meta_ate_hoje) if meta_ate_hoje is not None else None,
        "pct_ate_hoje": pct_ate_hoje,
        "saldo_ate_hoje": saldo_ate_hoje,
    }


def data_da_venda(t):
    """Data em que a venda CONTA, igual ao relatorio do Trinks (01/12/2026).

    O Trinks atribui a venda a `dataReferencia`, nao a hora em que foi
    lancada: cinco vendas do Spa lancadas em 01-05/11 com referencia de
    outubro estavam em novembro no painel, e novembro do Spa ficava acima do
    Trinks. Por referencia bate exato nas duas lojas.
    """
    return parse_trinks_dt(t.get("dataReferencia") or t.get("dataHora"))


def vendas_como_atendimentos(transac, ini: date, fim: date):
    """Clientes do periodo como o Trinks conta: quem teve VENDA no periodo.

    Devolve no formato que novos_vs_recorr espera (lista com 'cliente').
    Antes a conta saia da agenda (agendamentos finalizados), e o Spa de nov/26
    mostrava menos clientes e menos novos do que o Trinks.
    """
    out = []
    for t in transac:
        if not (t.get("dataReferencia") or t.get("dataHora")):
            continue
        d = data_da_venda(t).date()
        if ini <= d <= fim and (t.get("cliente") or {}).get("id") is not None:
            out.append({"cliente": t.get("cliente"), "valor": float(t.get("totalPagar") or 0)})
    return out


def _cli_totalpagar_no_periodo(transac, ini: date, fim: date):
    """B4 helper · dict cid → sum(totalPagar) para transações no período.
    Usado por top_ltv e novos_vs_recorr para atribuir CAIXA (serv+prod+pac)
    ao cliente, em vez de só receita_serv."""
    out = defaultdict(float)
    for t in transac:
        dh = t.get("dataReferencia") or t.get("dataHora")
        if not dh: continue
        dt = parse_trinks_dt(dh).date()
        if not (ini <= dt <= fim): continue
        cid = (t.get("cliente") or {}).get("id")
        if cid is None: continue
        out[cid] += float(t.get("totalPagar") or 0)
    return out


def top_ltv(agend, transac, ini: date, fim: date, limite=50, tel_map=None, aniv_map=None):
    """B4 · LTV agora usa totalPagar (caixa) por cliente, não só receita_serv.
    tel_map/aniv_map opcionais: enriquecem cada top-cliente com telefone e
    aniversário (facilita contato direto pelo painel)."""
    cli_tp = _cli_totalpagar_no_periodo(transac, ini, fim)
    ltv = defaultdict(lambda: {"n": 0, "v": 0.0, "nome": "", "cid": None})
    for a in agend:
        if (a.get("status") or {}).get("nome") != "Finalizado": continue
        dt = parse_trinks_dt(a["dataHoraInicio"]).date() if a.get("dataHoraInicio") else None
        if not dt or not (ini <= dt <= fim): continue
        cid = (a.get("cliente") or {}).get("id")
        if cid is None: continue
        ltv[cid]["n"] += 1
        ltv[cid]["nome"] = (a.get("cliente") or {}).get("nome") or ""
        ltv[cid]["cid"] = cid
    for cid, d in ltv.items():
        d["v"] = cli_tp.get(cid, 0.0)
    _MESES = ["Jan","Fev","Mar","Abr","Mai","Jun","Jul","Ago","Set","Out","Nov","Dez"]
    def _row(d):
        cid = d["cid"]
        item = {"nome": (d["nome"] or "").title(), "n": d["n"], "v": brl_round(d["v"])}
        if tel_map: item["telefone"] = tel_map.get(cid, "")
        if aniv_map:
            info = aniv_map.get(cid)
            if info:
                m, day, _ = info
                item["data_aniversario"] = f"{day:02d}/{m:02d}"
                item["data_aniversario_txt"] = f"{day} {_MESES[m-1]}"
        return item
    lst = sorted([_row(d) for d in ltv.values()], key=lambda x: -x["v"])
    total = sum(x["v"] for x in lst)
    uma = sum(1 for x in lst if x["n"] == 1)
    p20 = max(1, len(lst) * 20 // 100)
    p20v = sum(x["v"] for x in lst[:p20])
    return {
        "total_clientes": len(lst), "receita_total": brl_round(total),
        "uma_vez": uma, "duas_mais": len(lst) - uma,
        "pareto20_n": p20, "pareto20_v": brl_round(p20v),
        "pareto20_pct": round(p20v / max(total, 1) * 100, 1),
        "top": lst[:limite],
    }


def novos_vs_recorr(fin_mes, cadastro_map, ini_mes: date, criterio: str = "cadastro_vs_periodo",
                    transac_periodo=None, ini_periodo: date = None, fim_periodo: date = None):
    """
    Classifica clientes como novos vs recorrentes.

    criterio='cadastro_vs_periodo' (padrão para MES/SEMANA):
        novo = cliente cadastrado dentro do período
        recorrente = cliente cadastrado antes do período (já era cliente)

    criterio='visitas_no_periodo' (recomendado para ANO ou períodos > 90 dias):
        novo = cliente com apenas 1 atendimento no período (não retornou)
        recorrente = cliente com 2+ atendimentos no período (retornou)
        Motivo: se o período é grande OU cobre toda a operação da loja,
        a data de cadastro sempre cai dentro dele → todos viram "novos" e
        recorrentes = 0. A retenção real vira invisível.
    """
    if criterio == "visitas_no_periodo":
        # Conta atendimentos por cliente no período
        atend_por_cid = {}
        for a in fin_mes:
            cid = (a.get("cliente") or {}).get("id")
            if cid is None: continue
            atend_por_cid[cid] = atend_por_cid.get(cid, 0) + 1
        novos_ids = {cid for cid, n in atend_por_cid.items() if n == 1}
        rec_ids = {cid for cid, n in atend_por_cid.items() if n >= 2}
    else:
        # Critério padrão (cadastro vs período) — bom para janelas curtas
        novos_ids, rec_ids = set(), set()
        for a in fin_mes:
            cid = (a.get("cliente") or {}).get("id")
            if cid is None: continue
            cad = cadastro_map.get(cid)
            if cad is None: continue
            if cad.date() >= ini_mes: novos_ids.add(cid)
            else: rec_ids.add(cid)

    # B5 · receita agora é totalPagar (caixa) atribuído ao cliente, não agend.valor.
    # Precisa transac_periodo + ini/fim; se não vier, cai no comportamento antigo (compat).
    if transac_periodo is not None and ini_periodo is not None and fim_periodo is not None:
        cli_tp = _cli_totalpagar_no_periodo(transac_periodo, ini_periodo, fim_periodo)
        r_novos = sum(cli_tp.get(cid, 0.0) for cid in novos_ids)
        r_rec   = sum(cli_tp.get(cid, 0.0) for cid in rec_ids)
    else:
        r_novos = sum(float(a.get("valor") or 0) for a in fin_mes if (a.get("cliente") or {}).get("id") in novos_ids)
        r_rec   = sum(float(a.get("valor") or 0) for a in fin_mes if (a.get("cliente") or {}).get("id") in rec_ids)
    a_novos = sum(1 for a in fin_mes if (a.get("cliente") or {}).get("id") in novos_ids)
    a_rec = sum(1 for a in fin_mes if (a.get("cliente") or {}).get("id") in rec_ids)
    return {
        "novos": {"clientes": len(novos_ids), "atend": a_novos, "receita": brl_round(r_novos)},
        "recorrentes": {"clientes": len(rec_ids), "atend": a_rec, "receita": brl_round(r_rec)},
    }


def main():
    t = Trinks()
    # BRT global no módulo (ver definição no topo)
    hoje = datetime.now(BRT).date()
    def _transacoes(t, ini, fim):
        """Transacoes entre ini e fim, inclusive nas duas pontas.

        O /v1/transacoes trata dataFim como EXCLUSIVO — ao contrario do
        /v1/agendamentos, que devolve o dia pedido. Descoberto em 19/09/2026,
        quando dataInicio = dataFim = 2026-09-19 devolveu zero transacoes com 37
        existindo, e corrigido naquele dia em scripts/fechamento_dia.py. A
        correcao nao chegou aqui, e este e o script que monta o painel.

        O sintoma so aparece no ULTIMO dia do mes, porque e o unico dia em que
        fim_mes == hoje: em 30/09/2026 o painel mostrou R$ 0,00 de caixa nas
        duas lojas com atendimento acontecendo, porque os agendamentos vinham
        pela rota inclusiva e o dinheiro pela exclusiva. E some sozinho depois,
        quando o cache do ano e refeito no domingo e passa a suprir o dia — por
        isso 31/08 parece normal hoje e ninguem nunca pegou o defeito.

        Pedimos um dia a mais e filtramos aqui: funciona nas duas rotas sem
        depender de adivinhar a regra de cada uma.
        """
        janela = {"dataInicio": ini.isoformat(), "dataFim": (fim + timedelta(days=1)).isoformat()}
        ini_iso, fim_iso = ini.isoformat(), fim.isoformat()
        return [x for x in t.paginate("/v1/transacoes", janela)
                if ini_iso <= str(x.get("dataHora", ""))[:10] <= fim_iso]

    ini_ano = date(hoje.year, 1, 1)
    fim_ano = date(hoje.year, 12, 31)
    # Inicio do historico: 1o de janeiro do ano em que a loja abriu. "Ano" no
    # painel e o ano corrente; cliente, LTV, sazonalidade e recordes olham daqui.
    # globals(): main() tem uma DATA_INAUGURACAO local que esconde a do modulo.
    _inaug = globals().get("DATA_INAUGURACAO")
    ini_hist = date(_inaug.year, 1, 1) if _inaug and _inaug < ini_ano else ini_ano
    ini_mes = date(hoje.year, hoje.month, 1)
    fim_mes = date(hoje.year, hoje.month, monthrange(hoje.year, hoje.month)[1])
    seg = hoje - timedelta(days=hoje.weekday())
    dom = seg + timedelta(days=6)

    print(f"[github_refresh] unidade={UNIT} · out={OUT_JSON.relative_to(REPO_ROOT)}")
    print(f"[github_refresh] Períodos: ano={ini_ano}..{fim_ano} · mês={ini_mes}..{fim_mes} · sem={seg}..{dom} · hoje={hoje}")
    # (chamada única de /v1/consumo movida pro fim do run — economiza 1 req)

    _api_count = {"n": 0}  # contador local pra reportar consumo do run

    def _cache_valido(path, ttl_horas):
        """True se cache existe e é mais novo que TTL."""
        if not path.exists(): return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            gerado = datetime.fromisoformat(data.get("gerado_em", "").replace("Z", "+00:00"))
            if gerado.tzinfo is None: gerado = gerado.replace(tzinfo=BRT)
            idade = (datetime.now(BRT) - gerado).total_seconds() / 3600
            return idade < ttl_horas
        except Exception: return False

    def _load_cache(path):
        return json.loads(path.read_text(encoding="utf-8")).get("payload") or []

    def _save_cache(path, payload):
        path.write_text(json.dumps({
            "gerado_em": datetime.now(BRT).isoformat(timespec="seconds"),
            "payload": payload,
        }, ensure_ascii=False), encoding="utf-8")

    # === AGENDAMENTOS ===
    # Ano inteiro só aos domingos (refresh semanal do histórico). Nos outros
    # dias, puxa só o MÊS CORRENTE fresh e mescla com o cache do ano.
    # Economia: 5-7 req/run × 6 dias/semana × 8 runs/dia = ~250 req/semana.
    # Se cache não existe (primeira execução), força pull do ano.
    AGEND_ANO_CACHE = DATA_UNIT / "agendamentos_ano_cache.json"
    eh_domingo = hoje.weekday() == 6

    def _cache_antes_do_mes(path):
        """True se o cache do ano foi gerado antes do 1º dia do mês corrente.

        Sem isto, a virada do mês perdia os dias entre o último domingo e o fim
        do mês anterior: eles não estavam no cache (gerado no domingo) nem no
        "mês corrente" (que já é o mês novo). Em 01/10/2026 o painel perdeu
        28-30/09 nas duas lojas (Spa: set de R$ 12.518 para R$ 7.101).
        """
        try:
            ger = json.loads(path.read_text(encoding="utf-8")).get("gerado_em", "")[:10]
            return ger < ini_mes.isoformat()
        except Exception:
            return True

    def _semanal_pendente(path):
        """Domingo e o cache do ano ainda não foi refeito hoje.

        Antes bastava ser domingo: TODA execução do domingo relia o ano inteiro.
        Em 13/12/2026 isso gastou ~1.180 consultas da Escova num dia (11 releituras,
        contra ~20 consultas por execução normal) e ameaçou a cota do mês.
        """
        if not eh_domingo:
            return False
        try:
            ger = json.loads(path.read_text(encoding="utf-8")).get("gerado_em", "")[:10]
            return ger != hoje.isoformat()
        except Exception:
            return True

    def _reler_ano(path, campo, buscar):
        """Rele o ano corrente e GUARDA os anos anteriores que ja estao no cache.

        Em 01/01/2027 o cache era regravado so com o ano novo: as duas lojas
        ficaram com zero registro, o painel perdeu meses, mapa de escala e a
        memoria dos clientes. Em janeiro rele tambem dezembro, porque o cache
        pode ser do domingo anterior. Sem ano anterior no cache, busca tudo.
        """
        antigos = _load_cache(path) if path.exists() else []
        ini = date(hoje.year - 1, 12, 1) if hoje.month == 1 else ini_ano
        ini = max(ini, ini_hist)
        guardados = [x for x in antigos if x.get(campo) and x[campo][:10] < ini.isoformat()]
        if ini_hist < ini and not guardados:
            print(f"  [historico] cache sem os anos anteriores: buscando desde {ini_hist}")
            ini = ini_hist
        # Um ano por consulta: o Trinks recusa (400) intervalo maior que um ano.
        novos = [x for ano in range(ini.year, fim_ano.year + 1)
                 for x in buscar(max(ini, date(ano, 1, 1)), date(ano, 12, 31))]
        trocados = len(antigos) - len(guardados)
        if len(novos) < 0.8 * trocados:
            # Resposta vazia ou pela metade onde ja havia registro e falha da API.
            print(f"::warning::[historico] Trinks devolveu {len(novos)} de {trocados} registros; mantido o cache anterior")
            return antigos
        linhas = guardados + novos
        _save_cache(path, linhas)
        return linhas

    def _sem_historico(path, campo):
        """True se a loja abriu em ano anterior e o cache nao tem nada de la."""
        return ini_hist < ini_ano and not any(
            str(x.get(campo) or "9")[:10] < ini_ano.isoformat() for x in _load_cache(path))

    cache_existe = AGEND_ANO_CACHE.exists()
    virada = cache_existe and (_cache_antes_do_mes(AGEND_ANO_CACHE)
                               or _sem_historico(AGEND_ANO_CACHE, "dataHoraInicio"))
    semanal = cache_existe and _semanal_pendente(AGEND_ANO_CACHE)
    if semanal or not cache_existe or virada:
        motivo = ("domingo · refresh semanal" if semanal
                  else "virada do mês ou histórico faltando" if virada else "cache miss")
        print(f"[fetch] agendamentos ANO ({motivo})...")
        agend_ano = _reler_ano(AGEND_ANO_CACHE, "dataHoraInicio", lambda ini, fim: t.paginate(
            "/v1/agendamentos", {"dataInicio": ini.isoformat(), "dataFim": fim.isoformat()}))
        print(f"  {len(agend_ano)} agendamentos · cache atualizado")
    else:
        cache_data = json.loads(AGEND_ANO_CACHE.read_text(encoding="utf-8"))
        agend_ano = cache_data.get("payload") or []
        cache_ger = cache_data.get("gerado_em", "?")[:10]
        print(f"[fetch] agendamentos ANO (cache local · último domingo {cache_ger})")

    # Sempre puxa o MÊS CORRENTE fresh — cancelamentos, "em atendimento agora",
    # atendimentos novos entram aqui e sobrescrevem o range mensal do cache.
    print("[fetch] agendamentos MÊS corrente (fresh)...")
    agend_mes = list(t.paginate("/v1/agendamentos", {"dataInicio": ini_mes.isoformat(), "dataFim": fim_mes.isoformat()}))
    print(f"  {len(agend_mes)} agendamentos do mês")
    # O mapa de escala (scripts/densidade_dow.py) roda num passo separado e so
    # lia o cache do ano, que avanca aos domingos: a semana corrente ficava
    # fora do mapa ate o domingo seguinte (visto em 18/12/2026). Mesma saida
    # do transacoes_mes_cache. Arquivo de cofre (tem cliente).
    try:
        (DATA_UNIT / "agendamentos_mes_cache.json").write_text(json.dumps({
            "gerado_em": datetime.now(BRT).isoformat(timespec="seconds"),
            "mes": ini_mes.isoformat()[:7],
            "payload": agend_mes,
        }, ensure_ascii=False), encoding="utf-8")
    except Exception as _e:
        print(f"  [warn] agendamentos_mes_cache nao gravado: {_e}")

    # Merge: cache ano SEM mês corrente + mês corrente fresh
    ini_mes_iso = ini_mes.isoformat()
    fim_mes_iso = fim_mes.isoformat()
    agend = [a for a in agend_ano
             if a.get("dataHoraInicio")
             and not (ini_mes_iso <= a["dataHoraInicio"][:10] <= fim_mes_iso)]
    agend.extend(agend_mes)
    print(f"[fetch] agendamentos merged: {len(agend)} total")

    # === TRANSAÇÕES · mesma estratégia dos agendamentos ===
    TRANSAC_ANO_CACHE = DATA_UNIT / "transacoes_ano_cache.json"
    cache_tx_existe = TRANSAC_ANO_CACHE.exists()
    virada_tx = cache_tx_existe and (_cache_antes_do_mes(TRANSAC_ANO_CACHE)
                                     or _sem_historico(TRANSAC_ANO_CACHE, "dataHora"))
    semanal_tx = cache_tx_existe and _semanal_pendente(TRANSAC_ANO_CACHE)
    if semanal_tx or not cache_tx_existe or virada_tx:
        motivo = ("domingo · refresh semanal" if semanal_tx
                  else "virada do mês ou histórico faltando" if virada_tx else "cache miss")
        print(f"[fetch] transacoes ANO ({motivo})...")
        transac_ano = _reler_ano(TRANSAC_ANO_CACHE, "dataHora",
                                 lambda ini, fim: _transacoes(t, ini, fim))
        print(f"  {len(transac_ano)} transações · cache atualizado")
    else:
        cache_tx = json.loads(TRANSAC_ANO_CACHE.read_text(encoding="utf-8"))
        transac_ano = cache_tx.get("payload") or []
        cache_ger = cache_tx.get("gerado_em", "?")[:10]
        print(f"[fetch] transacoes ANO (cache local · último domingo {cache_ger})")

    print("[fetch] transacoes MÊS corrente (fresh)...")
    transac_mes = _transacoes(t, ini_mes, fim_mes)
    print(f"  {len(transac_mes)} transações do mês")
    # O cache do ano só avança aos domingos e o mês corrente não era guardado:
    # a aba Comissões (scripts/comissao_quinzena.py) lia o Trinks com até 6 dias
    # de atraso e, no dia 15, mostrava a quinzena de 1 a 14 pela metade
    # (visto em 18/11/2026: "até 15/11"). Arquivo de cofre (tem cliente).
    try:
        (DATA_UNIT / "transacoes_mes_cache.json").write_text(json.dumps({
            "gerado_em": datetime.now(BRT).isoformat(timespec="seconds"),
            "mes": ini_mes_iso[:7],
            "payload": transac_mes,
        }, ensure_ascii=False), encoding="utf-8")
    except Exception as _e:
        print(f"  [warn] transacoes_mes_cache nao gravado: {_e}")

    # Merge: cache ano SEM mês corrente + mês corrente fresh
    transac = [x for x in transac_ano
               if x.get("dataHora")
               and not (ini_mes_iso <= x["dataHora"][:10] <= fim_mes_iso)]
    transac.extend(transac_mes)
    print(f"[fetch] transacoes merged: {len(transac)} total")

    # Clientes atendidos nos ultimos 3 dias, para o pos-venda da pagina da
    # recepcao. O cache do ano so avanca aos domingos e o mes corrente nao e
    # guardado, entao "ontem" nunca existia la. Arquivo de cofre (tem nome).
    try:
        _lim = (datetime.now(BRT).date() - timedelta(days=3)).isoformat()
        _rec = {}
        for _x in transac:
            _d = str(_x.get("dataHora") or "")[:10]
            _c = _x.get("cliente") or {}
            if _d >= _lim and _c.get("id") and _c.get("nome"):
                _rec[(_d, _c["id"])] = {"dia": _d, "id": _c["id"], "nome": _c["nome"]}
        (DATA_UNIT / "recepcao_ontem.json").write_text(
            json.dumps(sorted(_rec.values(), key=lambda r: (r["dia"], r["nome"])), ensure_ascii=False),
            encoding="utf-8")
    except Exception as _e:
        print(f"  [warn] recepcao_ontem nao gravado: {_e}")

    # Fast Retoque por cliente (para o bloco de retoque da pagina da recepcao):
    # quem ja fez (ultimo dia e quantas vezes) e quem faz escova com frequencia e nunca fez.
    try:
        _ret, _esc = {}, {}
        for _x in transac:
            _c = _x.get("cliente") or {}
            _id, _nm, _dia = _c.get("id"), _c.get("nome"), str(_x.get("dataHora") or "")[:10]
            if not (_id and _nm and _dia):
                continue
            for _s in (_x.get("servicos") or []):
                _n = str(_s.get("nome") or "").upper()
                if "RETOQUE" in _n:
                    _r = _ret.setdefault(_id, {"id": _id, "nome": _nm, "dias": set()})
                    _r["dias"].add(_dia)
                elif "ESCOVA" in _n and "MEGA" not in _n:
                    _e = _esc.setdefault(_id, {"id": _id, "nome": _nm, "dias": set()})
                    _e["dias"].add(_dia)
        _out = {
            "retoque": [{"id": r["id"], "nome": r["nome"], "ultimo": max(r["dias"]), "n": len(r["dias"])} for r in _ret.values()],
            "escova_sem_retoque": [{"id": e["id"], "nome": e["nome"], "dias_escova": len(e["dias"]), "ultima": max(e["dias"])}
                                   for e in _esc.values() if e["id"] not in _ret and len(e["dias"]) >= 4],
        }
        (DATA_UNIT / "recepcao_retoque.json").write_text(json.dumps(_out, ensure_ascii=False), encoding="utf-8")
    except Exception as _e:
        print(f"  [warn] recepcao_retoque nao gravado: {_e}")

    # === CLIENTES LISTA · cache 12h (base muda pouco durante o dia) ===
    # incluirEtiquetas=true: cada cliente vem com etiquetasAssociadas populado
    # (segmentacao manual do BackOffice: VIP, aniversariante, etc). Custo zero
    # de req extra — mesma chamada, campo adicional.
    if _cache_valido(CLIENTES_LISTA_CACHE, TTL_CLI_LISTA_HORAS):
        clientes = _load_cache(CLIENTES_LISTA_CACHE)
        print(f"[fetch] clientes: {len(clientes)} (cache local · <{TTL_CLI_LISTA_HORAS}h)")
    else:
        print("[fetch] clientes (com etiquetas)...")
        clientes = list(t.paginate("/v1/clientes", {"incluirEtiquetas": "true"}))
        print(f"  {len(clientes)} clientes")
        _save_cache(CLIENTES_LISTA_CACHE, clientes)

    # === PROFISSIONAIS · cache 7 dias (mudança rara) ===
    # Formato do cache v2: {"prof_map": {id: nome}, "prof_meta": {id: {...}}}.
    # prof_map indexa por AMBOS `id` e `idProfissional` (chaves diferentes que o Trinks
    # devolve: `id` no cadastro, `idProfissional` no vínculo com estabelecimento) —
    # resolve o bug do executor aparecer como "Prof desligado" quando idProfissional
    # do serviço não bate com `id` do cadastro.
    prof_map_global = {}
    prof_meta_global = {}
    cache_ok = False
    if _cache_valido(PROF_CACHE, TTL_PROF_HORAS):
        payload_cache = _load_cache(PROF_CACHE)
        if isinstance(payload_cache, dict) and "prof_map" in payload_cache:
            prof_map_global = {int(k): v for k, v in payload_cache["prof_map"].items()}
            prof_meta_global = {int(k): v for k, v in (payload_cache.get("prof_meta") or {}).items()}
            cache_ok = True
            print(f"[fetch] profissionais: {len(prof_meta_global)} cadastros · {len(prof_map_global)} chaves (cache v2 · <{TTL_PROF_HORAS}h)")
    if not cache_ok:
        print("[fetch] profissionais (v2 · id + idProfissional + metadata)...")
        for ativo_flag in ("true", "false"):
            try:
                prof_lista = list(t.paginate("/v1/profissionais", {"ativo": ativo_flag}))
                for p in prof_lista:
                    pid = p.get("id")
                    id_prof_vinc = p.get("idProfissional")  # chave usada em servicos[].idProfissionalQueRealizouServico
                    nome = (p.get("nome") or "").strip().title()
                    if not nome:
                        continue
                    # Indexa por AMBAS as chaves apontando pro mesmo nome
                    if pid: prof_map_global[pid] = nome
                    if id_prof_vinc and id_prof_vinc != pid:
                        prof_map_global[id_prof_vinc] = nome
                    # Metadata rica pro ranking/insights (função, status, agenda, apelido)
                    if pid:
                        prof_meta_global[pid] = {
                            "nome": nome,
                            "apelido": (p.get("apelido") or "").strip(),
                            "funcao": (p.get("funcao") or "").strip() if isinstance(p.get("funcao"), str) else ((p.get("funcao") or {}).get("nome") or "").strip(),
                            "status": p.get("status") or ("ativo" if ativo_flag == "true" else "inativo"),
                            "possui_agenda": bool(p.get("possuiAgenda")),
                            "id_profissional": id_prof_vinc,
                            "genero": (p.get("genero") or "").strip()[:1].upper(),
                        }
            except Exception as e:
                print(f"  [warn] /v1/profissionais ativo={ativo_flag} falhou: {e}")
        _save_cache(PROF_CACHE, {"prof_map": prof_map_global, "prof_meta": prof_meta_global})
        print(f"  {len(prof_meta_global)} cadastros · {len(prof_map_global)} chaves indexadas (id + idProfissional)")
    analisar._prof_id_nome_cache = prof_map_global

    # === CATÁLOGO SERVIÇOS · /v1/servicos (cache 7d) ===
    # Preço-tabela oficial (source of truth) pra comparar contra preço mediano praticado.
    # Detecta descontos sistemáticos ou serviços cobrados acima da tabela.
    servicos_catalogo = []
    if _cache_valido(SERV_CACHE, TTL_CATALOGO_HORAS):
        servicos_catalogo = _load_cache(SERV_CACHE)
        print(f"[fetch] servicos catalogo: {len(servicos_catalogo)} (cache · <{TTL_CATALOGO_HORAS}h)")
    else:
        print("[fetch] servicos catalogo...")
        try:
            servicos_catalogo = list(t.paginate("/v1/servicos"))
            _save_cache(SERV_CACHE, servicos_catalogo)
            print(f"  {len(servicos_catalogo)} serviços no catálogo")
        except Exception as e:
            print(f"  [warn] /v1/servicos falhou: {e}")

    tabela_precos = {}
    for s in servicos_catalogo:
        nome = (s.get("nome") or "").strip()
        preco = float(s.get("preco") or s.get("valor") or 0)
        if nome and preco > 0:
            tabela_precos[nome] = {"preco": preco, "duracao": s.get("duracaoEmMinutos") or 0,
                                    "categoria": (s.get("categoria") or {}).get("nome") if isinstance(s.get("categoria"), dict) else s.get("categoria")}

    # === PRODUTOS CATÁLOGO · cache 7d (mesma cadencia dos servicos) ===
    # Descoberto no probe: /v1/produtos retorna 169 SKUs cadastrados.
    # Cachear pra enriquecer ranking_produtos com categoria + preco tabela.
    PROD_CACHE = DATA_UNIT / "produtos_cache.json"
    produtos_catalogo = []
    if _cache_valido(PROD_CACHE, TTL_CATALOGO_HORAS):
        produtos_catalogo = _load_cache(PROD_CACHE)
        print(f"[fetch] produtos catalogo: {len(produtos_catalogo)} (cache · <{TTL_CATALOGO_HORAS}h)")
    else:
        print("[fetch] produtos catalogo...")
        try:
            produtos_catalogo = list(t.paginate("/v1/produtos"))
            _save_cache(PROD_CACHE, produtos_catalogo)
            print(f"  {len(produtos_catalogo)} produtos no catálogo")
        except Exception as e:
            print(f"  [warn] /v1/produtos falhou: {e}")

    produtos_tabela = {}   # nome_normalizado → {preco, categoria, id}
    for p in produtos_catalogo:
        nome = (p.get("nome") or "").strip()
        if not nome: continue
        produtos_tabela[nome] = {
            "id": p.get("id"),
            "preco": float(p.get("preco") or p.get("valor") or 0),
            "categoria": ((p.get("categoria") or {}).get("nome") if isinstance(p.get("categoria"), dict) else p.get("categoria")) or "",
        }

    # === COMISSÕES · /v1/profissionais/comissoes ===
    # Endpoint existe (200 OK) mas está sem cadastro no Trinks hoje (totalRecords=0).
    # Código pronto pra ler quando comissão for cadastrada no Trinks — evita novo deploy.
    comissoes_data = {"habilitado": False, "n_regras": 0, "regras": [], "obs": ""}
    try:
        cm_resp = t.get("/v1/profissionais/comissoes", {"pageSize": 200})
        regras = cm_resp.get("data") if isinstance(cm_resp, dict) else []
        if regras:
            comissoes_data["habilitado"] = True
            comissoes_data["n_regras"] = len(regras)
            for r in regras:
                pid = r.get("idProfissional") or r.get("id")
                nome_prof = prof_map_global.get(pid) or (prof_meta_global.get(pid) or {}).get("nome") or f"ID {pid}"
                comissoes_data["regras"].append({
                    "profissional_id": pid,
                    "profissional": nome_prof,
                    "servico": (r.get("servico") or {}).get("nome") if isinstance(r.get("servico"), dict) else r.get("servico"),
                    "percentual": r.get("percentual") or r.get("valorPercentual"),
                    "valor_fixo": r.get("valorFixo"),
                    "tipo": r.get("tipo") or r.get("tipoComissao"),
                })
            print(f"[comissoes] {len(regras)} regras cadastradas no Trinks")
        else:
            comissoes_data["obs"] = "endpoint OK mas sem regras cadastradas no Trinks"
            print("[comissoes] endpoint OK · totalRecords=0 (cadastrar no Trinks pra ativar)")
    except Exception as e:
        comissoes_data["obs"] = f"falha ao ler: {type(e).__name__}"
        print(f"[comissoes] falha (não-fatal): {e}")

    # === ENRIQUECIMENTO: buscar clienteDetalhes via /v1/clientes/{id} (com cache) ===
    # A rota lista traz o básico, mas /v1/clientes/{id} traz dataNascimento, endereço,
    # comoNosConheceu, gênero, cpf, email, etc. Cachear em data/clientes_detalhes.json
    # pra não queimar cota a cada refresh.
    detalhes_cache = {}
    if CLIENTES_CACHE.exists():
        try:
            detalhes_cache = json.loads(CLIENTES_CACHE.read_text(encoding="utf-8"))
        except Exception:
            detalhes_cache = {}
    # ⚡ DEFESA DE COTA: só enriquecer IDs que realmente têm visita registrada.
    # Base cadastrada tem MUITO cliente inativo (walk-in que passou uma vez e nunca
    # mais). Detalhar todos queima cota sem retorno. Só quem visitou aparece nas
    # análises → só quem visitou merece detalhe rico.
    ids_com_visita = {str((a.get("cliente") or {}).get("id"))
                      for a in agend if (a.get("cliente") or {}).get("id")}
    ids_hoje = {str(c.get("id")) for c in clientes if c.get("id")} & ids_com_visita
    ids_ja_cacheados = set(detalhes_cache.keys())
    ids_novos = list(ids_hoje - ids_ja_cacheados)
    # Cache miss → buscar. Limite defensivo (evita queimar cota se ID list explode)
    MAX_FETCH_POR_RUN = 50  # antes 200 — reduzido pra proteger cota mensal (10k/mês)
    if len(ids_novos) > MAX_FETCH_POR_RUN:
        print(f"[detalhes] {len(ids_novos)} clientes novos c/ visita; limitando a {MAX_FETCH_POR_RUN} nesta run")
        ids_novos = ids_novos[:MAX_FETCH_POR_RUN]
    if ids_novos:
        print(f"[detalhes] buscando {len(ids_novos)} clientes novos via /v1/clientes/{{id}}")
        for i, cid in enumerate(ids_novos, 1):
            try:
                det = t.get(f"/v1/clientes/{cid}")
                if isinstance(det, dict):
                    detalhes_cache[cid] = det
                if i % 25 == 0:
                    print(f"  {i}/{len(ids_novos)}...")
            except Exception as e:
                print(f"  [detalhes] {cid} falhou: {e}")
        # Persistir cache
        CLIENTES_CACHE.write_text(json.dumps(detalhes_cache, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[detalhes] cache atualizado · total {len(detalhes_cache)} clientes")
    cad_map = {}
    aniv_map = {}         # {id: (mm, dd, nome)}
    tel_map = {}          # {id: "+55 11 9XXXX-XXXX"}
    canal_map = {}        # {id: comoNosConheceu} · Instagram/WhatsApp/indicação
    genero_map = {}       # {id: F|M|Outro}
    bairro_map = {}       # {id: bairro}
    obs_map = {}          # {id: observacoes} · alergias, preferências
    email_map = {}
    etiquetas_map = {}    # {id: [etiqueta1, etiqueta2]} · segmentacao manual BackOffice
    etiquetas_ctr = Counter()  # freq das etiquetas na base ativa
    for c in clientes:
        cid = c.get("id")
        if not cid: continue
        if c.get("dataCadastro"):
            try: cad_map[cid] = parse_trinks_dt(c["dataCadastro"])
            except Exception: pass
        # Telefone (formato: {"ddi":"55","ddd":"11","telefone":"XXX"})
        tels = c.get("telefones") or []
        if tels and isinstance(tels[0], dict):
            t0 = tels[0]
            ddi = t0.get("ddi") or "55"; ddd = t0.get("ddd") or ""; num = t0.get("telefone") or ""
            if num:
                # Formato brasileiro padrão
                if len(num) == 9: num_fmt = f"{num[:5]}-{num[5:]}"
                elif len(num) == 8: num_fmt = f"{num[:4]}-{num[4:]}"
                else: num_fmt = num
                tel_map[cid] = f"+{ddi} ({ddd}) {num_fmt}"
        # Detalhes ricos (do cache)
        det = detalhes_cache.get(str(cid)) or {}
        # dataNascimento — pode estar no top-level ou nos detalhes
        dn_str = c.get("dataNascimento") or det.get("dataNascimento")
        if dn_str:
            try:
                dn = parse_trinks_dt(dn_str)
                aniv_map[cid] = (dn.month, dn.day, c.get("nome") or det.get("nome") or "")
            except Exception: pass
        # comoNosConheceu — canal de aquisição.
        # O Trinks devolve um objeto {"id": 941, "descricao": "Instagram"}. O código
        # antigo lia canal.get("nome"), chave que não existe nessa rota: o resultado
        # era None para TODO cliente, e o painel mostrava "cobertura 0%" com 328
        # clientes sem dado — quando na verdade ~69% da base tem o canal preenchido.
        # Por isso o funil caía nos cenários de ROAS chutados em vez de usar a
        # atribuição real. Aceita 'descricao' e 'nome' para não quebrar se a rota mudar.
        canal = det.get("comoNosConheceu")
        if canal:
            if isinstance(canal, str):
                nome_canal = canal
            elif isinstance(canal, dict):
                nome_canal = canal.get("descricao") or canal.get("nome") or ""
            else:
                nome_canal = ""
            nome_canal = nome_canal.strip().title()
            if nome_canal:
                canal_map[cid] = nome_canal
        # gênero / sexo
        g = det.get("genero") or det.get("sexo")
        if g:
            g_str = str(g).strip().upper()[:1]
            genero_map[cid] = g_str if g_str in "FM" else "O"
        # endereço → bairro
        end = det.get("endereco") or {}
        if isinstance(end, dict):
            bairro = end.get("bairro") or ""
            if bairro: bairro_map[cid] = bairro.strip().title()
        # observações
        obs = det.get("observacoes")
        if obs and str(obs).strip():
            obs_map[cid] = str(obs).strip()[:200]
        # email
        em = c.get("email") or det.get("email")
        if em: email_map[cid] = em
        # etiquetasAssociadas — vem do listing quando incluirEtiquetas=true;
        # tambem cai pro detalhes_cache. Cada etiqueta pode ser string ou dict
        # {id, nome}. Normaliza pra lista de strings limpas.
        raw_etq = c.get("etiquetasAssociadas") or det.get("etiquetasAssociadas") or []
        etqs = []
        for e in raw_etq:
            if isinstance(e, str) and e.strip():
                etqs.append(e.strip())
            elif isinstance(e, dict):
                _n = (e.get("nome") or e.get("descricao") or "").strip()
                if _n: etqs.append(_n)
        if etqs:
            etiquetas_map[cid] = etqs
            for _e in etqs:
                etiquetas_ctr[_e] += 1

    # === PROFS HISTÓRICAS (removidas do BackOffice) ===
    # /v1/profissionais lista só ativas/inativas. Profs completamente
    # removidas do BackOffice não aparecem no listing E o endpoint
    # /v1/profissionais/{id} devolve {"data":[],"totalRecords":0} (200 vazio,
    # nao 404). Elas viravam "Prof desligado #ID" no ranking de comissoes.
    #
    # Estrategia unica: arquivo manual data/prof_overrides.json mapeia
    # IDs orfãos → nomes reais. Rodrigo/Kely preenchem quando quiserem.
    # Enquanto null, cai no fallback "Prof desligado #ID".
    ids_orfaos = set()
    for tx in transac:
        for s in (tx.get("servicos") or []):
            exec_id = s.get("idProfissionalQueRealizouServico")
            if exec_id and exec_id not in prof_map_global:
                ids_orfaos.add(exec_id)
    if ids_orfaos:
        # Aplica overrides manuais
        # Overrides por-unidade primeiro; senao, fallback pra shared
        override_path = DATA_UNIT / "prof_overrides.json"
        if not override_path.exists():
            override_path = REPO_ROOT / "data" / "prof_overrides.json"
        overrides = {}
        if override_path.exists():
            try:
                _ovr = json.loads(override_path.read_text(encoding="utf-8"))
                for k, v in (_ovr.get("profs") or {}).items():
                    if v and str(v).strip():
                        overrides[int(k)] = str(v).strip().title()
            except Exception as e:
                print(f"  [warn] prof_overrides.json invalido: {e}")

        n_resolvidos = 0
        pendentes = []
        for pid in sorted(ids_orfaos):
            nome = overrides.get(pid)
            if nome:
                prof_map_global[pid] = nome
                prof_meta_global[pid] = {
                    "nome": nome, "apelido": "", "funcao": "",
                    "status": "historico_override", "possui_agenda": False,
                    "id_profissional": pid, "genero": "",
                }
                n_resolvidos += 1
            else:
                pendentes.append(pid)

        print(f"[fetch] profs orfaos: {len(ids_orfaos)} IDs · {n_resolvidos} via override, {len(pendentes)} pendentes")
        if pendentes:
            print(f"  IDs pendentes (preencher em data/prof_overrides.json): {pendentes}")

        if n_resolvidos:
            _save_cache(PROF_CACHE, {"prof_map": prof_map_global, "prof_meta": prof_meta_global})
            analisar._prof_id_nome_cache = prof_map_global

    # Análises por período
    a_anual = analisar(agend, transac, ini_ano, fim_ano)
    a_mensal = analisar(agend, transac, ini_mes, fim_mes)
    a_semanal = analisar(agend, transac, seg, dom)
    a_diario = analisar(agend, transac, hoje, hoje)

    # === HISTÓRICO NAVEGÁVEL: semanas e dias ===
    # Permite que o dashboard permita navegar ◀ ▶ entre períodos passados.
    historico_semanas = {}
    d = ini_hist - timedelta(days=ini_hist.weekday())  # segunda da semana de ini_hist
    while d <= hoje:
        d_dom = d + timedelta(days=6)
        ini_sem = max(d, ini_hist)
        fim_sem = min(d_dom, hoje)
        a = analisar(agend, transac, ini_sem, fim_sem)
        if a["kpis"]["atend_fin"] > 0 or a["kpis"]["atend_total"] > 0:
            iso_year, iso_week, _ = d.isocalendar()
            kw = f"{iso_year}-W{iso_week:02d}"
            historico_semanas[kw] = {
                "periodo_ini": ini_sem.isoformat(),
                "periodo_fim": fim_sem.isoformat(),
                "kpis": a["kpis"],
                "categorias": a.get("categorias", {}),
                "novos_vs_recorr": novos_vs_recorr(
                    [x for x in agend if (x.get("status") or {}).get("nome") == "Finalizado"
                     and x.get("dataHoraInicio")
                     and ini_sem <= parse_trinks_dt(x["dataHoraInicio"]).date() <= fim_sem],
                    cad_map, ini_sem),
            }
        d += timedelta(days=7)

    # Últimos 60 dias com atendimentos
    historico_dias = {}
    for i in range(60):
        dd = hoje - timedelta(days=i)
        if dd < ini_hist: break
        a = analisar(agend, transac, dd, dd)
        if (a["kpis"]["atend_fin"] > 0 or a["kpis"]["atend_total"] > 0
                or (a["kpis"].get("caixa") or 0) > 0):
            historico_dias[dd.isoformat()] = {
                "kpis": a["kpis"],
                "categorias": a.get("categorias", {}),
            }

    # Caixa de cada dia desde a abertura, para os avisos de recorde do painel:
    # historico_dias so guarda 60 dias (em 25/12/2026 outubro valia 5 dias).
    caixa_dia = defaultdict(float)
    for _tx in transac:
        if _tx.get("dataReferencia") or _tx.get("dataHora"):
            _d = data_da_venda(_tx).date()
            if ini_hist <= _d <= hoje:
                caixa_dia[_d.isoformat()] += float(_tx.get("totalPagar") or 0)
    # Dia anterior ao historico em cache: aproveita o do painel anterior.
    try:
        _ant = json.loads(OUT_JSON.read_text(encoding="utf-8")) if OUT_JSON.exists() else {}
        for _k, _v in ((_ant.get("historico") or {}).get("caixa_dia") or {}).items():
            if _k < ini_hist.isoformat():
                caixa_dia[_k] = _v
    except Exception as e:
        print(f"  [warn] caixa_dia: anos anteriores nao lidos, recordes ficam desligados: {e}")
    caixa_dia = {k: brl_round(v) for k, v in sorted(caixa_dia.items()) if v > 0}

    fin_mes = [a for a in agend if (a.get("status") or {}).get("nome") == "Finalizado"
               and a.get("dataHoraInicio")
               and ini_mes <= parse_trinks_dt(a["dataHoraInicio"]).date() <= fim_mes]
    nvr_mes = novos_vs_recorr(vendas_como_atendimentos(transac, ini_mes, fim_mes), cad_map, ini_mes,
                              transac_periodo=transac, ini_periodo=ini_mes, fim_periodo=fim_mes)

    # novos_vs_recorr também pra semanal e anual (B5 · usa totalPagar por cliente)
    fin_sem = [a for a in agend if (a.get("status") or {}).get("nome") == "Finalizado"
               and a.get("dataHoraInicio") and seg <= parse_trinks_dt(a["dataHoraInicio"]).date() <= dom]
    nvr_sem = novos_vs_recorr(vendas_como_atendimentos(transac, seg, dom), cad_map, seg,
                              transac_periodo=transac, ini_periodo=seg, fim_periodo=dom)
    fin_ano = [a for a in agend if (a.get("status") or {}).get("nome") == "Finalizado"
               and a.get("dataHoraInicio") and ini_ano <= parse_trinks_dt(a["dataHoraInicio"]).date() <= fim_ano]
    # Para o ano usamos 'visitas_no_periodo': novo = 1 atend, recorrente = 2+
    # (a lógica 'cadastro_vs_periodo' zera os recorrentes quando a loja abriu
    # dentro do período — todos os clientes ficam classificados como novos)
    # Do 2o ano em diante o cadastro separa de verdade: cliente de 2026 que
    # voltou uma vez em 2027 nao e "novo".
    nvr_ano = novos_vs_recorr(fin_ano, cad_map, ini_ano,
                              criterio="visitas_no_periodo" if ini_hist == ini_ano else "cadastro_vs_periodo",
                              transac_periodo=transac, ini_periodo=ini_ano, fim_periodo=fim_ano)

    # Mesma base do top_ltv (desde a abertura), para a revisao semanal da agencia.
    nvr_abertura = novos_vs_recorr(
        [a for a in agend if (a.get("status") or {}).get("nome") == "Finalizado" and a.get("dataHoraInicio")],
        cad_map, ini_hist, criterio="visitas_no_periodo",
        transac_periodo=transac, ini_periodo=ini_hist, fim_periodo=fim_ano)

    ltv_ano = top_ltv(agend, transac, ini_hist, fim_ano, tel_map=tel_map, aniv_map=aniv_map)

    # === Semana anterior — MESMA JANELA (apples-to-apples) ===
    # Se hoje é quarta (3 dias na semana atual: seg-ter-qua), comparar com
    # seg-ter-qua da semana passada — não com a semana inteira anterior.
    seg_ant = seg - timedelta(days=7)
    dias_semana_atu = (hoje - seg).days  # 0=seg, 1=ter, ..., 6=dom
    fim_janela_sem_ant = seg_ant + timedelta(days=dias_semana_atu)
    a_sem_ant = analisar(agend, transac, seg_ant, fim_janela_sem_ant)
    dom_ant_full = seg_ant + timedelta(days=6)
    semana_anterior = {
        "periodo_ini": seg_ant.isoformat(),
        "periodo_fim": fim_janela_sem_ant.isoformat(),
        "janela_dias": dias_semana_atu + 1,
        "sem_completa_fim": dom_ant_full.isoformat(),
        "caixa": a_sem_ant["kpis"]["caixa"], "atend_fin": a_sem_ant["kpis"]["atend_fin"],
        "faturamento_apurado": a_sem_ant["kpis"].get("faturamento_apurado", a_sem_ant["kpis"]["caixa"]),
        "n_trans": a_sem_ant["kpis"]["n_trans"], "ticket_trans": a_sem_ant["kpis"]["ticket_trans"],
        "ticket_medio": a_sem_ant["kpis"]["ticket_medio"],
        "total_recebido_trinks": a_sem_ant["kpis"]["total_recebido_trinks"],
        "n_trans_com_pagto": a_sem_ant["kpis"]["n_trans_com_pagto"],
        "cliente_dia": a_sem_ant["kpis"]["cliente_dia"],
        "dias_op": a_sem_ant["kpis"]["dias_op"],
    }

    # === Mês anterior — MESMA JANELA de dias (comparação direta) ===
    # Setembro 01-03 vs Agosto 01-03 — mesmos dias corridos, apples-to-apples.
    # É a comparação mais literal: "aos mesmos dias do mês passado, como
    # estávamos?". Sem média, sem projeção — só o número que existiu.
    if hoje.month == 1:
        ini_mes_ant = date(hoje.year - 1, 12, 1)
    else:
        ini_mes_ant = date(hoje.year, hoje.month - 1, 1)
    ult_dia_mes_ant = monthrange(ini_mes_ant.year, ini_mes_ant.month)[1]
    fim_janela_ant = date(ini_mes_ant.year, ini_mes_ant.month, min(hoje.day, ult_dia_mes_ant))
    a_mes_ant = analisar(agend, transac, ini_mes_ant, fim_janela_ant)
    mes_anterior_kpis = {
        "periodo_ini": ini_mes_ant.isoformat(),
        "periodo_fim": fim_janela_ant.isoformat(),
        "janela_dias": hoje.day,
        "caixa": a_mes_ant["kpis"]["caixa"], "atend_fin": a_mes_ant["kpis"]["atend_fin"],
        "faturamento_apurado": a_mes_ant["kpis"].get("faturamento_apurado", a_mes_ant["kpis"]["caixa"]),
        "cliente_dia": a_mes_ant["kpis"]["cliente_dia"], "ticket_medio": a_mes_ant["kpis"]["ticket_medio"],
        "total_recebido_trinks": a_mes_ant["kpis"]["total_recebido_trinks"],
        "n_trans_com_pagto": a_mes_ant["kpis"]["n_trans_com_pagto"],
        "dias_op": a_mes_ant["kpis"]["dias_op"],
    }

    # === Mesmo DOW semana passada — MESMA HORA-JANELA (apples-to-apples) ===
    # Comparar hoje-13h (parcial) com quinta-passada-inteira (fechada) distorce.
    # Fix: filtrar transações/agendamentos do dia_ant até a hora atual, pra
    # ambos os lados representarem "o mesmo pedaço do dia".
    hoje_ant = hoje - timedelta(days=7)
    agora_dt = datetime.now(BRT)
    hora_num = agora_dt.hour + agora_dt.minute / 60.0
    def _no_dia_ate_hora(dt_str, dia_alvo, hora_lim):
        dt = parse_trinks_dt(dt_str)
        if not dt or dt.date() != dia_alvo: return False
        return (dt.hour + dt.minute/60.0) <= hora_lim
    agend_dia_ant_parcial = [a for a in agend
                              if a.get("dataHoraInicio")
                              and _no_dia_ate_hora(a["dataHoraInicio"], hoje_ant, hora_num)]
    transac_dia_ant_parcial = [t for t in transac
                                if t.get("dataHora")
                                and _no_dia_ate_hora(t["dataHora"], hoje_ant, hora_num)]
    a_dia_ant = analisar(agend_dia_ant_parcial, transac_dia_ant_parcial, hoje_ant, hoje_ant)
    dia_anterior_kpis = {
        "data": hoje_ant.isoformat(),
        "hora_max": round(hora_num, 2),
        "caixa": a_dia_ant["kpis"]["caixa"], "atend_fin": a_dia_ant["kpis"]["atend_fin"],
        "faturamento_apurado": a_dia_ant["kpis"].get("faturamento_apurado", a_dia_ant["kpis"]["caixa"]),
        "cliente_dia": a_dia_ant["kpis"]["cliente_dia"], "ticket_medio": a_dia_ant["kpis"]["ticket_medio"],
        "total_recebido_trinks": a_dia_ant["kpis"]["total_recebido_trinks"],
        "n_trans_com_pagto": a_dia_ant["kpis"]["n_trans_com_pagto"],
        "dias_op": a_dia_ant["kpis"]["dias_op"] or 1,  # se hora atual muito cedo, evita div/0
    }

    def _delta_pct(atual, ant):
        if not ant or ant == 0:
            return None
        return round((atual - ant) / ant * 100, 1)

    def _delta_pct_perdia(atual, ant, dias_atu, dias_ant):
        """Delta normalizado por dias COM movimento. Exposto como leitura
        secundária — ver o comentário do laço abaixo para por que não é o
        número principal."""
        if not dias_atu or not dias_ant or not ant: return None
        return _delta_pct(atual / dias_atu, ant / dias_ant)

    # Injeta deltas nos KPIs de cada aba.
    #
    # O delta principal é BRUTO, não normalizado por dia. As três referências
    # acima já são janelas de calendário alinhadas por construção — 01 a hoje
    # contra 01 ao mesmo dia do mês passado, N dias de semana contra os mesmos
    # N, o dia de hoje até a hora atual contra o mesmo DOW até a mesma hora.
    # Estando a janela igual dos dois lados, dividir por dias_op corrige uma
    # distorção que não existe e cria outra: dias_op conta dias COM movimento,
    # então um dia em que a loja abriu e não veio ninguém simplesmente sai da
    # conta e infla a média do lado que o teve.
    #
    # Caso real de 03/09/2026: agosto 01-03 teve movimento em 2 dos 3 dias
    # (02/08 ficou zerado). O per-dia comparava R$ 786 contra R$ 3.228 e
    # mostrava -75,7%; a queda real da mesma janela é -63,5%. O card dizia
    # "vs 01-03/mês passado" e entregava outro número.
    for aba, ant in [(a_mensal, mes_anterior_kpis), (a_semanal, semana_anterior),
                     (a_diario, dia_anterior_kpis)]:
        k = aba["kpis"]
        dias_atu = k.get("dias_op", 1)
        dias_ant = ant.get("dias_op", 1)
        k["caixa_delta_pct"] = _delta_pct(k.get("caixa", 0), ant.get("caixa", 0))
        k["atend_delta_pct"] = _delta_pct(k.get("atend_fin", 0), ant.get("atend_fin", 0))
        k["cliente_dia_delta_pct"] = _delta_pct(k.get("cliente_dia", 0), ant.get("cliente_dia", 0))
        # Secundários: a mesma comparação por dia com movimento, para quando a
        # pergunta for "nos dias em que abriu, rendeu mais ou menos?"
        k["caixa_delta_perdia_pct"] = _delta_pct_perdia(k.get("caixa", 0), ant.get("caixa", 0), dias_atu, dias_ant)
        k["atend_delta_perdia_pct"] = _delta_pct_perdia(k.get("atend_fin", 0), ant.get("atend_fin", 0), dias_atu, dias_ant)
        k["cliente_dia_delta_perdia_pct"] = _delta_pct_perdia(k.get("cliente_dia", 0), ant.get("cliente_dia", 0), dias_atu, dias_ant)
        k["dias_com_movimento"] = {"atual": dias_atu, "anterior": dias_ant}
        k["ticket_delta_pct"] = _delta_pct(k.get("ticket_medio", 0), ant.get("ticket_medio", 0))
        # Delta bruto também exposto pra UI mostrar quando as duas janelas SÃO comparáveis
        k["caixa_delta_bruto_pct"] = _delta_pct(k.get("caixa", 0), ant.get("caixa", 0))
        k["periodo_ant_ref"] = ant

    # === Churn early warning: clientes ≥3 visitas nos primeiros 30 dias e sumidos há 14+ dias ===
    churn_candidatos = []
    cli_visitas = defaultdict(list)  # {id: [dates]}
    cli_servicos = defaultdict(list)  # {id: [(date, servico_nome), ...]} — pra apoiar conversa WA
    cli_nome = {}
    # B4 · cli_valor agora usa CAIXA (totalPagar) por cliente, não só receita_serv.
    # Isso corrige LTV subestimado, Pareto 20, ranking top clientes, cross-sell, aniv.
    cli_valor = _cli_totalpagar_no_periodo(transac, ini_hist, fim_ano)
    for a in agend:
        if (a.get("status") or {}).get("nome") != "Finalizado": continue
        cid = (a.get("cliente") or {}).get("id")
        if cid is None: continue
        try:
            dt = parse_trinks_dt(a["dataHoraInicio"]).date()
        except Exception:
            continue
        cli_visitas[cid].append(dt)
        cli_nome[cid] = (a.get("cliente") or {}).get("nome") or ""
        _sn = ((a.get("servico") or {}).get("nome") or "").strip()
        if _sn:
            cli_servicos[cid].append((dt, _sn))
    for cid, datas in cli_visitas.items():
        if len(datas) < 3: continue
        datas_sorted = sorted(datas)
        ultima = datas_sorted[-1]
        dias_sem_vir = (hoje - ultima).days
        if dias_sem_vir >= 14:
            # Últimos 3 serviços únicos (mais recentes primeiro) pra apoiar mensagem WA
            servs_ord = sorted(cli_servicos.get(cid, []), key=lambda x: x[0], reverse=True)
            ult_servs = []
            _seen = set()
            for _dt, _nome in servs_ord:
                _n = _nome.title()
                if _n and _n not in _seen:
                    _seen.add(_n); ult_servs.append(_n)
                if len(ult_servs) >= 3: break
            churn_candidatos.append({
                "cliente": cli_nome[cid].title(),
                "n_visitas": len(datas),
                "ltv": brl_round(cli_valor[cid]),
                "ultima_visita": ultima.isoformat(),
                "dias_sem_vir": dias_sem_vir,
                "telefone": tel_map.get(cid, ""),
                "ultimos_servicos": ult_servs,
            })
    churn_candidatos.sort(key=lambda x: -x["ltv"])
    churn = {
        "n_alerta": len(churn_candidatos),
        "ltv_em_risco": brl_round(sum(c["ltv"] for c in churn_candidatos)),
        # top 50: alinhado ao limite de expansao no painel (03/10 · Rodrigo).
        # Antes era 20, mas o botao 'ver top 50' precisa de material ate 50.
        "top": churn_candidatos[:50],
    }
    # Lista COMPLETA para a pagina da recepcao (o painel so mostra os 50 primeiros).
    try:
        (DATA_UNIT / "recepcao_resgate.json").write_text(
            json.dumps(churn_candidatos, ensure_ascii=False), encoding="utf-8")
    except Exception as _e:
        print(f"  [warn] recepcao_resgate nao gravado: {_e}")

    # === Série diária de clientes NOVOS (para o funil respeitar a competência) ===
    # O funil do painel cruza gasto de mídia com clientes novos do Trinks. Enquanto
    # o número de novos era só o do mês fechado, o funil ficava travado em agosto
    # e não acompanhava a janela escolhida (Hoje / 7d / mês / 90d).
    #
    # "Novo" aqui é primeira visita de todas, não "cadastrado no período": é essa
    # a pessoa que a mídia pode ter trazido. Quem já tinha vindo antes e voltou é
    # retorno, mesmo que o cadastro seja recente. Como o fetch cobre o ano inteiro
    # desde 01/01, a primeira visita é confiável — a loja começou a operar em julho.
    primeira_visita = {cid: min(datas) for cid, datas in cli_visitas.items() if datas}
    novos_por_dia = defaultdict(lambda: {"novos": 0, "atend": 0, "receita": 0.0})
    for cid, d0 in primeira_visita.items():
        novos_por_dia[d0]["novos"] += 1
    for a in agend:
        if (a.get("status") or {}).get("nome") != "Finalizado": continue
        cid = (a.get("cliente") or {}).get("id")
        if cid is None: continue
        try:
            dt = parse_trinks_dt(a["dataHoraInicio"]).date()
        except Exception:
            continue
        # Só o atendimento do próprio dia de estreia conta como receita de novo
        if primeira_visita.get(cid) != dt: continue
        novos_por_dia[dt]["atend"] += 1
        novos_por_dia[dt]["receita"] += float(a.get("valor") or 0)
    # `receita` é só a visita de estreia — o que a janela de mídia produziu de
    # caixa imediato. `receita_ltv` é tudo que essa safra já gastou até hoje,
    # incluindo os retornos: é o retorno real da aquisição, e cresce depois que
    # a janela fecha. Os dois juntos mostram o piso e o acumulado do ROAS.
    for cid, d0 in primeira_visita.items():
        novos_por_dia[d0]["ltv"] = novos_por_dia[d0].get("ltv", 0.0) + cli_valor.get(cid, 0.0)
    serie_novos_dia = [
        {"data": d.isoformat(), "novos": v["novos"], "atend": v["atend"],
         "receita": brl_round(v["receita"]), "receita_ltv": brl_round(v.get("ltv", 0.0))}
        for d, v in sorted(novos_por_dia.items())
        if (hoje - d).days <= 180
    ]

    # === Aniversariantes próximos (14 dias) ===
    aniversariantes = []
    for cid, (mm, dd, nome) in aniv_map.items():
        # Ignora sem visita registrada (não é cliente ativo)
        if cid not in cli_visitas: continue
        try:
            aniv_ano = date(hoje.year, mm, dd)
        except ValueError:
            continue  # 29/fev em ano não-bissexto
        delta = (aniv_ano - hoje).days
        if delta < 0:
            # já passou este ano, olha ano que vem
            try:
                aniv_ano = date(hoje.year + 1, mm, dd)
                delta = (aniv_ano - hoje).days
            except ValueError:
                continue
        if 0 <= delta <= 14:
            aniversariantes.append({
                "cliente": (nome or "").title(),
                "data_aniv": f"{dd:02d}/{mm:02d}",
                "dias": delta,
                "n_visitas": len(cli_visitas.get(cid, [])),
                "ltv": brl_round(cli_valor.get(cid, 0)),
                "telefone": tel_map.get(cid, ""),
            })
    aniversariantes.sort(key=lambda x: (x["dias"], -x["ltv"]))

    # === Segmentação (canal aquisição / gênero / bairro) — só de clientes ativos no ano ===
    ativos_ids = {cid for cid in cli_visitas.keys()}
    ativos_receita = defaultdict(float)  # {id: receita_ano}
    for a in fin_ano:
        cid = (a.get("cliente") or {}).get("id")
        if cid and cid in ativos_ids:
            ativos_receita[cid] += float(a.get("valor") or 0)

    def _agrupa_seg(mapa, ativos, receitas):
        agg = defaultdict(lambda: {"n": 0, "receita": 0.0})
        sem_dado = {"n": 0, "receita": 0.0}
        for cid in ativos:
            valor = receitas.get(cid, 0)
            chave = mapa.get(cid)
            if chave:
                agg[chave]["n"] += 1
                agg[chave]["receita"] += valor
            else:
                sem_dado["n"] += 1
                sem_dado["receita"] += valor
        total_r = sum(v["receita"] for v in agg.values()) + sem_dado["receita"] or 1
        result = sorted(
            [{"nome": k, "n_clientes": v["n"], "receita": brl_round(v["receita"]),
              "pct_receita": round(v["receita"] / total_r * 100, 1),
              "ticket_medio_cliente": brl_round(v["receita"] / max(v["n"], 1))}
             for k, v in agg.items()],
            key=lambda x: -x["receita"]
        )
        return {
            "cobertura_pct": round((sum(v["n"] for v in agg.values()) / max(len(ativos), 1)) * 100, 1),
            "sem_dado": {"n": sem_dado["n"], "receita": brl_round(sem_dado["receita"])},
            "top": result,
        }

    seg_canal = _agrupa_seg(canal_map, ativos_ids, ativos_receita)

    # O mesmo canal, mas desde a abertura: a verba de mídia não recomeça em 1º/jan (funil_roas.py).
    receita_abert = defaultdict(float)
    for a in agend:
        cid = (a.get("cliente") or {}).get("id")
        if (cid and (a.get("status") or {}).get("nome") == "Finalizado" and a.get("dataHoraInicio")
                and ini_hist <= parse_trinks_dt(a["dataHoraInicio"]).date() <= fim_ano):
            receita_abert[cid] += float(a.get("valor") or 0)
    kpis_abert = analisar(agend, transac, ini_hist, fim_ano)["kpis"]
    desde_abertura = {"receita_serv": kpis_abert["receita_serv"], "dias_op": kpis_abert["dias_op"],
                      "seg_canal": _agrupa_seg(canal_map, set(receita_abert), receita_abert)}
    seg_genero = _agrupa_seg(genero_map, ativos_ids, ativos_receita)
    seg_bairro = _agrupa_seg(bairro_map, ativos_ids, ativos_receita)

    # Clientes com observações (VIP alert)
    obs_alertas = []
    for cid, obs in obs_map.items():
        if cid in ativos_ids:
            obs_alertas.append({
                "cliente": (cli_nome.get(cid) or "").title(),
                "obs": obs,
                "n_visitas": len(cli_visitas.get(cid, [])),
                "ltv": brl_round(cli_valor.get(cid, 0)),
                "telefone": tel_map.get(cid, ""),
            })
    obs_alertas.sort(key=lambda x: -x["ltv"])

    # === SNAPSHOT da base pra aba Clientes (CRM) ===
    # Estado da base: total, ativos (janelas), dormentes, novos recentes, LTV/ticket médio
    total_base = len(ativos_ids)
    ultima_visita_por_id = {cid: max(v) for cid, v in cli_visitas.items() if v}
    def _janela(dias):
        limite = hoje - timedelta(days=dias)
        return sum(1 for cid, uv in ultima_visita_por_id.items() if uv >= limite)
    ativos_30d = _janela(30)
    ativos_60d = _janela(60)
    ativos_90d = _janela(90)
    dormentes_60d = total_base - ativos_60d  # não vem há 60+ dias
    novos_30d_ids = {cid for cid, dc in cad_map.items() if dc.date() >= hoje - timedelta(days=30)}
    ltv_por_id = {cid: cli_valor.get(cid, 0) for cid in ativos_ids}
    ltv_medio = sum(ltv_por_id.values()) / max(total_base, 1)
    # cli_visitas guarda linhas de atendimento (múltiplos serviços/dia contam separado).
    # Ticket médio "por visita" = cliente-dia único, alinhado com o resto do painel.
    total_atend = sum(len(v) for v in cli_visitas.values())
    total_visitas = sum(len(set(v)) for v in cli_visitas.values())  # cliente-dia único
    ticket_medio_visita = sum(ltv_por_id.values()) / max(total_visitas, 1)
    freq_media = total_visitas / max(total_base, 1)
    n_uma_vez = sum(1 for v in cli_visitas.values() if len(v) == 1)
    n_recorrentes = total_base - n_uma_vez

    clientes_snapshot = {
        "total_base": total_base,
        "ativos_30d": ativos_30d,
        "ativos_60d": ativos_60d,
        "ativos_90d": ativos_90d,
        "dormentes_60d": dormentes_60d,
        "novos_30d": len(novos_30d_ids),
        "n_uma_vez": n_uma_vez,
        "n_recorrentes": n_recorrentes,
        "pct_recorrentes": round(n_recorrentes / max(total_base, 1) * 100, 1),
        "ltv_medio": brl_round(ltv_medio),
        "ticket_medio_visita": brl_round(ticket_medio_visita),
        "freq_media_visitas": round(freq_media, 2),
        "n_alerta_churn": len(churn_candidatos),
        "n_aniv_14d": len(aniversariantes),
        "n_obs_vip": len(obs_alertas),
        "n_com_etiqueta": len(etiquetas_map),
        "etiquetas_distintas": len(etiquetas_ctr),
    }

    # Resumo anonimo por cliente (so id, datas e numeros) para a consolidacao contar cada PESSOA
    # uma vez so: quem frequenta as duas lojas tem um registro em cada uma, e o consolidado
    # somava os dois (1.043 "clientes" quando eram ~1.000 pessoas).
    try:
        (DATA_UNIT / "pessoas_resumo.json").write_text(json.dumps([
            {"id": cid, "ult": ultima_visita_por_id[cid].isoformat(),
             "dias": len(set(cli_visitas[cid])), "lin": len(cli_visitas[cid]),
             "novo": cid in novos_30d_ids, "ltv": round(float(ltv_por_id.get(cid, 0)), 2)}
            for cid in ativos_ids if cid in ultima_visita_por_id], ensure_ascii=False), encoding="utf-8")
    except Exception as _e:
        print(f"  [warn] pessoas_resumo nao gravado: {_e}")

    # === Observações por agendamento (finalizados) — VIP notes agregadas ===
    # Cliente com obs de estabelecimento em ≥1 atendimento vira alerta de contexto.
    obs_por_cliente_agend = defaultdict(list)  # {cid: [obs_est/obs_cli, ...]}
    for a in fin_ano:
        cid = (a.get("cliente") or {}).get("id")
        if not cid: continue
        oe = (a.get("observacoesDoEstabelecimento") or "").strip()
        if oe: obs_por_cliente_agend[cid].append(("est", oe))
        oc = (a.get("observacoesDoCliente") or "").strip()
        if oc: obs_por_cliente_agend[cid].append(("cli", oc))
    obs_agend_alertas = []
    for cid, obss in obs_por_cliente_agend.items():
        nome = (cli_nome.get(cid) or "").title() or "cliente sem nome"
        # dedup textos iguais
        vistos = set(); unicas = []
        for tipo, txt in obss:
            k = (tipo, txt.lower()[:80])
            if k in vistos: continue
            vistos.add(k); unicas.append((tipo, txt))
        obs_agend_alertas.append({
            "cliente": nome,
            "n_observacoes": len(unicas),
            "n_visitas": len(cli_visitas.get(cid, [])),
            "ltv": brl_round(cli_valor.get(cid, 0)),
            "telefone": tel_map.get(cid, ""),
            "observacoes": [{"tipo": t, "texto": x} for t, x in unicas[:5]],
        })
    obs_agend_alertas.sort(key=lambda x: (-x["n_visitas"], -x["ltv"]))

    # === QUALIDADE de cadastro (cobertura de campos no Trinks) ===
    clientes_cadastro = {
        "total": total_base,
        "cobertura": {
            "telefone": round(sum(1 for cid in ativos_ids if tel_map.get(cid)) / max(total_base, 1) * 100, 1),
            "email": round(sum(1 for cid in ativos_ids if email_map.get(cid)) / max(total_base, 1) * 100, 1),
            "data_nasc": round(sum(1 for cid in ativos_ids if cid in aniv_map) / max(total_base, 1) * 100, 1),
            "genero": round(sum(1 for cid in ativos_ids if genero_map.get(cid)) / max(total_base, 1) * 100, 1),
            "canal_aquisicao": round(sum(1 for cid in ativos_ids if canal_map.get(cid)) / max(total_base, 1) * 100, 1),
            "bairro": round(sum(1 for cid in ativos_ids if bairro_map.get(cid)) / max(total_base, 1) * 100, 1),
        }
    }

    # === Cross-sell: clientes recorrentes (2+ visitas) que ainda não fizeram serviços populares ===
    # Popularidade: serviço com >= 30 atendimentos no ano é "popular"
    from collections import Counter as _Cnt
    serv_pop = _Cnt()
    cli_servs = defaultdict(set)  # {id: set(serv_nome)}
    for a in agend:
        if (a.get("status") or {}).get("nome") != "Finalizado": continue
        s = (a.get("servico") or {}).get("nome")
        cid = (a.get("cliente") or {}).get("id")
        if s: serv_pop[s] += 1
        if s and cid: cli_servs[cid].add(s)
    servs_populares = {s for s, n in serv_pop.items() if n >= 30}

    # Pra cada cliente recorrente (2+ visitas), listar até 3 populares que nunca fez
    cross_sell = []
    for cid, visitas in cli_visitas.items():
        if len(visitas) < 2: continue
        feitos = cli_servs.get(cid, set())
        nao_feitos = servs_populares - feitos
        if not nao_feitos: continue
        # Ordena por popularidade (mais popular primeiro)
        recomendados = sorted(nao_feitos, key=lambda s: -serv_pop[s])[:3]
        cross_sell.append({
            "cliente": cli_nome.get(cid, "").title(),
            "n_visitas": len(visitas),
            "ltv": brl_round(cli_valor.get(cid, 0)),
            "ja_faz": sorted(feitos & servs_populares, key=lambda s: -serv_pop[s])[:2],
            "recomendar": recomendados,
        })
    # Ordena por LTV — clientes valiosos primeiro
    cross_sell.sort(key=lambda x: -x["ltv"])
    cross_sell_data = {
        "servs_populares": sorted(servs_populares, key=lambda s: -serv_pop[s]),
        "n_clientes_com_oportunidade": len(cross_sell),
        # top 50: alinhado ao limite de expansao no painel.
        "top": cross_sell[:50],
    }

    # meses desde a abertura (o nome abas.anual.meses ficou; em janeiro o placar
    # e a comparacao com o mes anterior precisam de dezembro)
    #
    # ALINHAMENTO AGENCIA (28/10/2026) · a agencia pede sempre o MESMO conjunto:
    # meta, faturamento, ticket medio, clientes novos, clientes totais,
    # atendimentos e pacotes vendidos — deste mes e do mes passado. Antes disso
    # cada reuniao recalculava a mao a partir de cards diferentes do painel, e o
    # ticket medio ia pelo numero velho. Agora o mes carrega os sete, do mesmo
    # lugar de onde o painel le, e o bloco da aba Midias so formata.
    #
    # ticket_medio aqui e o OFICIAL (total_recebido / tx com pagamento), formula
    # validada contra o Relatorio de Movimentacoes Financeiras do Trinks em
    # 27/10/2026 — nao confundir com ticket_trans (caixa / toda transacao),
    # que fica ao lado so para auditoria.
    def _meta_do_mes(ym):
        """Meta daquele mes: a da tabela por mes, ou a meta geral.

        Mesma regra que a aba mensal do painel usa — tabela por mes vence,
        senao vale a meta geral. A unica diferenca e usar META_MENSAL_BASE
        em vez de META_MENSAL: esta ultima ja foi sobrescrita pelo override
        do mes CORRENTE, e usa-la aqui cravaria a meta de hoje nos meses
        passados que nao estao na tabela.
        """
        if ym in META_MENSAL_POR_MES:
            return META_MENSAL_POR_MES[ym], "meta_mensal_por_mes"
        return META_MENSAL_BASE, "meta_mensal"

    meses = {}
    for ano_m, m in ((a, x) for a in range(ini_hist.year, hoje.year + 1) for x in range(1, 13)):
        mi = date(ano_m, m, 1)
        mf = date(ano_m, m, monthrange(ano_m, m)[1])
        am = analisar(agend, transac, mi, mf)
        if am["kpis"]["atend_fin"] > 0 or am["kpis"]["n_trans"] > 0:
            ym = f"{ano_m}-{m:02d}"
            meta_m, meta_origem_m = _meta_do_mes(ym)
            # novos vs recorrentes do mes, mesmo criterio do card do mes corrente
            fin_m = [a for a in agend
                     if (a.get("status") or {}).get("nome") == "Finalizado"
                     and a.get("dataHoraInicio")
                     and mi <= parse_trinks_dt(a["dataHoraInicio"]).date() <= mf]
            try:
                nvr_m = novos_vs_recorr(vendas_como_atendimentos(transac, mi, mf), cad_map, mi, transac_periodo=transac,
                                        ini_periodo=mi, fim_periodo=mf)
                novos_m = nvr_m["novos"]["clientes"]
                recorr_m = nvr_m["recorrentes"]["clientes"]
            except Exception as e:
                # campo que nao foi lido fica None — regra da casa: nunca
                # preencher numero que nao veio da fonte.
                print(f"[meses] {ym} novos vs recorrentes falhou: {e}")
                novos_m = recorr_m = None
            meses[ym] = {
                "caixa": am["kpis"]["caixa"], "receita_serv": am["kpis"]["receita_serv"],
                "faturamento_apurado": am["kpis"].get("faturamento_apurado", am["kpis"]["caixa"]),
                "atend_fin": am["kpis"]["atend_fin"], "clientes_unicos": am["kpis"]["clientes_unicos"],
                "n_trans": am["kpis"]["n_trans"], "ticket_trans": am["kpis"]["ticket_trans"],
                "taxa_canc": am["kpis"]["taxa_canc"], "categorias": am["categorias"],
                "dias_op": am["kpis"]["dias_op"],
                # --- alinhamento agencia ---
                "meta": meta_m,
                "meta_origem": meta_origem_m,
                "ticket_medio": am["kpis"]["ticket_medio"],
                "n_trans_com_pagto": am["kpis"]["n_trans_com_pagto"],
                "total_recebido_trinks": am["kpis"]["total_recebido_trinks"],
                "clientes_novos": novos_m,
                "clientes_recorrentes": recorr_m,
                "pacotes_n": am["categorias"]["pacotes"]["n"],
                "pacotes_v": am["categorias"]["pacotes"]["v"],
                # os quatro numeros na regra do relatorio do Trinks (01/12)
                "faturamento_trinks": am["kpis"].get("faturamento_trinks"),
                "atend_com_pagto": am["kpis"].get("atend_com_pagto"),
                "pacotes_vendas": am["kpis"].get("pacotes_vendas"),
                "ticket_trinks": am["kpis"].get("ticket_trinks"),
                # comissao do mes pela tabela oficial do Trinks (data/comissoes.json,
                # taxa por categoria x producao executada) — a mesma do card de
                # comissoes e da DRE. Placar do negocio, 01/12/2026.
                "comissao": brl_round(sum(float(_p.get("comissao") or 0)
                                          for _p in (am.get("ranking_prof_executor") or []))),
            }

    # === OVERLAY TRINKS: numeros extraidos a mao do export sobrescrevem o calculado ===
    #
    # Rodrigo (29/10/2026): mandou screenshot do Trinks SPA out/26 pra reuniao
    # com a agencia e nossos numeros nao batiam — nem o faturamento (R$ 29.371
    # calculado × R$ 25.900 do Trinks), nem o denominador do ticket (170 tx
    # com pagto × 146 atendimentos do Trinks). Tentar bater pela API falhou:
    # Trinks API nao expoe o campo que vincula transacao ao agendamento,
    # entao o painel conta grupos diferentes.
    #
    # Solucao: `data/trinks_conferencia.json` ja existia pro script
    # conferir_trinks.py comparar os dois. Agora o painel LE o mesmo arquivo e
    # sobrescreve os campos de meses[ym] com o numero EXTRAIDO DA TELA quando
    # existe referencia pra aquela unidade+mes. Numero conferido na mao vale
    # mais que numero calculado que ja mentiu uma vez.
    #
    # Campos sobrescritos:
    #   total_recebido_trinks ← faturamento (Total Recebido do Trinks)
    #   atend_fin             ← atendimentos (Qtde Atendimentos com pagamento)
    #   ticket_medio          ← ticket_medio (Ticket Medio do Trinks)
    #   pacotes_n, pacotes_v  ← quando o export detalhou
    #   clientes_novos        ← quando o export mostrou
    #   caixa                 ← faturamento (se e o unico numero de receita que
    #                           o Trinks reporta, bate com o caixa tambem)
    #
    # Campos derivados sao recalculados aqui tambem.
    conf_path = REPO_ROOT / "data" / "trinks_conferencia.json"
    if conf_path.exists():
        try:
            conf = json.loads(conf_path.read_text(encoding="utf-8"))
            conf_unit = conf.get(UNIT) or {}
            for ym, ref in conf_unit.items():
                if ym.startswith("_") or not isinstance(ref, dict):
                    continue
                if ym not in meses:
                    continue
                m = meses[ym]
                # Export tirado no meio do mes nao vale para o mes inteiro: em
                # 01/12/2026 o Spa de outubro mostrava o numero de um export de 29/10
                # no placar e o mes cheio no DRE. Parcial so vale se cobre o mes.
                _parc = str(ref.get("_parcial_ate") or "")
                if _parc:
                    _y, _mm = int(ym[:4]), int(ym[5:7])
                    _ult = (date(_y + (_mm == 12), (_mm % 12) + 1, 1) - timedelta(days=1)).isoformat()
                    if _parc < _ult:
                        print(f"[trinks-overlay] {UNIT} {ym}: export parcial ate {_parc}, ignorado")
                        continue
                # Marcacao de que o mes foi reconciliado com o export
                m["_trinks_overlay"] = {
                    "fonte": ref.get("_fonte"),
                    "parcial_ate": ref.get("_parcial_ate"),
                }
                if ref.get("faturamento") is not None:
                    m["total_recebido_trinks"] = ref["faturamento"]
                    m["caixa"] = ref["faturamento"]
                    m["faturamento_trinks"] = ref["faturamento"]
                if ref.get("atendimentos") is not None:
                    m["atend_fin"] = ref["atendimentos"]
                    m["atend_com_pagto"] = ref["atendimentos"]
                if ref.get("ticket_medio") is not None:
                    m["ticket_medio"] = ref["ticket_medio"]
                    m["ticket_trinks"] = ref["ticket_medio"]
                elif ref.get("faturamento") is not None and m.get("atend_com_pagto"):
                    # Ticket nao lido: mesma regra do Trinks (recebido / atendimentos
                    # com pagamento), senao fica o ticket do faturamento antigo.
                    m["ticket_medio"] = m["ticket_trinks"] = brl_round(
                        ref["faturamento"] / m["atend_com_pagto"])
                if ref.get("pacotes_n") is not None:
                    m["pacotes_n"] = ref["pacotes_n"]
                    m["pacotes_vendas"] = ref["pacotes_n"]
                if ref.get("pacotes_v") is not None:
                    m["pacotes_v"] = ref["pacotes_v"]
                if ref.get("clientes_novos") is not None:
                    m["clientes_novos"] = ref["clientes_novos"]
                if ref.get("_clientes_unicos") is not None:
                    m["clientes_unicos"] = ref["_clientes_unicos"]
                # Derivados: ticket_trans e n_trans_com_pagto so sao usados em
                # auditoria/debug; nao sobrescrevemos pra nao mascarar bug.
                print(f"[trinks-overlay] {UNIT} {ym}: aplicado "
                      f"(fat={m['total_recebido_trinks']}, atend={m['atend_fin']}, "
                      f"ticket={m['ticket_medio']})")
        except Exception as e:
            print(f"[trinks-overlay] falhou: {e}")

    # === SAZONALIDADE: pesos por dia da semana + curva horária ===
    # Fonte: histórico anual acumulado. Peso ponderado por horas de operação de cada dow
    # (dom = 6h, outros = 12h por padrão), pra domingo ser proporcionalmente estimado.
    # B6 · sazonalidade agora usa CAIXA (totalPagar) por DOW, não receita_serv.
    # Metas por dia calibradas com o valor real que a loja recebe (inclui produto/pacote).
    dow_hist_v = {i: 0.0 for i in range(7)}
    dow_hist_n = {i: 0 for i in range(7)}
    tr_ano = [x for x in transac if x.get("dataHora")
              and ini_hist <= parse_trinks_dt(x["dataHora"]).date() <= fim_ano]
    # ATENÇÃO: usar variável _tx (não `t`) — `t` é o cliente Trinks lá em cima e
    # o loop `for t in tr_ano` estava sombrando, quebrando `t.consumo()` no final.
    for _tx in tr_ano:
        try:
            _dt = parse_trinks_dt(_tx["dataHora"]).date()
            dow_hist_v[_dt.weekday()] += float(_tx.get("totalPagar") or 0)
        except Exception: pass
    dias_vistos = {parse_trinks_dt(_tx["dataHora"]).date() for _tx in tr_ano}
    for d in dias_vistos:
        dow_hist_n[d.weekday()] += 1

    # Caixa médio de 1 dia daquele dow. Precisa >=3 amostras pra usar histórico.
    caixa_medio_dow = {}
    for i in range(7):
        if HORAS_POR_DOW[i] == 0:
            caixa_medio_dow[i] = 0
            continue
        # Domingo só entra se a data de início já passou (senão não tem sentido histórico)
        if i == 6 and (not DATA_INICIO_DOM or hoje < DATA_INICIO_DOM):
            caixa_medio_dow[i] = 0  # marca sem dado (fallback abaixo)
            continue
        if dow_hist_n[i] >= 3:
            caixa_medio_dow[i] = dow_hist_v[i] / dow_hist_n[i]
        else:
            caixa_medio_dow[i] = 0

    # Fallback pra dow sem histórico: usa média do caixa/hora × horas do próprio dow.
    # Assim domingo (6h) recebe estimativa proporcional em vez de 0 quando começa a operar.
    dias_com_dado = [i for i in range(7) if caixa_medio_dow[i] > 0 and HORAS_POR_DOW[i] > 0]
    if dias_com_dado:
        caixa_hora_medio = sum(caixa_medio_dow[i] / HORAS_POR_DOW[i] for i in dias_com_dado) / len(dias_com_dado)
        for i in range(7):
            if caixa_medio_dow[i] == 0 and HORAS_POR_DOW[i] > 0:
                # Só estima se o dow vai operar no mês corrente
                if i == 6 and (not DATA_INICIO_DOM or (DATA_INICIO_DOM.year, DATA_INICIO_DOM.month) > (hoje.year, hoje.month)):
                    continue  # dom ainda não começou nesse mês
                caixa_medio_dow[i] = caixa_hora_medio * HORAS_POR_DOW[i]
    else:
        # Nenhum dow tem >= 3 amostras — loja MUITO nova (SPA setembro).
        # Fallback duro: cada dow que opera recebe peso proporcional as horas
        # de operação. Sem isso, capacidade_por_data fica ZERO e meta diaria = 0.
        for i in range(7):
            if HORAS_POR_DOW[i] > 0:
                caixa_medio_dow[i] = float(HORAS_POR_DOW[i])

    total = sum(caixa_medio_dow.values())
    if total > 0:
        peso_dow = {i: caixa_medio_dow[i] / total for i in range(7)}
    else:
        # nenhum dado: uniforme entre dias que operam
        n_op = sum(1 for i in range(7) if HORAS_POR_DOW[i] > 0)
        peso_dow = {i: (1/n_op if HORAS_POR_DOW[i] > 0 else 0) for i in range(7)}

    # === Qualidade da base de comparação de cada aba ===
    # Roda aqui, e não junto dos deltas, porque depende do peso_dow acima.
    #
    # "01 a hoje contra 01 ao mesmo dia do mês passado" parece a comparação
    # mais justa que existe, e é — de calendário. De negócio não é: em 2026,
    # 01/09 caiu numa terça e 01/08 num sábado. A janela de setembro pega
    # ter+qua+qui (25,1% do faturamento de uma semana) e a de agosto pega
    # sáb+dom+seg (56,7%). O card mostrava -63,5% de caixa; corrigida a
    # composição, a queda é de 17,5%. O resto era o calendário.
    dias_atipicos = marcar_dias_atipicos(historico_dias)
    for aba, ant, ini_atu in ((a_mensal, mes_anterior_kpis, ini_mes),
                              (a_semanal, semana_anterior, seg),
                              (a_diario, dia_anterior_kpis, hoje)):
        k = aba["kpis"]
        try:
            ini_ant = date.fromisoformat(ant.get("periodo_ini") or ant["data"])
            fim_ant = date.fromisoformat(ant.get("periodo_fim") or ant["data"])
        except Exception:
            continue
        p_atu, comp_atu = peso_janela(ini_atu, hoje, peso_dow)
        p_ant, comp_ant = peso_janela(ini_ant, fim_ant, peso_dow)
        razao = (p_ant / p_atu) if p_atu else None

        ajustado = None
        if p_atu and p_ant and ant.get("caixa"):
            ajustado = round(((k.get("caixa", 0) / p_atu) / (ant["caixa"] / p_ant) - 1) * 100, 1)

        na_base = {iso: info for iso, info in dias_atipicos.items()
                   if ini_ant <= date.fromisoformat(iso) <= fim_ant}
        # 15% de folga: abaixo disso a diferença de composição não move a
        # leitura o suficiente para valer um aviso na tela.
        comparavel = razao is not None and abs(razao - 1) <= 0.15

        k["base_comparacao"] = {
            "composicao_atual": comp_atu,
            "composicao_anterior": comp_ant,
            "peso_semana_atual_pct": round(p_atu * 100, 1),
            "peso_semana_anterior_pct": round(p_ant * 100, 1),
            "razao_peso": round(razao, 2) if razao else None,
            "comparavel": comparavel,
            "caixa_delta_ajustado_pct": ajustado,
            "dias_atipicos_na_base": na_base,
        }

    # === PESO SEMANA-DO-MÊS: capta semana forte (pós-pagamento) vs fraca (final do mês) ===
    def sem_do_mes(d: date) -> int:
        return (d.day - 1) // 7 + 1  # 1..5

    # B6 · peso da semana no mês também vem de transações (caixa real)
    sem_v_per_mes = defaultdict(lambda: defaultdict(float))  # {(y,m): {sem_num: caixa}}
    for _tx in tr_ano:
        try:
            _dt = parse_trinks_dt(_tx["dataHora"]).date()
            sem_v_per_mes[(_dt.year, _dt.month)][sem_do_mes(_dt)] += float(_tx.get("totalPagar") or 0)
        except Exception: pass
    today_ym = (hoje.year, hoje.month)
    meses_fechados = [ym for ym in sem_v_per_mes if ym < today_ym and sum(sem_v_per_mes[ym].values()) > 0]
    if len(meses_fechados) >= 2:
        fracoes_sem = defaultdict(list)
        for ym in meses_fechados:
            tot = sum(sem_v_per_mes[ym].values())
            for sem_n, v in sem_v_per_mes[ym].items():
                fracoes_sem[sem_n].append(v / tot)
        peso_sem_mes = {sem_n: sum(f) / len(f) for sem_n, f in fracoes_sem.items()}
        # Normaliza
        tot_pesos = sum(peso_sem_mes.values()) or 1
        peso_sem_mes = {k: v / tot_pesos for k, v in peso_sem_mes.items()}
        fonte_sem_mes = f"histórico ({len(meses_fechados)} meses fechados)"
    else:
        peso_sem_mes = {i: 1.0 for i in range(1, 6)}  # uniforme = passa direto
        fonte_sem_mes = f"uniforme (aguarda ≥2 meses fechados · atual: {len(meses_fechados)})"

    # === PESO MÊS-DO-ANO: para 2027 em diante, com histórico de 2026 ===
    # (dez/jul costumam ser mais fortes em beleza)
    # B6 · peso do mês no ano também por transação (caixa real)
    mes_v_hist_ano = defaultdict(lambda: defaultdict(float))  # {ano: {mes: caixa}}
    for _tx in tr_ano:
        try:
            _dt = parse_trinks_dt(_tx["dataHora"]).date()
            mes_v_hist_ano[_dt.year][_dt.month] += float(_tx.get("totalPagar") or 0)
        except Exception: pass
    anos_fechados = [y for y, meses in mes_v_hist_ano.items()
                     if y < hoje.year and len(meses) >= 10]  # exigir pelo menos 10 meses do ano
    if anos_fechados:
        fracoes_mes = defaultdict(list)
        for y in anos_fechados:
            tot_ano = sum(mes_v_hist_ano[y].values())
            for m, v in mes_v_hist_ano[y].items():
                fracoes_mes[m].append(v / tot_ano)
        peso_mes_ano = {m: sum(f) / len(f) for m, f in fracoes_mes.items()}
        for m in range(1, 13):
            peso_mes_ano.setdefault(m, sum(peso_mes_ano.values()) / max(len(peso_mes_ano), 1))
        tot_pm = sum(peso_mes_ano.values()) or 1
        peso_mes_ano = {m: v / tot_pm for m, v in peso_mes_ano.items()}
        fonte_mes_ano = f"histórico ({len(anos_fechados)} anos fechados)"
    else:
        peso_mes_ano = {m: 1/12 for m in range(1, 13)}
        fonte_mes_ano = "uniforme (aguarda ≥1 ano fechado · framework pronto pra 2027)"

    # === META POR DATA no mês corrente ===
    # Capacidade base de cada data = caixa_medio_dow × peso_semana_do_mes (aplicado a cada dia real).
    # Depois escala uniformemente pra bater META_MENSAL. Assim cada dia individual do mês recebe uma
    # meta específica que respeita 3 fatores: dia da semana, posição no mês, e horas de operação.
    #
    # IMPORTANTE: itera sobre TODOS os dias operacionais TIPICOS do mes (ignora
    # data_inauguracao). Antes usava opera_no_dia (que respeita data_inauguracao)
    # e no mes de abertura da SPA gerava capacidade agregada baixa (so 6 dias uteis),
    # inflando o scale_factor e a meta diaria (setembro SPA: R$ 3.636/dia em vez
    # de ~R$ 667/dia). Como Rodrigo definiu meta setembro = R$ 20k CHEIA (nao
    # rateada), cada dia operacional tipico do mes deve receber sua fatia proporcional
    # da meta cheia, mesmo que a loja so opere alguns deles no mes inaugural.
    def _horas_dow_feriado(d):
        """Horas de operacao ignorando DATA_INAUGURACAO (so DOW + feriado + dom)."""
        if d in DIAS_FECHADOS: return 0.0
        if d in FERIADOS_6H: return HORAS_FERIADO
        if d.weekday() == 6 and (DATA_INICIO_DOM is None or d < DATA_INICIO_DOM): return 0.0
        return HORAS_POR_DOW[d.weekday()]
    capacidade_por_data = {}
    n_dias_dow_mes = {i: 0 for i in range(7)}
    for d_num in range(1, monthrange(hoje.year, hoje.month)[1] + 1):
        dt = date(hoje.year, hoje.month, d_num)
        if _horas_dow_feriado(dt) <= 0:
            capacidade_por_data[dt] = 0.0
            continue
        dow = dt.weekday()
        sm = sem_do_mes(dt)
        # peso normalizado por número típico de semanas no mês (4-5) — evita concentração espúria
        peso_sem = peso_sem_mes.get(sm, 1.0)
        capacidade_por_data[dt] = caixa_medio_dow[dow] * peso_sem
        n_dias_dow_mes[dow] += 1

    total_cap = sum(capacidade_por_data.values())
    scale_factor = (META_MENSAL / total_cap) if total_cap > 0 else 1.0
    meta_por_data = {dt: round(cap * scale_factor, 2) for dt, cap in capacidade_por_data.items()}
    meta_por_data_fonte = "rateio automatico (caixa medio por dia da semana x peso da semana do mes)"

    # Meta diaria FIXADA no config: unidades.<U>.meta_diaria_por_mes[YYYY-MM] =
    # {"YYYY-MM-DD": valor}. Vence o rateio acima (decisao Rodrigo 01/12/2026:
    # dezembro quebrado pelo peso de cada dia da semana em novembro). Se a soma
    # nao bater com META_MENSAL (meta mudou depois), reescala para fechar.
    _md_cfg = ((_unit_cfg.get("meta_diaria_por_mes") or {})
               .get(f"{hoje.year:04d}-{hoje.month:02d}") or {})
    _md_vals = {}
    for _k, _v in _md_cfg.items():
        if _k.startswith("_"): continue
        try:
            _dia = date.fromisoformat(_k)
            _md_vals[_dia] = 0.0 if _dia in DIAS_FECHADOS else float(_v)
        except (TypeError, ValueError): pass
    if _md_vals:
        _md_fat = META_MENSAL / (sum(_md_vals.values()) or 1.0)
        meta_por_data = {dt: round(_md_vals.get(dt, 0.0) * _md_fat, 2)
                         for dt in capacidade_por_data}
        meta_por_data_fonte = "fixada no config (meta_diaria_por_mes) · " + str(_md_cfg.get("_fonte") or "")

    # Meta média por DOW (pra card sazonalidade / retrocompat)
    dow_meta_soma = {i: 0.0 for i in range(7)}
    for dt, m in meta_por_data.items():
        if m > 0: dow_meta_soma[dt.weekday()] += m
    meta_dia_por_dow = {i: round(dow_meta_soma[i] / n_dias_dow_mes[i], 2) if n_dias_dow_mes[i] > 0 else 0.0 for i in range(7)}

    # Semanas-do-mês agregadas (pra expor no payload)
    sem_mes_agg = defaultdict(lambda: {"n_dias": 0, "meta_total": 0.0, "datas": []})
    for dt, m in meta_por_data.items():
        if m > 0:
            sm = sem_do_mes(dt)
            sem_mes_agg[sm]["n_dias"] += 1
            sem_mes_agg[sm]["meta_total"] += m
            sem_mes_agg[sm]["datas"].append(dt.isoformat())
    sem_mes_meta = [
        {
            "sem_do_mes": sm,
            "n_dias": v["n_dias"],
            "meta_total": brl_round(v["meta_total"]),
            "peso_pct": round(peso_sem_mes.get(sm, 0) * 100, 1),
            "datas": v["datas"],
        }
        for sm, v in sorted(sem_mes_agg.items())
    ]

    # Curva horária esperada (pct do caixa do dia acumulado até hora H)
    # Fonte: hora_abs anual dividido por total. Usamos como pace guide intraday.
    hora_v_hist = Counter()
    for tr in transac:
        if not tr.get("dataHora"): continue
        try:
            dt = parse_trinks_dt(tr["dataHora"])
            if not (ini_hist <= dt.date() <= fim_ano): continue
            v = sum(float(fp.get("valor") or 0) for fp in (tr.get("formasPagamentos") or []))
            hora_v_hist[dt.hour] += v
        except Exception: pass
    total_hora_hist = sum(hora_v_hist.values()) or 1
    curva_horaria = []
    acum = 0
    for h in range(8, 22):
        acum += hora_v_hist.get(h, 0)
        curva_horaria.append({"h": h, "pct_acum": round(acum / total_hora_hist * 100, 1)})

    # metas
    # Dias operacionais do mês real (respeita início do domingo)
    dias_op_mes_real = dias_operacionais_no_mes(hoje.year, hoje.month)
    # Pesos DOW · ponderam projeção para refletir sazonalidade real da semana.
    # peso_realizado = soma do peso_dow dos dias ja operados (fechados);
    # peso_restante  = soma do peso_dow dos dias que ainda vem (inclui hoje).
    # Antes do mes abrir, peso_realizado=0 e cai para projeção linear ingênua.
    def _peso_corridos_mes(y, m, ate_dia):
        return sum((peso_dow.get(date(y, m, dn).weekday(), 0) or 0)
                   for dn in range(1, ate_dia + 1)
                   if _horas_dow_feriado(date(y, m, dn)) > 0)
    def _peso_restantes_mes(y, m, de_dia):
        last = monthrange(y, m)[1]
        return sum((peso_dow.get(date(y, m, dn).weekday(), 0) or 0)
                   for dn in range(de_dia, last + 1)
                   if _horas_dow_feriado(date(y, m, dn)) > 0)
    # Mes corrente: dias ja fechados = tudo ate ontem; "resto" = hoje em diante.
    p_real_mes = _peso_corridos_mes(hoje.year, hoje.month, hoje.day - 1) if hoje.day > 1 else 0.0
    p_rest_mes = _peso_restantes_mes(hoje.year, hoje.month, hoje.day)
    # A fatia da meta do mes que cabia aos dias ja corridos, HOJE INCLUIDO, na
    # mesma regua do card do dia (`meta_por_data`, que carrega dow + peso da
    # semana-do-mes). O `peso_dow` sozinho e outra regua: na Escova as duas
    # quase coincidem, no Spa nao — e foi por isso que o mes do Spa aparecia em
    # 110,1% quando a regua do proprio painel dava 97,6%.
    meta_mes_corrida = round(sum(v for k, v in meta_por_data.items()
                                 if k.year == hoje.year and k.month == hoje.month
                                 and k <= hoje), 2)
    # Dias que ainda vem, pelo calendario: de hoje ao fim da janela, sem hoje
    # se hoje ja vendeu (hoje vendido ja conta em "dias vendidos").
    _hoje_vendeu = 1 if a_diario["kpis"]["dias_op"] > 0 else 0
    def _dias_rest(ate: date) -> int:
        n = sum(1 for i in range((ate - hoje).days + 1)
                if opera_no_dia(hoje + timedelta(days=i)))
        return max(n - (_hoje_vendeu if opera_no_dia(hoje) else 0), 0)
    meta_mensal = calc_meta(a_mensal["kpis"]["caixa"], META_MENSAL,
                            a_mensal["kpis"]["dias_op"], dias_op_mes_real,
                            peso_realizado=p_real_mes, peso_restante=p_rest_mes,
                            meta_corrida=meta_mes_corrida,
                            dias_restantes=_dias_rest(date(hoje.year, hoje.month,
                                                           monthrange(hoje.year, hoje.month)[1])))

    # Meta do DIA: valor específico da data (respeita dow + peso da semana-do-mês).
    meta_dia_valor = meta_por_data.get(hoje, 0.0) if opera_no_dia(hoje) else 0.0
    meta_dia = calc_meta(a_diario["kpis"]["caixa"], meta_dia_valor, 1, 1)

    # === PACE INTRADAY: combina curva horária + hora atual ===
    # "Às 15h você já deveria ter feito X% da meta do dia".
    # A curva horária foi calculada acima com base no histórico anual (pct acum do caixa por hora).
    # Aqui interpolamos pra hora atual pra dar leitura em tempo real.
    agora = datetime.now(BRT)
    hora_atual = agora.hour + agora.minute / 60.0
    caixa_hoje = a_diario["kpis"].get("caixa", 0)
    # pct esperado até agora, interpolando linearmente entre horas cheias
    pct_esperado_agora = 0.0
    if opera_no_dia(hoje) and meta_dia_valor > 0 and curva_horaria:
        # curva_horaria vai de 8h a 21h com pct_acum ao final de cada hora
        # Ex: {"h": 15, "pct_acum": 45.0} = ao FIM das 15h, 45% do caixa acumulado
        # Antes de 8h: 0%. Após 21h: 100%. Entre h e h+1: interpolação linear.
        if hora_atual <= curva_horaria[0]["h"]:
            pct_esperado_agora = 0.0
        elif hora_atual >= curva_horaria[-1]["h"] + 1:
            pct_esperado_agora = 100.0
        else:
            for i, ponto in enumerate(curva_horaria):
                pct_fim_hora = ponto["pct_acum"]
                pct_ini_hora = curva_horaria[i-1]["pct_acum"] if i > 0 else 0.0
                if hora_atual < ponto["h"] + 1:
                    frac = hora_atual - ponto["h"]
                    if frac < 0: frac = 0
                    pct_esperado_agora = pct_ini_hora + (pct_fim_hora - pct_ini_hora) * frac
                    break
    meta_esperada_agora = meta_dia_valor * pct_esperado_agora / 100 if meta_dia_valor > 0 else 0
    pace_delta = caixa_hoje - meta_esperada_agora
    pace_ratio = (caixa_hoje / meta_esperada_agora * 100) if meta_esperada_agora > 0 else (100.0 if caixa_hoje == 0 else 0)
    # Projeção do fim do dia: caixa_atual / pct_esperado_agora = projeção linear
    projecao_dia = (caixa_hoje / pct_esperado_agora * 100) if pct_esperado_agora > 5 else 0
    a_diario["kpis"]["pace_intraday"] = {
        "hora_atual_str": agora.strftime("%H:%M"),
        "hora_atual_num": round(hora_atual, 2),
        "pct_esperado_agora": round(pct_esperado_agora, 1),
        "meta_dia": brl_round(meta_dia_valor),
        "meta_esperada_agora": brl_round(meta_esperada_agora),
        "realizado_agora": brl_round(caixa_hoje),
        "pace_delta": brl_round(pace_delta),
        "pace_ratio_pct": round(pace_ratio, 1),
        "projecao_dia": brl_round(projecao_dia),
        "opera_hoje": opera_no_dia(hoje),
    }

    # Meta da SEMANA: soma dia a dia respeitando o MÊS de cada dia (semana pode
    # cruzar fronteira setembro-outubro, e cada mês pode ter meta diferente via
    # META_MENSAL_POR_MES). Para cada dia da semana atual: pega meta do mes
    # daquele dia / dias operacionais TIPICOS daquele mes (ignora data_inauguracao).
    def _meta_mensal_do_mes(y, m):
        return META_MENSAL_POR_MES.get(f"{y}-{m:02d}", META_MENSAL)

    def _dias_op_tipicos_mes(y, m):
        return sum(1 for dn in range(1, monthrange(y, m)[1] + 1)
                   if _horas_dow_feriado(date(y, m, dn)) > 0)

    def _dias_op_tipicos_dow(y, m, dow):
        return sum(1 for dn in range(1, monthrange(y, m)[1] + 1)
                   if date(y, m, dn).weekday() == dow and _horas_dow_feriado(date(y, m, dn)) > 0)

    dias_op_sem_real = sum(1 for i in range(7) if opera_no_dia(seg + timedelta(days=i)))
    meta_sem_valor = 0.0
    # ...e, no mesmo laco, a fatia que cabia aos dias JA CORRIDOS, incluindo
    # hoje. Antes a projecao dividia o caixa de quinta pelo peso de segunda a
    # quarta; a semana da Escova saiu projetada em R$ 32.058 contra um recorde
    # historico de R$ 15.630. Os dois lados da divisao tem que cobrir os
    # mesmos dias.
    meta_sem_corrida = 0.0
    for i in range(7):
        d = seg + timedelta(days=i)
        if not opera_no_dia(d):
            continue
        # Se a data cai no mes corrente E temos meta_por_data especifica, usa
        # (respeita peso_semana_do_mes e caixa_medio_dow). Senao, rateia flat
        # pelo mes daquele dia.
        if d.year == hoje.year and d.month == hoje.month and meta_por_data.get(d, 0.0) > 0:
            _v = meta_por_data[d]
        else:
            meta_mes_d = _meta_mensal_do_mes(d.year, d.month)
            dias_tipic_d = _dias_op_tipicos_mes(d.year, d.month)
            # Peso por dow: se caixa_medio_dow tem info, usa proporcional; senao flat.
            _dow = d.weekday()
            _v = meta_mes_d / max(dias_tipic_d, 1)
            if sum(caixa_medio_dow.values()) > 0:
                total_dow_mes = sum(caixa_medio_dow[i] * _dias_op_tipicos_dow(d.year, d.month, i) for i in range(7))
                if total_dow_mes > 0:
                    _v = meta_mes_d * caixa_medio_dow[_dow] / total_dow_mes
        meta_sem_valor += _v
        if d <= hoje:
            meta_sem_corrida += _v
    # Semana: peso ate ontem (fechados) e de hoje em diante (restantes)
    def _peso_dias(ini_d: date, fim_d: date):
        s = 0.0; d = ini_d
        while d <= fim_d:
            if opera_no_dia(d):
                s += (peso_dow.get(d.weekday(), 0) or 0)
            d += timedelta(days=1)
        return s
    ontem = hoje - timedelta(days=1)
    p_real_sem = _peso_dias(seg, min(ontem, dom)) if ontem >= seg else 0.0
    p_rest_sem = _peso_dias(max(hoje, seg), dom)
    meta_sem = calc_meta(a_semanal["kpis"]["caixa"], round(meta_sem_valor, 2),
                         a_semanal["kpis"]["dias_op"], dias_op_sem_real,
                         peso_realizado=p_real_sem, peso_restante=p_rest_sem,
                         meta_corrida=round(meta_sem_corrida, 2),
                         dias_restantes=_dias_rest(dom))

    # META ANO: soma das metas mensais dos 12 meses. Cada mes usa
    # META_MENSAL_POR_MES[YYYY-MM] se definido; senao META_MENSAL (fallback).
    # Meses anteriores a DATA_INAUGURACAO da unidade recebem meta 0 (loja
    # ainda nao existia). Antes: META_MENSAL × 12 — quebrava quando os meses
    # tinham valores diferentes (SPA cresce 20→30→40→50 set-dez).
    # Le DATA_INAUGURACAO via globals() pra evitar NameError quando alguma
    # atribuicao dentro desta funcao enclosing faz Python tratar como local.
    _data_inaug = globals().get('DATA_INAUGURACAO')
    def _meta_mes_do_ano(ano, mes):
        key = f"{ano}-{mes:02d}"
        if key in META_MENSAL_POR_MES:
            return META_MENSAL_POR_MES[key]
        if _data_inaug and (ano < _data_inaug.year or
                            (ano == _data_inaug.year and mes < _data_inaug.month)):
            return 0.0
        return META_MENSAL
    meta_ano_valor = round(sum(_meta_mes_do_ano(hoje.year, m) for m in range(1, 13)), 2)

    # dias operacionais do ano corrente (no ano de abertura, desde 23/07/26) até 31/12
    # · exclui domingos antes de DATA_INICIO_DOM; inclui a partir daí
    def _dias_op(ini_d: date, fim_d: date) -> int:
        n, d = 0, ini_d
        while d <= fim_d:
            if opera_no_dia(d): n += 1
            d += timedelta(days=1)
        return n

    data_abertura = date(2026, 7, 23)
    fim_ano_dt = fim_ano
    ini_anual_eff = max(data_abertura, ini_ano)
    dias_op_total = _dias_op(ini_anual_eff, fim_ano_dt)
    # hoje so conta como corrido depois da primeira venda, igual ao mes
    dias_op_realizados = dias_op_total - _dias_rest(fim_ano_dt)
    # Anual: pesa desde abertura (ou inicio do ano, o mais tarde) ate ontem,
    # vs hoje ate fim do ano.
    p_real_ano = _peso_dias(ini_anual_eff, min(ontem, fim_ano_dt)) if ontem >= ini_anual_eff else 0.0
    p_rest_ano = _peso_dias(max(hoje, ini_anual_eff), fim_ano_dt)

    # O ANO NAO PODE SER PROJETADO POR MEDIA — de nenhum tipo.
    # A Escova fez R$ 731/dia em julho, R$ 1.321 em agosto, R$ 1.708 em
    # setembro e R$ 2.067 em outubro: triplicou. Qualquer media dos dias ja
    # corridos carrega a rampa de abertura dentro dela, e por isso o painel
    # dizia 68,6% do ano quando o ritmo de outubro aponta 91,5%. Pior: usar a
    # meta corrida do ano tambem nao serve, porque julho tem meta cheia de
    # R$ 60.000 contra R$ 6.577 realizados em 9 dias de loja.
    #
    # A unica leitura honesta e: o que ja esta no caixa, mais o resto do ano no
    # nivel de venda do MES CORRENTE (o unico periodo que descreve a loja de hoje).
    meta_ano_corrida = round(
        sum(_meta_mes_do_ano(hoje.year, m) for m in range(1, hoje.month))
        + meta_mes_corrida, 2)
    _ratio_mes = ((a_mensal["kpis"]["caixa"] / meta_mes_corrida)
                  if meta_mes_corrida > 0 else None)
    _rotulo_ano = "ritmo_do_mes_corrente"
    # 1a semana do mes: um dia de venda (ou nenhum) esticado pelo resto do ano dava
    # projecao de milhoes ou zero. Ate o dia 7 vale o nivel de venda do mes anterior.
    _ant_mes = meses.get((ini_mes - timedelta(days=1)).strftime("%Y-%m")) or {}
    if hoje.day <= 7 and _ant_mes.get("caixa") and META_MENSAL > 0:
        _ratio_mes = _ant_mes["caixa"] / META_MENSAL
        _rotulo_ano = "ritmo_do_mes_anterior"
    _proj_ano = (a_anual["kpis"]["caixa"]
                 # Nivel de venda de hoje mantido ate dezembro. Ate 01/01/2027
                 # multiplicava a meta que falta: com meta que sobe todo mes, a
                 # projecao "crescia" junto com a meta, sem venda nenhuma.
                 + (max(META_MENSAL - meta_mes_corrida, 0)
                    + META_MENSAL * (12 - hoje.month)) * _ratio_mes
                 ) if _ratio_mes is not None else None
    # Loja com menos de 60 dias nao tem ritmo, tem estreia: o Spa projetava
    # 111,1% do ano a partir de 14 dias que incluiam pacote de inauguracao.
    _nova = bool(_data_inaug and (hoje - _data_inaug).days < 60)
    meta_ano = (calc_meta(a_anual["kpis"]["caixa"], meta_ano_valor,
                          dias_op_realizados, dias_op_total,
                          peso_realizado=p_real_ano, peso_restante=p_rest_ano,
                          meta_corrida=meta_ano_corrida,
                          projecao_forcada=(brl_round(_proj_ano)
                                            if _proj_ano is not None else None),
                          metodo_rotulo=_rotulo_ano,
                          baixa_confianca_extra=_nova)
                if meta_ano_valor > 0 else {})

    # === Ticket meta OPERACIONAL: derivado da meta de caixa e das visitas projetadas ===
    # Racional: se o ritmo de visitas atual continuar até o fim do período, quanto precisa
    # cada visita render pra bater a meta de caixa? Esse é o alvo REAL de ticket, não
    # um número fixo. Se a loja atrai muitas visitas, o ticket alvo cai; se atrai poucas,
    # o ticket alvo sobe. Assim o alvo se auto-ajusta ao mix operacional real.
    def _inject_ticket_meta(aba_kpis, meta_periodo, dias_realizados, dias_total):
        # Base = n_trans_com_pagto (comandas pagantes), MESMO denominador do
        # ticket_medio oficial Trinks. Antes usava cliente_dia (par cliente×dia)
        # que criava ticket_atual Trinks (por comanda) vs ticket_alvo (por
        # cliente×dia) — nao batia. 27/10/2026.
        v_atual = aba_kpis.get("n_trans_com_pagto", aba_kpis.get("n_trans", 0))
        ritmo_visitas = v_atual / max(dias_realizados, 1)
        visitas_proj = round(ritmo_visitas * dias_total)
        meta_v = meta_periodo.get("meta", 0)
        realizado = meta_periodo.get("realizado", 0)
        falta_caixa = meta_v - realizado
        visitas_rest = max(visitas_proj - v_atual, 0)
        ticket_atual = aba_kpis.get("ticket_medio", 0)
        ticket_alvo_total = meta_v / max(visitas_proj, 1) if visitas_proj > 0 else 0

        # Status da janela
        if v_atual == 0 and dias_realizados >= dias_total:
            status = "fechado"   # período sem operação (ex: dom)
            ticket_alvo_restante = 0
        elif visitas_rest == 0:
            status = "encerrado_batido" if falta_caixa <= 0 else "encerrado_deficit"
            ticket_alvo_restante = 0
        else:
            status = "em_curso"
            ticket_alvo_restante = max(falta_caixa, 0) / visitas_rest

        gap = max(ticket_alvo_restante - ticket_atual, 0)
        aba_kpis["ticket_meta"] = brl_round(ticket_alvo_restante)
        aba_kpis["ticket_meta_periodo"] = brl_round(ticket_alvo_total)
        aba_kpis["ticket_atingimento_pct"] = round(ticket_atual / max(ticket_alvo_restante, 1) * 100, 1) if ticket_alvo_restante > 0 else (100.0 if status == "encerrado_batido" else 0.0)
        aba_kpis["ticket_gap_por_atend"] = brl_round(gap)
        aba_kpis["visitas_projetadas"] = visitas_proj
        aba_kpis["visitas_restantes"] = visitas_rest
        aba_kpis["ticket_meta_status"] = status
        aba_kpis["ticket_meta_deficit_caixa"] = brl_round(max(falta_caixa, 0))
        aba_kpis["ticket_meta_supera_caixa"] = brl_round(max(-falta_caixa, 0))

    _inject_ticket_meta(a_diario["kpis"], meta_dia, 1, 1)
    _inject_ticket_meta(a_semanal["kpis"], meta_sem, a_semanal["kpis"]["dias_op"], dias_op_sem_real)
    _inject_ticket_meta(a_mensal["kpis"], meta_mensal, a_mensal["kpis"]["dias_op"], dias_op_mes_real)
    if meta_ano_valor > 0:
        _inject_ticket_meta(a_anual["kpis"], meta_ano, dias_op_realizados, dias_op_total)

    def hora_media(hora_list, dias):
        return [{"h": x["h"], "media": round(x["n"] / max(dias, 1), 2), "n_total": x["n"]} for x in hora_list]

    cota_final = t.consumo()

    # ==== MONITOR COTA TRINKS: alerta se < 20% restante ====
    # Trinks tem 10k req/mes. 429 persistente mata o pipeline inteiro silenciosamente.
    # Grava cota_status.json que o watchdog e o painel leem. Flag 'critico' quando
    # saldoRestante/cotaTotal < 20%. Permite agir ANTES de bater o teto.
    try:
        _cota_total = int(cota_final.get("cotaTotal") or 0)
        _cota_saldo = int(cota_final.get("saldoRestante") or 0)
        _cota_pct = (_cota_saldo / max(_cota_total, 1)) * 100
        if _cota_pct < 10: _nivel = "critico"
        elif _cota_pct < 20: _nivel = "alerta"
        else: _nivel = "ok"
        _status_file = DATA_UNIT / "cota_status.json"
        _status_file.parent.mkdir(parents=True, exist_ok=True)
        _status_file.write_text(json.dumps({
            "unidade": UNIT,
            "plano": cota_final.get("plano"),
            "total": _cota_total,
            "usado": int(cota_final.get("totalUtilizado") or 0),
            "saldo": _cota_saldo,
            "pct_restante": round(_cota_pct, 2),
            "nivel": _nivel,
            "gerado_em": datetime.now(BRT).isoformat(timespec="seconds"),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        if _nivel != "ok":
            print(f"[cota] {_nivel.upper()}: {_cota_pct:.1f}% restante ({_cota_saldo}/{_cota_total}) · ver {_status_file.name}")
    except Exception as _e:
        print(f"[cota] erro ao gravar status: {_e}")

    # ==== STONE reconciliação (se CSV existe) ====
    stone_data = None
    try:
        from stone_processor import processar_stone_csv
        # extrair transações Trinks (só cartão/PIX/dinheiro) para o matcher
        trinks_tx = []
        try:
            _pm = ((json.loads(PROF_CACHE.read_text(encoding="utf-8")).get("payload") or {}).get("prof_map")) or {}
        except Exception as _e:
            _pm = {}
            print(f"[stone] aviso: nomes de profissionais indisponiveis ({_e}); coluna fica NAO VEJO")
        def _quem(tr):
            # Trinks nao grava quem lancou o pagamento: so quem executou o servico e quem vendeu pacote/produto.
            out = []
            for chave, lista, papel in (("idProfissionalQueRealizouServico", "servicos", "executou"),
                                        ("IdProfissionalQueRealizouAVenda", "pacotes", "vendeu"),
                                        ("IdProfissionalQueRealizouAVenda", "produtos", "vendeu")):
                for it in (tr.get(lista) or []):
                    pid = it.get(chave)
                    if not pid:
                        continue
                    nome = _pm.get(str(pid)) or "NÃO VEJO"
                    rot = f"{nome} ({papel})"
                    if rot not in out:
                        out.append(rot)
            return " · ".join(out)
        for tr in transac:
            dt = None
            dt_full = None
            try:
                if tr.get("dataHora"):
                    dt_full = parse_trinks_dt(tr["dataHora"])
                    dt = dt_full.date()
            except Exception:
                pass
            cli = (tr.get("cliente") or {}).get("nome", "")
            for fp in (tr.get("formasPagamentos") or []):
                trinks_tx.append({
                    "data": dt,
                    "data_hora": dt_full,  # datetime completo (para gap temporal)
                    "meio": fp.get("nome", ""),
                    "valor": float(fp.get("valor") or 0),
                    "cliente": cli,
                    "profissional": _quem(tr),
                })
        stone_data = processar_stone_csv(STONE_CSV, trinks_tx, hoje=hoje)  # hoje em BRT
        print(f"[stone] {'OK · ' + str(stone_data['total_lancamentos']) + ' lancamentos' if stone_data else 'sem CSV · aba vazia'}")
        # Enriquece aplicacao_reserva com a ficha do produto (config).
        # Não há mais meta de acúmulo: a Stone opera como conta de passagem — o caixa
        # é varrido pra reserva, rende alguns dias e sai numa sangria pro banco
        # principal. Medir "% de uma meta de acúmulo" sobre um saldo em trânsito não
        # dizia nada, então o KPI saiu.
        _res_cfg = _cfg.get("reserva_stone") or {}
        if stone_data and _res_cfg and stone_data.get("aplicacao_reserva"):
            ar = stone_data["aplicacao_reserva"]
            ar["rendimento_previsto_30d"] = float(_res_cfg.get("rendimento_previsto_30d") or 0)
            ar["produto"] = _res_cfg.get("produto", "CDB Stone")
            ar["resgate"] = _res_cfg.get("resgate", "imediato")
            ar["ultima_conferencia_app"] = _res_cfg.get("ultima_conferencia_app", "")
    except Exception as e:
        print(f"[stone] erro: {e}")
        stone_data = None

    # === Auditoria de cancelados com valor > 0 (walk-in only) ===
    # Preço mediano por serviço · POR MÊS (respeita correções de tabela)
    from statistics import median
    from unicodedata import normalize as _norm
    servico_precos_mes = defaultdict(lambda: defaultdict(list))  # {ym: {serv: [valores]}}
    servico_precos_geral = defaultdict(list)                     # fallback global
    for a in agend:
        if (a.get("status") or {}).get("nome") == "Finalizado":
            v = float(a.get("valor") or 0)
            s = (a.get("servico") or {}).get("nome") or ""
            dt_iso = (a.get("dataHoraInicio") or "")[:7]  # YYYY-MM
            if v > 0 and s and dt_iso:
                servico_precos_mes[dt_iso][s].append(v)
                servico_precos_geral[s].append(v)
    preco_mediano_mes = {
        ym: {s: median(vs) for s, vs in servs.items() if len(vs) >= 2}
        for ym, servs in servico_precos_mes.items()
    }
    preco_mediano_geral = {s: median(vs) for s, vs in servico_precos_geral.items() if len(vs) >= 2}

    def _preco_ref(serv, data_iso):
        """Retorna o preço mediano do serviço no MÊS do cancelamento (fallback: geral)."""
        if not serv:
            return None
        if data_iso:
            ym = data_iso[:7]
            p = preco_mediano_mes.get(ym, {}).get(serv)
            if p:
                return p
        return preco_mediano_geral.get(serv)

    # Índice Stone: (data_iso, valor_rounded) → lista de origens (nome do pagador)
    def _dstr_to_iso(s):
        try: return datetime.strptime(s.split()[0], "%d/%m/%Y").date().isoformat()
        except Exception: return None
    def _norm_nome(s):
        # remove acentos, normaliza pra minúsculo, tokeniza por palavra
        s = _norm("NFKD", (s or "").lower()).encode("ascii", "ignore").decode()
        # substitui não-alfanuméricos por espaço, split, filtra stop-tokens curtos/comuns
        import re as _re
        stop = {"da", "de", "do", "das", "dos", "e", "ltda", "ltd", "sa", "junior", "jr"}
        tokens = _re.findall(r"[a-z0-9]+", s)
        return [t for t in tokens if len(t) >= 3 and t not in stop]

    stone_idx = defaultdict(list)
    if stone_data:
        try:
            import csv as _csv
            with open(STONE_CSV, encoding="utf-8") as fh:
                rows = list(_csv.reader(fh))
            hdr = rows[0]; icol = {c: i for i, c in enumerate(hdr)}
            for r in rows[1:]:
                if not r or len(r) < 8: continue
                if r[0] == "Crédito" and r[1] in ("Transação", "Pix", "Recebível de Cartão"):
                    d = _dstr_to_iso(r[icol["Data"]])
                    if not d: continue
                    try:
                        v = float(r[2].replace(".", "").replace(",", ".").replace("R$", "").strip())
                    except Exception:
                        continue
                    stone_idx[(d, round(v, 2))].append({
                        "origem": r[icol["Origem"]],
                        "tipo": r[1],
                    })
        except Exception:
            pass

    # Data de corte: dia da inauguração (23/07) — cancelamentos até essa data
    # são testes de setup do Trinks. Filtrados da auditoria mas contados no total_excluidos.
    DATA_INAUGURACAO = "2026-07-23"
    canc_excluidos_inaug = 0
    canc_excluidos_valor = 0.0

    # Remarcação (02/12/2026): a cliente cancela um horário e é atendida e paga
    # em outro, no mesmo dia ou no seguinte. O PIX dela é do horário novo, e o
    # filtro 3 abaixo chamava isso de "crítico, possível skimming". Pedido do
    # Rodrigo: a auditoria tem que dizer o que é risco de fato.
    pagou_no_dia = set()
    for _t in transac:
        try:
            _cid = (_t.get("cliente") or {}).get("id")
            if _cid is None or float(_t.get("totalPagar") or 0) <= 0:
                continue
            if not (_t.get("dataReferencia") or _t.get("dataHora")):
                continue
            pagou_no_dia.add((_cid, data_da_venda(_t).date().isoformat()))
        except Exception:
            continue

    def _remarcou_e_pagou(cid, data_iso):
        if cid is None or not data_iso:
            return False
        try:
            d0 = date.fromisoformat(data_iso)
        except ValueError:
            return False
        return any((cid, (d0 + timedelta(days=k)).isoformat()) in pagou_no_dia for k in (0, 1))

    canc_com_valor = []
    for a in agend:
        if (a.get("status") or {}).get("nome") == "Cancelado":
            dt = a.get("dataHoraInicio", "")
            v = float(a.get("valor") or 0)
            prof = (a.get("profissional") or {}).get("nome") or ""
            cli = (a.get("cliente") or {}).get("nome") or ""
            serv = (a.get("servico") or {}).get("nome") or ""
            data_iso = dt.split("T")[0] if dt else None

            # Filtra testes de inauguração (até 23/07 inclusive)
            if data_iso and data_iso <= DATA_INAUGURACAO:
                canc_excluidos_inaug += 1
                canc_excluidos_valor += v
                continue

            valor_zero = v == 0

            # Flag 1: sem profissional atribuído
            sem_prof = not prof.strip()

            # Flag 2: valor atípico — compara com mediana do MÊS do cancelamento
            preco_ref = _preco_ref(serv, data_iso)
            valor_atipico = False
            if not valor_zero and preco_ref and preco_ref > 0:
                valor_atipico = abs(v - preco_ref) / preco_ref > 0.20

            # Flag 3: match Stone (só faz sentido se tem valor)
            stone_matches = []
            match_por_nome = False
            if not valor_zero:
                stone_matches = stone_idx.get((data_iso, round(v, 2)), []) if data_iso else []
                cli_tokens = set(_norm_nome(cli))
                for m in stone_matches:
                    orig_tokens = set(_norm_nome(m["origem"]))
                    if cli_tokens & orig_tokens and len(cli_tokens & orig_tokens) >= 2:
                        match_por_nome = True
                        break

            remarcou = (not valor_zero) and _remarcou_e_pagou(
                (a.get("cliente") or {}).get("id"), data_iso)

            # Nível de risco (valor_zero = 'info' por padrão, exceto se sem prof também)
            if remarcou and (match_por_nome or stone_matches):
                risco = "ok"            # cancelou e pagou outro horário: o PIX é do novo
            elif match_por_nome:
                risco = "critico"
            elif stone_matches and not valor_atipico:
                risco = "revisar"
            elif valor_zero and sem_prof:
                risco = "atencao"       # zero valor E sem prof — anomalia dupla
            elif valor_zero:
                risco = "info"          # zero valor · walk-in que não virou venda
            elif sem_prof or valor_atipico:
                risco = "atencao"
            else:
                risco = "ok"

            # Observações do agendamento (contexto do cancelamento)
            obs_cli = (a.get("observacoesDoCliente") or "").strip()
            obs_est = (a.get("observacoesDoEstabelecimento") or "").strip()
            canc_com_valor.append({
                "id": a.get("id"),
                "data": dt,
                "valor": v,
                "profissional": prof,
                "cliente": cli,
                "servico": serv,
                "sem_prof": sem_prof,
                "valor_atipico": valor_atipico,
                "valor_zero": valor_zero,
                "preco_ref": preco_ref,
                "stone_match_n": len(stone_matches),
                "stone_match_nomes": [m["origem"] for m in stone_matches],
                "match_por_nome": match_por_nome,
                "remarcou_e_pagou": remarcou,
                "risco": risco,
                "obs_cliente": obs_cli[:200] if obs_cli else "",
                "obs_estabelecimento": obs_est[:200] if obs_est else "",
            })
    canc_com_valor.sort(key=lambda x: x["data"], reverse=True)

    # === FORENSE de cancelados suspeitos · /v1/agendamentos/{id} ===
    # Só busca detalhe pros de risco != ok (crítico/atenção/revisar) → limita custo.
    # Cache 72h por ID (histórico não muda depois do fato).
    agend_det_cache = {}
    if AGEND_DET_CACHE.exists():
        try: agend_det_cache = json.loads(AGEND_DET_CACHE.read_text(encoding="utf-8"))
        except Exception: agend_det_cache = {}
    agora_iso = datetime.now(BRT).isoformat()
    canc_top_risco = [x for x in canc_com_valor if x["risco"] in ("critico", "atencao", "revisar")][:40]
    n_fetched = 0
    for item in canc_top_risco:
        aid = item.get("id")
        if not aid: continue
        cached = agend_det_cache.get(str(aid))
        cache_ok = False
        if cached:
            try:
                gerado = datetime.fromisoformat(cached.get("_gerado_em","").replace("Z","+00:00"))
                if gerado.tzinfo is None: gerado = gerado.replace(tzinfo=BRT)
                if (datetime.now(BRT) - gerado).total_seconds()/3600 < TTL_AGEND_DET_HORAS:
                    cache_ok = True
            except Exception: pass
        if not cache_ok:
            try:
                det = t.get(f"/v1/agendamentos/{aid}")
                if isinstance(det, dict):
                    det["_gerado_em"] = agora_iso
                    agend_det_cache[str(aid)] = det
                    cached = det
                    n_fetched += 1
            except Exception as e:
                print(f"  [agend/{aid}] {e}")
                cached = None
        if cached:
            hist = cached.get("historicoStatus") or cached.get("historico") or []
            criado_por = cached.get("criadoPor") or cached.get("usuarioCriacao") or (cached.get("criadoPorUsuario") or {}).get("nome")
            cancelado_em = None
            cancelado_por = None
            for h in (hist if isinstance(hist, list) else []):
                st = ((h.get("status") or {}).get("nome") if isinstance(h.get("status"), dict) else h.get("status")) or ""
                if "cancel" in st.lower():
                    cancelado_em = h.get("dataHora") or h.get("data")
                    cancelado_por = h.get("usuario") or (h.get("usuarioAcao") or {}).get("nome")
                    break
            item["criado_por"] = criado_por
            item["cancelado_em"] = cancelado_em
            item["cancelado_por"] = cancelado_por
    if n_fetched:
        AGEND_DET_CACHE.write_text(json.dumps(agend_det_cache, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[agend detail] {n_fetched} buscas novas · cache {len(agend_det_cache)} IDs")

    # === DESVIO da tabela (preço praticado vs oficial do catálogo) ===
    # Traz TODOS os serviços com histórico de venda (o card é colapsável, então
    # a lista completa não polui). Ordena por magnitude do desvio · desvios <3%
    # ganham sinal 'ok' pra sinalizar que estão dentro da tabela.
    desvio_tabela = []
    for nome, info in tabela_precos.items():
        praticado = preco_mediano_geral.get(nome)
        if not praticado: continue
        tabela = info["preco"]
        if tabela <= 0: continue
        diff = praticado - tabela
        pct = diff / tabela * 100
        if abs(pct) < 3:
            sinal = "ok"
        else:
            sinal = "desconto" if diff < 0 else "premium"
        desvio_tabela.append({
            "servico": nome,
            "tabela": round(tabela, 2),
            "praticado": round(praticado, 2),
            "diff": round(diff, 2),
            "pct": round(pct, 1),
            "sinal": sinal,
        })
    desvio_tabela.sort(key=lambda x: -abs(x["pct"]))

    # Agregações
    canc_por_prof = defaultdict(lambda: {"n": 0, "v": 0.0})
    canc_por_serv = defaultdict(lambda: {"n": 0, "v": 0.0})
    for x in canc_com_valor:
        p = x["profissional"] or "—"
        s = x["servico"] or "—"
        canc_por_prof[p]["n"] += 1; canc_por_prof[p]["v"] += x["valor"]
        canc_por_serv[s]["n"] += 1; canc_por_serv[s]["v"] += x["valor"]

    resumo_risco = Counter(x["risco"] for x in canc_com_valor)

    _unidade_meta = (_cfg.get("unidades") or {}).get(UNIT, {}) or {}
    payload = {
        # BRT com offset explícito (-03:00) — JS new Date() interpreta correto
        "gerado_em": datetime.now(BRT).isoformat(timespec="seconds"),
        "hoje": hoje.isoformat(),
        "_unidade_ativa": UNIT,
        "unidade": {
            "produto": _unidade_meta.get("produto"),
            "marca": _unidade_meta.get("marca"),
            "tipo": _unidade_meta.get("tipo"),
            "filial": _unidade_meta.get("filial"),
            "cidade": _unidade_meta.get("cidade"),
        } if _unidade_meta else None,
        "meta_mensal_valor": META_MENSAL,
        "super_meta_mensal_valor": SUPER_META_MENSAL,
        "dias_op_mes": dias_op_mes_real,
        "dias_atipicos": dias_atipicos,
        "sazonalidade": {
            "peso_dow": {DOW_NOMES[i]: round(peso_dow[i]*100, 1) for i in range(7)},
            "meta_dia_por_dow": {DOW_NOMES[i]: meta_dia_por_dow[i] for i in range(7)},
            "n_dias_dow_mes": {DOW_NOMES[i]: n_dias_dow_mes[i] for i in range(7)},
            "horas_por_dow": {DOW_NOMES[i]: HORAS_POR_DOW[i] for i in range(7)},
            "hora_abertura": int(_cfg.get("hora_abertura", 9)),
            "feriados_6h": sorted(d.isoformat() for d in FERIADOS_6H),
            "horario_domingo_feriado": f"9h-{9+int(HORAS_FERIADO)}h",
            "curva_horaria": curva_horaria,
            "amostra_dias_ano": len(dias_vistos),
            "data_inicio_domingo": _dom_ini_str,
            "domingo_ativo_no_mes": n_dias_dow_mes[6] > 0,
            "peso_sem_do_mes": {str(k): round(v*100, 1) for k, v in peso_sem_mes.items()},
            "sem_mes_meta": sem_mes_meta,
            "fonte_sem_mes": fonte_sem_mes,
            "peso_mes_ano": {m: round(peso_mes_ano.get(m, 0)*100, 1) for m in range(1, 13)},
            "fonte_mes_ano": fonte_mes_ano,
            "meta_por_data": {dt.isoformat(): m for dt, m in meta_por_data.items() if m > 0},
            "meta_por_data_fonte": meta_por_data_fonte,
        },
        "cota_api": cota_final,
        # metas_franqueadora só aplica a unidades que seguem o plano de recepção
        # (pacotes/fast_retoque/produtos com meta por recepcionista). SPA não usa.
        "metas_franqueadora": (
            {
                "recepcionistas": N_RECEPCIONISTAS,
                "por_recepcionista_mensal": _por_rec,
                "meta_mensal_total": META_MENSAL,
                "categorias_mensal": {
                    "pacotes": METAS_CATEGORIA_MENSAL.get("pacotes", 0),
                    "fast_retoque": METAS_CATEGORIA_MENSAL.get("fast_retoque", 0),
                    "produtos": METAS_CATEGORIA_MENSAL.get("produtos", 0),
                    "servicos_gerais": max(META_MENSAL - _subtotal_franq, 0),
                },
                "subtotal_franqueadora": _subtotal_franq,
            }
            if _unit_cfg.get("usa_metas_franqueadora", True) else None
        ),
        # Flags de config da unidade (frontend le pra decidir qual card mostrar)
        "unidade_config": {
            "usa_categoria_native": bool(_unit_cfg.get("usa_categoria_native", False)),
            "usa_metas_franqueadora": bool(_unit_cfg.get("usa_metas_franqueadora", True)),
            "cadeira_unica": _unit_cfg.get("cadeira_unica"),
            "comissao_producao_pct": _unit_cfg.get("comissao_producao_pct"),
            "data_inauguracao": _unit_cfg.get("data_inauguracao"),
        },
        "comissoes": dict(comissoes_data, **{
            "categorias_sem_taxa": sorted(CATS_SEM_TAXA.values()),
            "regra_padrao_pct": TAXA_PADRAO[0],
            "taxa_fonte": "data/comissoes.json",
        }),
        "prof_meta": {str(k): v for k, v in prof_meta_global.items()},
        "catalogo_servicos": {
            "n_total": len(tabela_precos),
            "desvio_tabela": desvio_tabela[:30],
            "n_com_desvio": len(desvio_tabela),
        },
        "catalogo_produtos": {
            # /v1/produtos listing so devolve id+nome (nao preco/categoria).
            # Pra ter detalhes precisaria hit /v1/produtos/{id} individual —
            # 148 requests, muito custo. Ranking de vendas ja vem completo
            # em ranking_produtos (via valorUnitario nas transacoes).
            "n_total": len(produtos_tabela),
            "todos_nomes": sorted(produtos_tabela.keys()),
        },
        "stone": stone_data,
        "auditoria_cancelados": {
            "n_com_valor": len(canc_com_valor),
            "v_total": round(sum(x["valor"] for x in canc_com_valor), 2),
            "excluidos_inauguracao_n": canc_excluidos_inaug,
            "excluidos_inauguracao_v": round(canc_excluidos_valor, 2),
            "data_corte": "2026-07-23",
            "resumo_risco": dict(resumo_risco),
            "por_profissional": sorted(
                [{"nome": p, "n": d["n"], "v": round(d["v"], 2)} for p, d in canc_por_prof.items()],
                key=lambda x: -x["v"],
            ),
            "por_servico": sorted(
                [{"nome": s, "n": d["n"], "v": round(d["v"], 2)} for s, d in canc_por_serv.items()],
                key=lambda x: -x["v"],
            ),
            "lista": canc_com_valor,
        },
        "historico": {
            "semanas": historico_semanas,
            "dias": historico_dias,
            "caixa_dia": caixa_dia,
        },
        "abas": {
            "anual": {
                "kpis": a_anual["kpis"], "meta": meta_ano, "categorias": a_anual["categorias"],
                "meses": meses, "top_ltv": ltv_ano,
                "novos_vs_recorr": nvr_ano,
                "novos_vs_recorr_abertura": nvr_abertura,
                "rentabilidade_hora": a_anual["rentabilidade_hora"],
                "hora_media": hora_media(a_anual["hora_abs"], a_anual["kpis"]["dias_op"]),
                "ranking_prof": a_anual["ranking_prof"],
                "ranking_prof_total_n": a_anual.get("ranking_prof_total_n", 0),
                "ranking_prof_executor": a_anual.get("ranking_prof_executor", []),
                "ranking_serv": a_anual["ranking_serv"],
                "ranking_produtos": a_anual.get("ranking_produtos", []),
                "ranking_pacotes": a_anual.get("ranking_pacotes", []),
                "upsell_produtos": a_anual.get("upsell_produtos", []),
                "upsell_pacotes": a_anual.get("upsell_pacotes", []),
                "meios_pagamento": a_anual["meios_pagamento"], "descontos": a_anual["descontos"],
                "clientes_top": a_anual["clientes_top"],
                "cadeiras_utilizacao": a_anual["cadeiras_utilizacao"],
                "agregacao": a_anual.get("agregacao", {}),
                "densidade_hora": a_anual["densidade_hora"],
                "parcelas": a_anual.get("parcelas", []),
                "categoria_native": a_anual.get("categoria_native", []),
                "pacotes_por_categoria": a_anual.get("pacotes_por_categoria", {}),
                "pacotes_sem_categoria_v": a_anual.get("pacotes_sem_categoria_v", 0),
                "churn_early": churn,
                "serie_novos_dia": serie_novos_dia,
                "cross_sell": cross_sell_data,
                "aniversariantes": aniversariantes,
                "seg_canal": seg_canal,
                "desde_abertura": desde_abertura,
                "seg_genero": seg_genero,
                "seg_bairro": seg_bairro,
                "seg_etiquetas": [{"nome": k, "n": v} for k, v in etiquetas_ctr.most_common()],
                "obs_alertas": obs_alertas[:30],
                "obs_agend_alertas": obs_agend_alertas[:30],
                "clientes_snapshot": clientes_snapshot,
                "clientes_cadastro": clientes_cadastro,
            },
            "mensal": {
                "kpis": a_mensal["kpis"], "meta": meta_mensal, "categorias": a_mensal["categorias"],
                "categoria_native": a_mensal.get("categoria_native", []),
                "pacotes_por_categoria": a_mensal.get("pacotes_por_categoria", {}),
                "pacotes_sem_categoria_v": a_mensal.get("pacotes_sem_categoria_v", 0),
                "novos_vs_recorr": nvr_mes, "rentabilidade_hora": a_mensal["rentabilidade_hora"],
                "por_dia_mes": a_mensal["por_dia_mes"],
                "hora_media": hora_media(a_mensal["hora_abs"], a_mensal["kpis"]["dias_op"]),
                "ranking_prof": a_mensal["ranking_prof"],
                "ranking_prof_total_n": a_mensal.get("ranking_prof_total_n", 0),
                "ranking_prof_executor": a_mensal.get("ranking_prof_executor", []),
                "ranking_serv": a_mensal["ranking_serv"],
                "ranking_produtos": a_mensal.get("ranking_produtos", []),
                "ranking_pacotes": a_mensal.get("ranking_pacotes", []),
                "upsell_produtos": a_mensal.get("upsell_produtos", []),
                "upsell_pacotes": a_mensal.get("upsell_pacotes", []),
                "meios_pagamento": a_mensal["meios_pagamento"], "descontos": a_mensal["descontos"],
                "clientes_top": a_mensal["clientes_top"],
                "cadeiras_utilizacao": a_mensal["cadeiras_utilizacao"],
                "agregacao": a_mensal.get("agregacao", {}),
                "densidade_hora": a_mensal["densidade_hora"],
            },
            "semanal": {
                "kpis": {**a_semanal["kpis"], "periodo_ini": seg.isoformat(), "periodo_fim": dom.isoformat()},
                "meta": meta_sem, "categorias": a_semanal["categorias"],
                "categoria_native": a_semanal.get("categoria_native", []),
                "pacotes_por_categoria": a_semanal.get("pacotes_por_categoria", {}),
                "pacotes_sem_categoria_v": a_semanal.get("pacotes_sem_categoria_v", 0),
                "novos_vs_recorr": nvr_sem,
                "por_dow": a_semanal["por_dow"],
                "hora_media": hora_media(a_semanal["hora_abs"], a_semanal["kpis"]["dias_op"]),
                "ranking_prof": a_semanal["ranking_prof"],
                "ranking_prof_total_n": a_semanal.get("ranking_prof_total_n", 0),
                "ranking_prof_executor": a_semanal.get("ranking_prof_executor", []),
                "ranking_serv": a_semanal["ranking_serv"],
                "ranking_produtos": a_semanal.get("ranking_produtos", []),
                "ranking_pacotes": a_semanal.get("ranking_pacotes", []),
                "upsell_produtos": a_semanal.get("upsell_produtos", []),
                "upsell_pacotes": a_semanal.get("upsell_pacotes", []),
                "rentabilidade_hora": a_semanal["rentabilidade_hora"],
                "meios_pagamento": a_semanal["meios_pagamento"],
                "clientes_top": a_semanal["clientes_top"],
                "semana_anterior": semana_anterior,
                "cadeiras_utilizacao": a_semanal["cadeiras_utilizacao"],
                "agregacao": a_semanal.get("agregacao", {}),
                "densidade_hora": a_semanal["densidade_hora"],
            },
            "diario": {
                "kpis": {**a_diario["kpis"], "dia_semana": DOW_NOMES[hoje.weekday()], "data": hoje.isoformat()},
                "meta": meta_dia, "categorias": a_diario["categorias"],
                "categoria_native": a_diario.get("categoria_native", []),
                "pacotes_por_categoria": a_diario.get("pacotes_por_categoria", {}),
                "pacotes_sem_categoria_v": a_diario.get("pacotes_sem_categoria_v", 0),
                "hora_abs": a_diario["hora_abs"], "ranking_prof": a_diario["ranking_prof"],
                "ranking_prof_total_n": a_diario.get("ranking_prof_total_n", 0),
                "ranking_prof_executor": a_diario.get("ranking_prof_executor", []),
                "ranking_serv": a_diario["ranking_serv"],
                "ranking_produtos": a_diario.get("ranking_produtos", []),
                "ranking_pacotes": a_diario.get("ranking_pacotes", []),
                "upsell_produtos": a_diario.get("upsell_produtos", []),
                "upsell_pacotes": a_diario.get("upsell_pacotes", []),
                "rentabilidade_hora": a_diario["rentabilidade_hora"],
                "meios_pagamento": a_diario["meios_pagamento"],
                "clientes_top": a_diario["clientes_top"],
                "cadeiras_utilizacao": a_diario["cadeiras_utilizacao"],
                "agregacao": a_diario.get("agregacao", {}),
                "densidade_hora": a_diario["densidade_hora"],
            },
        },
    }

    # ==== BALCAO POR PESSOA · as metas nominais da recepcao ====
    # Roda AQUI, e nao num passo separado depois, porque o campo que atribui a
    # venda (IdProfissionalQueRealizouAVenda) so existe na lista `transac` ja
    # mesclada: o cache em disco guarda o ano MENOS o mes corrente, entao um
    # script standalone lendo o cache perde justamente o mes que interessa.
    try:
        from balcao_por_pessoa import apurar as _apurar_balcao
        payload["balcao_vendedor"] = _apurar_balcao(payload, transac)
        _n = len(payload["balcao_vendedor"]["por_janela"].get("mes") or [])
        print(f"[balcao] {_n} vendedores com pacote/produto no mes")
    except Exception as e:
        print(f"[balcao] erro: {e}")

    # ==== INSIGHTS acionaveis por aba ====
    try:
        from insights import gerar_insights
        payload["insights"] = gerar_insights(payload)
        n_total = sum(len(v) for v in payload["insights"].values())
        print(f"[insights] {n_total} recomendacoes geradas nas 5 abas")
    except Exception as e:
        print(f"[insights] erro: {e}")
        payload["insights"] = {}

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    # Limpa status de cota esgotada quando refresh volta a funcionar
    status_path = DATA_UNIT / "quota_status.json"
    if status_path.exists():
        status_path.unlink()
        print("[quota] status esgotada removido (cota voltou a funcionar)")
    print(f"[github_refresh] OK · {OUT_JSON}")
    print(f"  Ano R$ {a_anual['kpis']['caixa']:.2f} · Mês R$ {a_mensal['kpis']['caixa']:.2f} · Sem R$ {a_semanal['kpis']['caixa']:.2f} · Hoje R$ {a_diario['kpis']['caixa']:.2f}")


if __name__ == "__main__":
    try:
        main()
    except QuotaExhaustedError as e:
        # Cota Trinks mensal esgotada. Não sobrescreve dashboard_data.json —
        # preserva os últimos dados válidos. Escreve status pro frontend mostrar
        # banner. Sai com sucesso (não polui GH Actions com falhas repetidas
        # até o reset da cota no dia 1º do mês).
        print(f"\n⚠️  COTA TRINKS ESGOTADA: {e}")
        print("   → Dashboard preservado com últimos dados válidos.")
        print(f"   → Refreshes vão retomar automaticamente quando cota resetar (dia 1º).")
        status_path = DATA_UNIT / "quota_status.json"
        status_path.write_text(json.dumps({
            "cota_esgotada": True,
            "detectado_em": datetime.now(BRT).isoformat(timespec="seconds"),
            "mensagem": "Cota mensal Trinks (10k req) esgotada. Dados congelados. Reset automático no dia 1º do mês.",
            "erro": str(e),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        sys.exit(0)
