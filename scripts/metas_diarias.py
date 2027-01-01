"""Programa a meta diaria do mes inteiro por regressao multipla (Escova e Spa).

Grava em config.json -> unidades.<U>.meta_diaria_por_mes[YYYY-MM], que o
github_refresh.py usa no lugar do rateio automatico de capacidade.

Como escolhe o metodo (decisao Rodrigo 01/12/2026, "melhor acuracia diaria"):
  1. Monta a receita diaria (totalPagar por dataReferencia) de todo o historico
     ate o fim do mes anterior.
  2. Backtest walk-forward nos ultimos 3 meses fechados: para cada mes de teste,
     treina so com o passado e mede o erro da DISTRIBUICAO (previsao escalada ao
     total real): erro diario absoluto + erro semanal, ambos em % do mes.
  3. Candidatos: grade de regressoes (Poisson, linear, log-linear com ridge;
     dia da semana + feriado sempre, mais ate 3 blocos entre faixa do mes,
     janela de salario/vale, dia do mes, vespera de feriado, tendencia; meia-vida
     None/14/28/56; l2 0.1/1/5), a mediana por dia da semana das ultimas 4
     semanas, e a mistura 50/50 da melhor regressao com essa mediana.
  4. Vence a menor soma erro diario + erro semanal. O vencedor e retreinado
     com todo o historico e reparte a meta do mes, fechando no centavo.

Uso:
  python scripts/metas_diarias.py                    # mes corrente (BRT), ambas
  python scripts/metas_diarias.py --se-faltar        # so se o mes ainda nao estiver programado
  python scripts/metas_diarias.py --mes 2027-01 --unidade spa --simular
Precisa dos caches de transacoes em texto puro (cofre aberto) e de numpy.
"""
import argparse, itertools, json, math, sys
from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "data" / "config.json"
CACHE = {"escova": ROOT / "data" / "transacoes_ano_cache.json",
         "spa": ROOT / "data" / "spa" / "transacoes_ano_cache.json"}
BRT = timezone(timedelta(hours=-3))
MIN_TREINO = 25          # dias minimos de historico para treinar
MESES_TESTE = 3


# ------------------------------------------------------------------ dados
def carregar_cfg():
    raw = CONFIG.read_text(encoding="utf-8")
    return raw, json.loads(raw)


def meta_do_mes(ucfg, ym):
    por_mes = ucfg.get("meta_mensal_por_mes") or {}
    v = por_mes.get(ym)
    if isinstance(v, (int, float)):
        return float(v)
    return float(ucfg.get("meta_mensal") or 0)


def receita_diaria(unit):
    v = defaultdict(float)
    for t in json.loads(CACHE[unit].read_text(encoding="utf-8"))["payload"]:
        ref = (t.get("dataReferencia") or t.get("dataHora") or "")[:10]
        if ref:
            v[date.fromisoformat(ref)] += float(t.get("totalPagar") or 0)
    return v


class Calendario:
    def __init__(self, cfg, unit=None):
        # dia em que a loja nao abriu: nao recebe meta nem ensina "venda zero" ao modelo
        self.fechados = {date.fromisoformat(s) for s in ((cfg["unidades"].get(unit) or {}).get("dias_fechados") or [])}
        self.fer = {date.fromisoformat(s) for s in (cfg.get("feriados_6h") or {}).get("datas", [])}
        d = cfg.get("data_inicio_domingo")
        self.dom_ini = date.fromisoformat(d) if d else None
        self._du = {}

    def opera(self, d):
        if d in self.fechados:
            return False
        return not (d.weekday() == 6 and (self.dom_ini is None or d < self.dom_ini)) or d in self.fer

    def dia_util(self, d, n):
        k = (d.year, d.month, n)
        if k not in self._du:
            c, x = 0, date(d.year, d.month, 1)
            while True:
                if x.weekday() < 5 and x not in self.fer:
                    c += 1
                    if c == n:
                        break
                x += timedelta(1)
            self._du[k] = x
        return self._du[k]


# ------------------------------------------------------------------ variaveis
def blocos(cal, ref):
    return {
        "faixa": lambda d: [1.0 if 10 < d.day <= 20 else 0.0, 1.0 if d.day > 20 else 0.0],
        "pagamento": lambda d: [1.0 if 0 <= (d - cal.dia_util(d, 5)).days <= 4 else 0.0,
                                1.0 if 20 <= d.day <= 23 else 0.0],
        "dia_do_mes": lambda d: [(d.day - 15.5) / 15.0],
        "vespera": lambda d: [1.0 if (d + timedelta(1)) in cal.fer else 0.0],
        "tendencia": lambda d: [(d - ref).days / 30.0],
    }


NOMES = {"faixa": "faixa do mes", "pagamento": "janela de salario do 5o dia util +4 e vale 20-23",
         "dia_do_mes": "dia do mes", "vespera": "vespera de feriado", "tendencia": "tendencia"}


def X_de(cal, B, d, extras):
    tipo = 7 if d in cal.fer else d.weekday()
    x = [1.0] + [1.0 if tipo == k else 0.0 for k in range(1, 8)]
    for b in extras:
        x += B[b](d)
    return x


def fit_poisson(X, y, w, l2):
    b = np.zeros(X.shape[1]); b[0] = math.log(max(y.mean(), 1e-3))
    P = l2 * np.diag(np.r_[0, np.ones(X.shape[1] - 1)])
    for _ in range(80):
        mu = np.exp(np.clip(X @ b, -20, 20))
        step = np.linalg.solve((X * (w * mu)[:, None]).T @ X + P, X.T @ (w * (y - mu)) - P @ b)
        b += step
        if np.abs(step).max() < 1e-7:
            break
    return lambda Xn: np.exp(np.clip(Xn @ b, -20, 20))


def fit_ols(X, y, w, l2, log=False):
    yy = np.log1p(y) if log else y
    P = l2 * np.diag(np.r_[0, np.ones(X.shape[1] - 1)])
    b = np.linalg.solve((X * w[:, None]).T @ X + P, X.T @ (w * yy))
    return (lambda Xn: np.expm1(Xn @ b)) if log else (lambda Xn: np.maximum(Xn @ b, 0.0))


MODELOS = {"poisson": fit_poisson,
           "linear": lambda X, y, w, l2: fit_ols(X, y, w, l2),
           "log-linear": lambda X, y, w, l2: fit_ols(X, y, w, l2, log=True)}


def prever_reg(cal, train, alvo, spec):
    modelo, extras, meia, l2 = spec
    ds = sorted(train); ref = max(ds); B = blocos(cal, ref)
    X = np.array([X_de(cal, B, d, extras) for d in ds])
    y = np.array([train[d] for d in ds]) / 1000.0
    w = np.array([0.5 ** ((ref - d).days / meia) if meia else 1.0 for d in ds])
    f = MODELOS[modelo](X, y, w, l2)
    p = f(np.array([X_de(cal, B, d, extras) for d in alvo]))
    return {d: max(float(v), 1e-6) for d, v in zip(alvo, p)}


def prever_mediana(cal, train, alvo):
    ref = max(train); s = defaultdict(list)
    for d, v in train.items():
        if (ref - d).days < 28 and d not in cal.fer:
            s[d.weekday()].append(v)
    a = {k: float(np.median(l)) for k, l in s.items()}
    base = a.get(6, min(a.values()) if a else 1.0)   # feriado opera como domingo
    return {d: max(base if d in cal.fer else a.get(d.weekday(), base), 1e-6) for d in alvo}


def misturar(a, b):
    ta, tb = sum(a.values()), sum(b.values())
    return {d: 0.5 * a[d] / ta + 0.5 * b[d] / tb for d in a}


def erro(pred, real):
    tr = sum(real.values()); tp = sum(pred[d] for d in real)
    p = {d: pred[d] * tr / tp for d in real}
    ed = sum(abs(p[d] - real[d]) for d in real) / tr
    sem = defaultdict(lambda: [0.0, 0.0])
    for d in real:
        k = d.isocalendar()[1]; sem[k][0] += p[d]; sem[k][1] += real[d]
    return ed, sum(abs(a - b) for a, b in sem.values()) / tr


# ------------------------------------------------------------------ programa
def programar(cfg, unit, ym):
    cal = Calendario(cfg, unit)
    ucfg = cfg["unidades"][unit]
    y, m = map(int, ym.split("-"))
    ini_alvo = date(y, m, 1)
    alvo = [date(y, m, d) for d in range(1, monthrange(y, m)[1] + 1)]
    alvo = [d for d in alvo if cal.opera(d)]
    meta = meta_do_mes(ucfg, ym)
    if meta <= 0:
        return None, f"{unit}: sem meta mensal para {ym}"
    if not any(d.year == y for d in cal.fer):
        print(f"[metas] AVISO: nenhum feriado de {y} em feriados_6h.datas — feriados de {ym} serao tratados como dia comum")

    v = receita_diaria(unit)
    com_receita = sorted(d for d, x in v.items() if x > 0 and d < ini_alvo)
    if not com_receita:
        return None, f"{unit}: sem historico antes de {ym}"
    # Mes da inauguracao fica fora: semana de abertura nao e padrao de mes cheio.
    ini = com_receita[0]
    if ini.day > 1:
        ini = date(ini.year + (ini.month == 12), ini.month % 12 + 1, 1)
    fim = min(ini_alvo, datetime.now(BRT).date())   # so dia ja fechado
    dias, d = {}, ini
    while d < fim:
        if cal.opera(d):
            dias[d] = v.get(d, 0.0)
        d += timedelta(1)
    if len(dias) < MIN_TREINO:
        return None, f"{unit}: so {len(dias)} dias de historico (minimo {MIN_TREINO})"

    def mes(ym_):
        return {d: x for d, x in dias.items() if (d.year, d.month) == ym_}
    meses = sorted({(d.year, d.month) for d in dias
                    if date(d.year, d.month, monthrange(d.year, d.month)[1]) < fim})   # so mes completo
    testes = [ym_ for ym_ in meses
              if sum(1 for d in dias if (d.year, d.month) < ym_) >= MIN_TREINO][-MESES_TESTE:]

    def backtest(fn):
        es = []
        for ym_ in testes:
            tr = {d: x for d, x in dias.items() if (d.year, d.month) < ym_}
            al = mes(ym_)
            es.append(erro(fn(tr, list(al)), al))
        return float(np.mean([e[0] for e in es])), float(np.mean([e[1] for e in es]))

    candidatos = []
    if testes:
        extras_opts = [c for r in range(4) for c in itertools.combinations(NOMES, r)]
        regs = []
        for spec in itertools.product(MODELOS, extras_opts, (None, 14, 28, 56), (0.1, 1.0, 5.0)):
            try:
                ed, es_ = backtest(lambda tr, al, s=spec: prever_reg(cal, tr, al, s))
            except np.linalg.LinAlgError:
                continue
            regs.append((ed + es_, ed, es_, spec))
        regs.sort(key=lambda r: r[0])
        best = regs[0][3]
        candidatos.append((*regs[0][:3], "regressao", best))
        ed, es_ = backtest(lambda tr, al: prever_mediana(cal, tr, al))
        candidatos.append((ed + es_, ed, es_, "mediana", None))
        ed, es_ = backtest(lambda tr, al: misturar(prever_reg(cal, tr, al, best), prever_mediana(cal, tr, al)))
        candidatos.append((ed + es_, ed, es_, "mistura", best))
        candidatos.sort(key=lambda c: c[0])
        _, ed, es_, tipo, spec = candidatos[0]
    else:   # sem mes fechado para testar: so a regressao mais simples
        tipo, spec, ed, es_ = "regressao", ("log-linear", (), 28, 1.0), None, None

    if tipo == "mediana":
        pred = prever_mediana(cal, dias, alvo)
    elif tipo == "mistura":
        pred = misturar(prever_reg(cal, dias, alvo, spec), prever_mediana(cal, dias, alvo))
    else:
        pred = prever_reg(cal, dias, alvo, spec)
    t = sum(pred.values())
    valores = [round(meta * pred[d] / t, 2) for d in alvo]
    valores[-1] = round(meta - sum(valores[:-1]), 2)

    fmt = lambda a: f"{a[1]:02d}/{a[0] % 100:02d}"
    ult = max(dias)
    periodo = f"{ini:%d/%m/%y} a {ult:%d/%m/%y}"
    if spec:
        modelo, extras, meia, l2 = spec
        desc_reg = (f"regressao multipla {modelo} (dia da semana, feriado"
                    + "".join(", " + NOMES[e] for e in extras)
                    + f"; meia-vida {meia or 'sem'}{' dias' if meia else ''}; ridge {l2})")
    nome = {"regressao": desc_reg if spec else "", "mediana": "mediana por dia da semana das ultimas 4 semanas",
            "mistura": f"50% {desc_reg if spec else ''} + 50% mediana por dia da semana das ultimas 4 semanas"}[tipo]
    hoje = datetime.now(BRT).strftime("%d/%m/%Y")
    fonte = f"automatico {hoje} (scripts/metas_diarias.py) · {nome}; historico {periodo}"
    if ed is not None:
        fonte += (f"; backtest {', '.join(fmt(t_) for t_ in testes)}: erro diario {ed*100:.1f}%"
                  f", semanal {es_*100:.1f}% do mes")
        outros = [f"{c[3]} {c[1]*100:.1f}%/{c[2]*100:.1f}%" for c in candidatos[1:]]
        fonte += " (outros: " + ", ".join(outros) + ")"
    else:
        fonte += "; sem mes fechado para backtest"
    bloco = {"_fonte": fonte}
    bloco.update({d.isoformat(): x for d, x in zip(alvo, valores)})
    return bloco, fonte


def gravar(raw, cfg, novos):
    """Troca so o bloco meta_diaria_por_mes de cada unidade, preservando o resto do arquivo."""
    dec = json.JSONDecoder()
    for unit, (ym, bloco) in novos.items():
        ucfg = cfg["unidades"][unit]
        atual = ucfg.get("meta_diaria_por_mes")
        if atual is None:
            raise SystemExit(f"{unit}: config sem meta_diaria_por_mes — crie a chave antes")
        novo = dict(atual); novo[ym] = bloco
        pos, achou = 0, False
        while True:
            i = raw.find('"meta_diaria_por_mes"', pos)
            if i < 0:
                break
            j = raw.index("{", i)
            obj, fim = dec.raw_decode(raw, j)
            if obj == atual:
                linha = raw.rfind("\n", 0, i) + 1
                ind = " " * (i - linha)
                txt = json.dumps(novo, ensure_ascii=False, indent=2).replace("\n", "\n" + ind)
                raw = raw[:j] + txt + raw[fim:]
                ucfg["meta_diaria_por_mes"] = novo
                achou = True
                break
            pos = fim
        if not achou:
            raise SystemExit(f"{unit}: nao achei o bloco meta_diaria_por_mes no texto do config")
    json.loads(raw)   # garante JSON valido antes de escrever
    CONFIG.write_text(raw, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mes", default=datetime.now(BRT).strftime("%Y-%m"))
    ap.add_argument("--unidade", choices=["escova", "spa", "todas"], default="todas")
    ap.add_argument("--se-faltar", action="store_true", help="pula unidade cujo mes ja esta programado")
    ap.add_argument("--simular", action="store_true", help="mostra, nao grava")
    a = ap.parse_args()
    raw, cfg = carregar_cfg()
    units = ["escova", "spa"] if a.unidade == "todas" else [a.unidade]
    novos = {}
    for u in units:
        ucfg = cfg["unidades"].get(u) or {}
        if a.se_faltar and a.mes in (ucfg.get("meta_diaria_por_mes") or {}):
            print(f"[metas] {u} {a.mes}: ja programado, nada a fazer")
            continue
        if not CACHE[u].exists():
            print(f"[metas] {u}: {CACHE[u].name} ausente (cofre fechado?) — pulei")
            continue
        bloco, msg = programar(cfg, u, a.mes)
        if bloco is None:
            print(f"[metas] {msg} — o refresh segue no rateio automatico")
            continue
        vals = [v for k, v in bloco.items() if not k.startswith("_")]
        print(f"[metas] {u} {a.mes}: {len(vals)} dias, soma R$ {sum(vals):,.2f}, "
              f"min {min(vals):,.2f}, max {max(vals):,.2f}\n        {msg}")
        novos[u] = (a.mes, bloco)
    if novos and not a.simular:
        gravar(raw, cfg, novos)
        print(f"[metas] gravado em {CONFIG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
