# -*- coding: utf-8 -*-
"""Leva os dados frescos do Trinks e da Stone para a DRE e o Fluxo de Caixa do Excel.

Por que existe: pedido do Rodrigo em 30/09/2026 - "sinto falta de trazer os dados
frescos atualizados do painel para nossa DRE e fluxo de caixa". Antes disso a
receita do mes em curso e o saldo da Stone eram digitados a mao a cada conversa,
e por isso envelheciam: o painel mostrava projecao onde ja havia numero real.

O que faz, todo dia, na rotina do agente:

1. MES EM CURSO (nao e competencia fechada)
   - DRE, bloco "MES EM CURSO": receita apurada do Trinks por loja, com a data
     das fontes.
   - Fluxo, bloco "DADOS FRESCOS": a mesma receita na coluna do mes, mais a
     projecao de fechamento pelo ritmo dos dias corridos, o que a Stone liquidou
     no mes e o saldo da Stone (conta + Reserva).

1b. MES CORRENTE NA DRE = REAL (pedido do Rodrigo em 30/09/2026: "no mes
   corrente o realizado de fato de receitas e despesas, e nos proximos meses a
   projecao")
   - a coluna do mes corrente no P&L 2026 recebe a receita real do Trinks e as
     despesas por competencia estimada: caixa do razao da Conta_XP no mes + os
     ajustes (linhas azuis) do bloco "COMPETENCIA DO MES EM CURSO", rateados
     por m2; comissao, royalty, CMV e Simples por regra das Premissas.
   - a grade da DRE do mes corrente CONTINUA NA PROJECAO ate o mes fechar
     (Rodrigo 02/10/2026: com 2 dias de mes, o real puro zerava outubro e
     distorcia o ano 1 e o caixa). So a receita muda: passa a ser o maior entre
     a projecao (meta do mes x curva do Pack) e o real ja apurado no P&L.
   - quando o mes fecha (bloco 2), a receita da grade passa a ler o P&L (real) e
     os custos do P&L passam a ler a grade, com o mes cheio.

2. FECHAMENTO DE MES (so depois que o mes termina)
   - grava a receita real do mes no P&L 2026 (linhas de Receita bruta das duas
     lojas), aponta a DRE do mes para o P&L e marca o status como
     "REAL (receita)" - os custos continuam vindo das premissas ate o extrato da
     conta XP ser carregado no razao, que e passo manual.
   - de jan/27 em diante nao ha P&L: a venda real entra direto na grade, no lugar
     da formula de projecao (Rodrigo, 22/12/2026). Custos seguem nas formulas.
   - de out/26 em diante, grava no Fluxo o que a Stone das DUAS lojas recebeu no
     mes, quando os dois extratos cobrem o mes inteiro sem furo no saldo.

3. CONFERENCIA
   - nos meses ja marcados como reais, compara o que esta no painel com o que as
     fontes dizem hoje e AVISA a divergencia. Nao reescreve: competencia fechada
     de mes auditado so muda por decisao do Rodrigo.

Regras herdadas do stone_reserva_excel.py (mesmo padrao de escrita):
- Nunca grava com a planilha aberta (arquivo de trava ~$). Fica para a proxima.
- Desliga o AutoSave do OneDrive ao abrir: erro no meio nao deixa meia gravacao.
- Grava pelo Excel (COM), nunca pelo openpyxl: salvar pelo openpyxl apaga o valor
  calculado de TODAS as formulas, e o gerar_financeiro.py le esses valores.
- Acha as linhas pelo rotulo, nunca pelo endereco, e confere o rotulo antes de
  escrever: os blocos andam quando o razao cresce.
- Nao abre o Excel quando nao ha novidade.

Fontes e o que cada uma vale:
- Stone: data/stone_extrato.csv (Escova) + data/spa/stone_extrato.csv (Spa).
- Receita: data[/spa]/transacoes_ano_cache.json (transacoes do ano, vale ate a
  data em que o cache foi gerado) + historico.dias do dashboard_data.json
  (fechamento de cada dia, para os dias depois do cache). A receita de um mes
  NUNCA sai do extrato da conta XP - isso e regra do projeto.
- Stone: data/stone_extrato.csv. "Liquidado no mes" e a soma dos creditos do
  extrato no mes (reproduz jul/26 R$ 5.096,09 e ago/26 R$ 21.178,67, que estao
  no painel). O saldo aplicado na Reserva vem do stone_processor, o mesmo numero
  que o stone_reserva_excel.py grava na Conta_XP.

Uso:
    python scripts/atualiza_painel.py              # grava so se houver novidade
    python scripts/atualiza_painel.py --simular    # mostra o que faria, sem gravar
    python scripts/atualiza_painel.py --forcar     # regrava mesmo sem novidade

Saida em ASCII de proposito: na tarefa agendada a saida passa pela codepage do
console e acento vira lixo no _execucoes.log.
"""
import calendar
import collections
import contextlib
import csv
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

RAIZ = Path(__file__).resolve().parents[1]
# FAST_PAINEL existe para testar em copia fora do OneDrive antes de tocar no original.
PAINEL = Path(os.environ.get("FAST_PAINEL")
              or r"C:\Users\rods_\OneDrive\Franquia - FAST\Claude\Painel_Gestao_Financeira_SIIBELLO.xlsx")

UNIDADES = [("escova", RAIZ / "data"), ("spa", RAIZ / "data" / "spa")]
MESES_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
TOL = 0.01
# Tolerancia do aviso de DIVERGENCIA em mes ja fechado (30/11/2026, pedido do
# Rodrigo). "Fontes hoje" nao e um numero fixo: os dias dentro da janela do
# historico (~58 dias) valem pelo fechamento do dia, os mais velhos pela lista
# de transacoes, e as duas diferem em poucos reais por dia (03/10: R$ 4.925 x
# R$ 4.921). Quando um dia sai da janela, o total do mes "muda" sozinho: em
# 30/11 out/26 Escova foi de R$ 60.476 para R$ 60.465 sem venda nenhuma mudar.
# Com tolerancia de R$ 1 o aviso disparava toda noite por isso (ago/26, -R$ 24)
# e ensinava a ignorar a linha. Abaixo de R$ 50 nao e divergencia, e metodo.
TOL_FECHADO = 50.0

PS_GRAVAR = r"""
$ErrorActionPreference = 'Stop'
$ops = [IO.File]::ReadAllText($env:FAST_OPS, [Text.Encoding]::UTF8) | ConvertFrom-Json
$xl = New-Object -ComObject Excel.Application
$xl.Visible = $false; $xl.DisplayAlerts = $false; $xl.AskToUpdateLinks = $false
try {
  $wb = $xl.Workbooks.Open($env:FAST_XLSX, 0, $false)
  # A planilha esta no OneDrive: sem desligar o AutoSave, cada celula escrita vai
  # para o disco na hora e um erro no meio deixa gravacao pela metade.
  try { $wb.AutoSaveOn = $false } catch { }
  foreach ($op in $ops) {
    $ws = $wb.Worksheets.Item([string]$op.aba)
    $cel = $ws.Cells.Item([int]$op.linha, [int]$op.coluna)
    if ([string]$op.guarda -ne '') {
      $rot = [string]$ws.Cells.Item([int]$op.linha, 1).Text
      if ($rot -notlike ('*' + [string]$op.guarda + '*')) {
        throw ('linha ' + $op.linha + ' da ' + $op.aba + ' nao e "' + $op.guarda + '": ' + $rot)
      }
    }
    switch ([string]$op.tipo) {
      'num' { $cel.Value2 = [double]::Parse([string]$op.valor, [Globalization.CultureInfo]::InvariantCulture) }
      'txt' { $cel.Value2 = [string]$op.valor }
      'f'   { $cel.Formula = [string]$op.valor }
      default { throw ('tipo desconhecido: ' + $op.tipo) }
    }
  }
  $xl.CalculateFullRebuild()
  # "pronto" no Excel e xlDone (-4135), nao 0. Compara pelo nome e desiste em 2 min.
  $n = 0
  while ([string]$xl.CalculationState -ne 'xlDone' -and $n -lt 240) { Start-Sleep -Milliseconds 500; $n++ }
  # formula circular sai com valor errado sem dar erro: melhor nao salvar
  foreach ($w in $wb.Worksheets) {
    if ($w.CircularReference) { throw ('referencia circular em ' + $w.Name + ' ' + $w.CircularReference.Address()) }
  }
  $wb.Save(); $wb.Close($false)
  Write-Output 'GRAVADO'
} catch {
  Write-Output ('ERRO: ' + $_.Exception.Message)
  exit 1
} finally {
  $xl.Quit()
  [Runtime.InteropServices.Marshal]::ReleaseComObject($xl) | Out-Null
}
"""


# ----------------------------------------------------------------- fontes
def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def receita_trinks(base: Path) -> dict:
    """Receita apurada por dia, somada por mes, das duas fontes do Trinks.

    Dia a dia, vale o fechamento do dia (historico.dias) - o agente fecha o dia
    inteiro, depois que a loja fechou. Nos dias que o historico nao tem (ele so
    comeca em ago/26), vale o cache de transacoes do ano.

    Nao da para simplesmente cortar pela data do cache: ele e gerado no meio da
    noite e perde as vendas do proprio dia feitas depois da geracao - foi assim
    que a receita de 27/09 ficou R$ 294,00 curta no primeiro teste.
    """
    dias = {}

    cache = base / "transacoes_ano_cache.json"
    cache_ate = None
    if cache.exists():
        c = json.loads(cache.read_text(encoding="utf-8"))
        cache_ate = str(c.get("gerado_em") or "")[:10] or None
        for t in c.get("payload") or []:
            dia = str(t.get("dataHora") or t.get("dataReferencia") or "")[:10]
            if dia and (not cache_ate or dia <= cache_ate):
                dias[dia] = round(dias.get(dia, 0.0) + _num(t.get("totalPagar")), 2)

    dash = base / "dashboard_data.json"
    do_dia, proj = 0, None
    if dash.exists():
        d = json.loads(dash.read_text(encoding="utf-8"))
        # projecao do mes, a mesma que o painel mostra: {"2026-12": valor}
        pr = (((d.get("abas") or {}).get("mensal") or {}).get("meta") or {}).get("projecao")
        proj = {str(d.get("hoje"))[:7]: _num(pr)} if pr else None
        for dia, reg in (((d.get("historico") or {}).get("dias")) or {}).items():
            kp = reg.get("kpis") if isinstance(reg, dict) else None
            if isinstance(kp, dict):
                dias[dia] = round(_num(kp.get("faturamento_apurado")), 2)
                do_dia += 1

    meses = collections.Counter()
    for dia, v in dias.items():
        meses[dia[:7]] += v

    return {
        "meses": {m: round(v, 2) for m, v in meses.items() if round(v, 2)},
        "dias": dias,
        "projecao": proj or {},
        "ate": max(dias) if dias else None,
        "dias_do_fechamento": do_dia,
        "cache_ate": cache_ate,
    }


def _pv(s):
    s = (s or "").replace("R$", "").replace(".", "").replace(",", ".").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def stone() -> dict | None:
    """Creditos por mes + saldo da Stone (conta + Reserva), somando as duas lojas (22/12/2026).

    Sem o extrato de uma delas nao ha total: devolve None."""
    lojas = [_stone_loja(base / "stone_extrato.csv") for _, base in UNIDADES]
    if not all(lojas):
        return None
    creditos = collections.Counter()
    for x in lojas:
        creditos.update(x["creditos"])
    return {"ate": min(x["ate"] for x in lojas),
            "por_loja": [(nome, x["ate"]) for (nome, _), x in zip(UNIDADES, lojas)],
            "creditos": {m: round(v, 2) for m, v in creditos.items()},
            **{k: round(sum(x[k] for x in lojas), 2) for k in ("saldo_conta", "reserva", "saldo_total")}}


def _stone_loja(caminho: Path) -> dict | None:
    if not caminho.exists():
        return None
    sys.path.insert(0, str(RAIZ / "scripts"))
    import stone_processor
    with caminho.open(encoding="utf-8") as fh:
        recs = list(csv.DictReader(fh))

    creditos = collections.Counter()
    ordem = []
    for r in recs:
        try:
            dt = datetime.datetime.strptime(r["Data"], "%d/%m/%Y %H:%M")
        except (KeyError, ValueError):
            continue
        ordem.append((dt, r))
        # Resgate da Reserva para a conta Stone ("Transacao" sem origem) e dinheiro
        # da propria empresa trocando de conta, nao receita: em 04/09/2026 os
        # R$ 28.965,12 resgatados entravam como credito e set/26 aparecia com
        # R$ 68.250,57 liquidados em vez de R$ 39.285,45 (achado em 02/10).
        interno = (r.get("Tipo") == "Transa\u00e7\u00e3o"
                   and (r.get("Origem") or "Desconhecido") == "Desconhecido"
                   ) or stone_processor.INTERNO.search(stone_processor._sem_acento(r.get("Origem")))
        if (r.get("Movimenta\u00e7\u00e3o") or "").startswith("Cr") and not interno:
            creditos[dt.strftime("%Y-%m")] += _pv(r.get("Valor"))
    if not ordem:
        return None
    # desempate pelos segundos: a Stone credita e varre para a Reserva no mesmo
    # minuto, e pela data sozinha o "ultimo saldo" podia ser o de antes da
    # varredura (R$ 52,66 contados em dobro em 30/09/2026)
    ordem.sort(key=lambda x: (x[0], x[1].get("Horário") or ""))
    saldo_conta = _pv(ordem[-1][1].get("Saldo depois"))

    # O saldo aplicado sai do stone_processor: e o mesmo numero que o
    # stone_reserva_excel.py grava na Conta_XP, para os dois nao brigarem.
    with contextlib.redirect_stdout(io.StringIO()):
        res = stone_processor.processar_stone_csv(caminho, [])
    reserva = round(_num((res or {}).get("aplicacao_reserva", {}).get("saldo_aplicado")), 2)

    return {
        "ate": ordem[-1][0].date(),
        "creditos": {m: round(v, 2) for m, v in creditos.items()},
        "saldo_conta": round(saldo_conta, 2),
        "reserva": reserva,
        "saldo_total": round(saldo_conta + reserva, 2),
    }


def recebido_stone(ym, bases=None) -> float | str:
    """Quanto as contas Stone das duas lojas receberam no mes, ou o motivo de nao dar para saber.

    Fora: resgate da Reserva e dinheiro da propria empresa ou da Stone (nao e cliente pagando).
    Mes completo = o saldo de cada linha emenda no da seguinte ate passar do fim do mes.
    """
    sys.path.insert(0, str(RAIZ / "scripts"))
    from stone_processor import INTERNO, _sem_acento
    total = 0.0
    for nome, base in bases or UNIDADES:
        try:
            with (base / "stone_extrato.csv").open(encoding="utf-8") as fh:
                linhas = [(datetime.datetime.strptime(r["Data"], "%d/%m/%Y %H:%M"),
                           {**r, **{k: float(r[k].replace("R$", "").replace(".", "").replace(",", "."))
                                    for k in ("Valor", "Saldo antes", "Saldo depois")},
                            "Tipo": r["Tipo"].strip(), "Movimenta\u00e7\u00e3o": r["Movimenta\u00e7\u00e3o"].strip()})
                          for r in csv.DictReader(fh)]
        except (OSError, KeyError, ValueError, TypeError, AttributeError) as e:
            return f"nao li o extrato da Stone da {nome} ({type(e).__name__})"
        linhas = sorted(reversed(linhas), key=lambda x: (x[0], x[1].get("Hor\u00e1rio") or ""))
        if not linhas or f"{linhas[-1][0]:%Y-%m}" <= ym:
            return f"o extrato da Stone da {nome} vai ate {linhas[-1][0]:%d/%m}" if linhas else f"extrato da {nome} vazio"
        if f"{linhas[0][0]:%Y-%m}" >= ym:
            return f"o extrato da Stone da {nome} so comeca em {linhas[0][0]:%d/%m}"
        for (d0, r0), (d1, r1) in zip(linhas, linhas[1:]):
            if f"{d0:%Y-%m}" <= ym <= f"{d1:%Y-%m}" and abs(r0["Saldo depois"] - r1["Saldo antes"]) > TOL:
                return f"faltam lancamentos no extrato da Stone da {nome} entre {d0:%d/%m} e {d1:%d/%m}"
        for d, r in linhas:
            origem = r.get("Origem") or "Desconhecido"
            resgate = r["Tipo"] == "Transa\u00e7\u00e3o" and origem == "Desconhecido"
            if (f"{d:%Y-%m}" == ym and r["Movimenta\u00e7\u00e3o"].startswith("Cr")
                    and not resgate and not INTERNO.search(_sem_acento(origem))):
                total += r["Valor"]
    return round(total, 2)


def agenda_cartao(hoje) -> dict | str:
    """Credito no cartao das duas lojas pela conexao com a Stone (stone_api.py).

    por_mes: quanto do credito ja vendido cai em cada mes, sem a taxa.
    curva: de cada R$ 1 vendido no credito, quanto entra 0, 1, 2... meses depois.
    Sem dado utilizavel, devolve o motivo em texto.
    """
    lojas = []
    for nome, base in UNIDADES:
        try:
            d = json.loads((base / "stone_cartao.json").read_text(encoding="utf-8"))
            lojas.append((datetime.date.fromisoformat(d["ate"]), d["credito_por_mes"], d["curva_credito"]))
        except (OSError, ValueError, KeyError, TypeError) as e:
            return f"{nome}: nao li a agenda ({type(e).__name__})"
    ate = min(x[0] for x in lojas)
    bruto = sum(x[2]["bruto"] for x in lojas)
    if (hoje - ate).days > 4:
        return f"agenda parada em {ate:%d/%m}"
    if (ate.year, ate.month) != (hoje.year, hoje.month):
        return f"agenda ainda vai ate {ate:%d/%m}, mes anterior"  # a venda dos dias entre os dois sumiria
    if not bruto:
        return "sem venda no credito nos ultimos 60 dias"
    por_mes = collections.Counter()
    for _, m, _c in lojas:
        por_mes.update(m)
    curva = [sum(v) / bruto for v in zip(*(x[2]["liq"] for x in lojas))]
    return {"ate": ate, "por_mes": por_mes, "curva": curva}


# ----------------------------------------------------------------- planilha
def _ym(v):
    """Aceita o cabecalho como data (DRE) ou como texto mmm/aa (P&L e Fluxo)."""
    if isinstance(v, datetime.datetime):
        return v.strftime("%Y-%m")
    m = re.match(r"^([a-z]{3})/(\d{2})$", str(v or "").strip().lower())
    if m and m.group(1) in MESES_PT:
        return f"20{m.group(2)}-{MESES_PT.index(m.group(1)) + 1:02d}"
    return None


def _colunas(ws, linha) -> dict:
    fora = {}
    for c in range(2, ws.max_column + 1):
        ym = _ym(ws.cell(linha, c).value)
        if ym:
            fora[ym] = c
    return fora


def _linha(ws, fragmento, inicio=1, fim=None) -> int:
    alvo = fragmento.lower()
    achadas = [r for r in range(inicio, (fim or ws.max_row) + 1)
               if alvo in str(ws.cell(r, 1).value or "").lower()]
    if len(achadas) != 1:
        raise SystemExit(f"ERRO: esperava 1 linha com '{fragmento}' na {ws.title}, achei {achadas}")
    return achadas[0]


def mapa_painel() -> dict:
    """Endereco de tudo que o script le e escreve, sempre achado pelo rotulo."""
    # dois carregamentos: um com o valor calculado (numeros) e outro com a
    # formula escrita (para nao reescrever formula e rotulo que ja estao certos).
    wb = openpyxl.load_workbook(PAINEL, data_only=True)
    wbf = openpyxl.load_workbook(PAINEL)
    d, fx = wb["DRE"], wb["Fluxo_Caixa"]
    df, fxf = wbf["DRE"], wbf["Fluxo_Caixa"]

    curso = _linha(d, "M\u00caS EM CURSO")
    pl = _linha(d, "P&L OPERACIONAL 2026")
    esc = _linha(d, "FAST ESCOVA", inicio=pl)
    spa = _linha(d, "FAST SPA", inicio=pl)
    frescos = _linha(fx, "DADOS FRESCOS")
    st_dre = _linha(d, "Status do m\u00eas")
    st_fx = _linha(fx, "Status do m\u00eas")

    dre = {
        "grid_status": st_dre,
        "curso_barra": curso,
        "curso_fonte": _linha(d, "Fonte e data dos dados", inicio=curso),
        "curso_escova": _linha(d, "apurada no m\u00eas \u2014 Escova", inicio=curso),
        "curso_spa": _linha(d, "apurada no m\u00eas \u2014 Spa", inicio=curso),
        "curso_cons": _linha(d, "apurada no m\u00eas \u2014 consolidado", inicio=curso),
        "pl_status": pl + 2,
        "pl_escova": _linha(d, "(+) Receita bruta", inicio=esc, fim=esc + 4),
        "pl_spa": _linha(d, "(+) Receita bruta", inicio=spa, fim=spa + 4),
    }
    dre["grid_cols"] = _colunas(d, st_dre + 1)
    dre["pl_cols"] = _colunas(d, pl + 3)
    # as duas primeiras "Receita bruta" da aba sao as da DRE consolidada (Escova e Spa)
    dre["grid_receita"] = [r for r in range(1, st_dre + 60)
                           if str(d.cell(r, 1).value or "").startswith("(+) Receita bruta")][:2]

    flx = {
        "status": st_fx,
        "recebida": _linha(fx, "(+) Receita recebida"),
        "fr_barra": frescos,
        "fr_escova": _linha(fx, "apurada no m\u00eas \u2014 Escova", inicio=frescos),
        "fr_spa": _linha(fx, "apurada no m\u00eas \u2014 Spa", inicio=frescos),
        "fr_cons": _linha(fx, "apurada no m\u00eas \u2014 consolidado", inicio=frescos),
        "fr_ritmo": _linha(fx, "pelo ritmo", inicio=frescos),
        "fr_liquidado": _linha(fx, "Liquidado pela Stone", inicio=frescos),
        "fr_saldo": _linha(fx, "Saldo da Stone", inicio=frescos),
    }
    flx["cols"] = _colunas(fx, st_fx + 1)
    bloco = [r for r in range(frescos, fx.max_row + 1) if "CR\u00c9DITO NO CART\u00c3O" in str(fx.cell(r, 1).value or "")]
    if bloco:
        flx["cc_agenda"] = _linha(fx, "Cr\u00e9dito j\u00e1 vendido", inicio=bloco[0])
        flx["cc_base"] = _linha(fx, "Receita do m\u00eas ainda a vender", inicio=bloco[0])
        flx["cc_curva"] = _linha(fx, "Parte do cr\u00e9dito que cai", inicio=bloco[0])

    valores = {
        "curso": {k: d.cell(v, 2).value for k, v in dre.items() if k.startswith("curso")},
        "curso_nota": {k: d.cell(v, 3).value for k, v in dre.items() if k.startswith("curso")},
        "curso_barra_txt": df.cell(dre["curso_barra"], 1).value,
        "fr_cons_f": {ym: fxf.cell(flx["fr_cons"], c).value for ym, c in flx["cols"].items()},
        "pl_escova": {ym: d.cell(dre["pl_escova"], c).value for ym, c in dre["pl_cols"].items()},
        "pl_spa": {ym: d.cell(dre["pl_spa"], c).value for ym, c in dre["pl_cols"].items()},
        "pl_status": {ym: d.cell(dre["pl_status"], c).value for ym, c in dre["pl_cols"].items()},
        "fluxo_recebida": {ym: fx.cell(flx["recebida"], c).value for ym, c in flx["cols"].items()},
        "cc_formula": lambda k, c: fxf.cell(flx[k], c).value,
        "fluxo_status": {ym: fx.cell(flx["status"], c).value for ym, c in flx["cols"].items()},
        "frescos": {k: {ym: fx.cell(v, c).value for ym, c in flx["cols"].items()}
                    for k, v in flx.items() if k.startswith("fr_")},
    }
    # 1b. mes corrente real: linhas da grade (Escova e Spa), do P&L e do bloco
    # de competencia, todas achadas pelo rotulo dentro do proprio bloco.
    comp = _linha(d, "COMPETÊNCIA DO MÊS CORRENTE")
    blk = {k: _linha(d, frag, inicio=comp, fim=comp + 16) for k, frag in (
        ("alu", "Aluguel + IPTU — caixa"), ("alu_aj", "Aluguel + IPTU — ajuste"),
        ("out", "seguro e consumo — caixa"), ("out_aj", "Sistemas, utilidades e outros — ajuste"),
        ("pes", "encargos e rescisão (Escova) — caixa"), ("pes_aj", "Pessoal CLT — ajuste"),
        ("ger", "Gerente única — competência"), ("bb", "Beleza Boost — caixa"),
        ("bb_aj", "Beleza Boost Escova — ajuste"), ("bb_spa", "Beleza Boost Spa — competência"),
        ("mid", "impressos — caixa"), ("mid_aj", "Mídia — ajuste"))}
    g_esc = _linha(d, "FAST ESCOVA — DRE mensal")
    g_spa = _linha(d, "FAST SPA — DRE mensal")
    linhas_dre = ("Simples", "Comiss", "Royalty", "CMV", "Marketing local", "Aluguel",
                  "Sistemas", "Pessoal", "Beleza Boost", "Mídia")
    corrente = {
        "blk": blk,
        "grid": {u: {k: _linha(d, k, inicio=ini, fim=ini + 15) for k in linhas_dre}
                 for u, ini in (("escova", g_esc), ("spa", g_spa))},
        "pl": {u: {k: _linha(d, k, inicio=ini, fim=ini + 14) for k in linhas_dre}
               for u, ini in (("escova", esc), ("spa", spa))},
        "formula": lambda linha, col: df.cell(linha, col).value,
    }
    return {"dre": dre, "fluxo": flx, "valores": valores, "corrente": corrente}


def formulas_mes_corrente(c, blk, pl_rec, g=None, grid_rec=None, dias=None):
    """Despesas do mes corrente no P&L: competencia estimada (ver bloco 1b).

    Regra do Rodrigo (02/12/2026) para o mes em curso ("DRE ate hoje"):
      - variaveis proporcionais ao faturado: Simples, comissao e royalty pelo %;
        CMV = CMV do mes na projecao x (faturado / receita projetada);
      - fixos (aluguel, sistemas, pessoal, Beleza Boost, midia) = valor do mes
        na projecao rateado por dia: x dias com dado / dias do mes.
    Assim o resultado parcial anda linear, sem o royalty minimo e o CMV cheios
    no dia 1. Sem grade/dias, cai na regra antiga (caixa do mes)."""
    b = {k: f"{c}{v}" for k, v in blk.items()}
    P = "Premissas!$B$"
    out = {}
    for u, rec, rat, com, cmv in (("escova", pl_rec["escova"], "82", "90", "91"),
                                  ("spa", pl_rec["spa"], "83", "101", "102")):
        r = f"{c}{rec}"
        out[u] = {
            "Simples": f"=-{r}*{P}78",
            "Comiss": f"=-{r}*{P}{com}",
            "Royalty": f"=IF({r}>0,-MAX({P}80,{r}*{P}79),0)",
            "CMV": f"=-{r}*{P}{cmv}",
            "Marketing local": "=0",
            "Aluguel": f"=-({b['alu']}+{b['alu_aj']})*{P}{rat}",
            "Sistemas": f"=-({b['out']}+{b['out_aj']})*{P}{rat}",
            "Mídia": f"=-({b['mid']}+{b['mid_aj']})*{P}{rat}",
        }
    # Desde 02/12/2026 (Rodrigo): CMV = estoque comprado amortizado em 12 meses,
    # pelas colunas P:T da aba "Contagem de estoque" (início, fim, parcela e
    # parte de cada loja). Nada de % da receita nem de compra do mês.
    E = "'Contagem de estoque'!"

    def _cmv(parte):
        return (f"=-SUMPRODUCT(({E}$P$18:$P$200<={c}$4)*({E}$Q$18:$Q$200>={c}$4)"
                f"*{E}$R$18:$R$200*{E}${parte}$18:${parte}$200)")
    out["escova"]["CMV"] = _cmv("S")
    out["spa"]["CMV"] = _cmv("T")
    out["escova"]["Pessoal"] = f"=-({b['ger']}*{P}82+{b['pes']}+{b['pes_aj']})"
    out["escova"]["Beleza Boost"] = f"=-({b['bb']}+{b['bb_aj']})"
    # royalty do Spa so a partir do mes de inicio da cobranca (Premissas B120)
    r_spa = f"{c}{pl_rec['spa']}"
    out["spa"]["Royalty"] = f"=IF({c}$4<{P}120,0,IF({r_spa}>0,-MAX({P}80,{r_spa}*{P}79),0))"
    out["spa"]["Pessoal"] = f"=-{b['ger']}*{P}83"
    out["spa"]["Beleza Boost"] = f"=-{b['bb_spa']}"
    if g and grid_rec and dias:
        # offsets na grade a partir da linha "(+) Receita bruta" de cada loja
        OFF = {"CMV": 6, "Aluguel": 9, "Sistemas": 10, "Pessoal": 11, "Beleza Boost": 12, "Mídia": 13}
        for u, gr in zip(("escova", "spa"), grid_rec):
            r = f"{c}{pl_rec[u]}"
            out[u]["Royalty"] = (f"=-{r}*{P}79" if u == "escova"
                                 else f"=IF({c}$4<{P}120,0,-{r}*{P}79)")
            out[u]["CMV"] = f"=IFERROR(DRE!{g}{gr + OFF['CMV']}*{r}/DRE!{g}{gr},0)"
            for k in ("Aluguel", "Sistemas", "Pessoal", "Beleza Boost", "Mídia"):
                out[u][k] = f"=DRE!{g}{gr + OFF[k]}*{int(dias)}/DAY(EOMONTH({c}$4,0))"
    return out


def _fmt(v):
    return f"R$ {v:,.2f}".replace(",", "@").replace(".", ",").replace("@", ".")


def _mes_pt(ym):
    a, m = ym.split("-")
    return f"{MESES_PT[int(m) - 1]}/{a[2:]}"


def _fechar_na_grade(ym, rec, dre, celula, op, avisos):
    """Mes fechado sem coluna no P&L (jan/27 em diante): venda real direto na grade.

    Autorizado pelo Rodrigo em 22/12/2026. So troca formula de projecao: numero
    digitado por ele e mes ja REAL ficam como estao. As duas lojas ou nenhuma.
    """
    c = dre["grid_cols"].get(ym)
    if not c or len(dre["grid_receita"]) != 2:
        avisos.append(f"{_mes_pt(ym)} fechou e a DRE nao tem a coluna dele ou as 2 linhas de receita - "
                      f"venda real nao foi gravada")
        return
    lojas = [(u.capitalize(), linha, rec[u]["meses"].get(ym, 0.0), celula(linha, c))
             for (u, _), linha in zip(UNIDADES, dre["grid_receita"])]
    if str(celula(dre["grid_status"], c) or "").upper().startswith("REAL"):
        for nome, _, novo, atual in lojas:
            if isinstance(atual, (int, float)) and abs(atual - novo) > TOL_FECHADO:
                avisos.append(f"DIVERGENCIA em {_mes_pt(ym)} {nome}: painel {_fmt(atual)} x "
                              f"fontes hoje {_fmt(novo)} - mes ja fechado, nao mexi")
        return
    # Dado ja no mes seguinte = o ultimo dia entrou inteiro. Dia sem registro so passa quando a
    # lista de transacoes do ano cobre o mes: ai e loja sem venda, nao dado faltando.
    # shortcut: em dezembro a lista ja virou o ano, entao dia sem venda segura o fechamento com aviso.
    ult = calendar.monthrange(int(ym[:4]), int(ym[5:7]))[1]
    for nome, _, novo, atual in lojas:
        r = rec[nome.lower()]
        dias, lista = r["dias"], r["cache_ate"] or ""
        faltam = [] if lista[:4] == ym[:4] and lista > f"{ym}-31" else [
            f"{d:02d}" for d in range(1, ult + 1) if f"{ym}-{d:02d}" not in dias]
        if not novo or max(dias) <= f"{ym}-31" or faltam:
            avisos.append(f"{_mes_pt(ym)} fechou mas o Trinks da {nome} nao cobre o mes inteiro"
                          f"{' (sem os dias ' + ', '.join(faltam) + ')' if faltam else ''} - "
                          f"DRE segue na projecao")
            return
        if not (str(atual).startswith("=") and "Premissas" in str(atual)):
            avisos.append(f"{_mes_pt(ym)} {nome}: receita da grade nao e projecao "
                          f"({str(atual)[:40]}) - nao mexi")
            return
    for nome, linha, novo, atual in lojas:
        op("DRE", linha, c, "num", novo, "Receita bruta", atual, f"DRE {_mes_pt(ym)} {nome} (venda real)")
    op("DRE", dre["grid_status"], c, "txt", "REAL (receita)", "Status do m")


def _receber_no_fluxo(ym, flx, val, op, avisos):
    """Mes fechado: o que a Stone das duas lojas recebeu entra na Receita recebida do Fluxo.

    Autorizado pelo Rodrigo em 22/12/2026, de out/26 em diante. Roda a cada noite ate gravar:
    o extrato e carregado a mao e costuma chegar depois de a DRE do mes ja estar REAL.
    """
    c = flx["cols"].get(ym)
    if ym < "2026-10" or not c or str(val["fluxo_status"].get(ym) or "").upper().startswith("REAL"):
        return
    atual = val["cc_formula"]("recebida", c)
    if not str(atual).startswith("="):
        avisos.append(f"{_mes_pt(ym)}: receita recebida do Fluxo foi digitada ({str(atual)[:40]}) - nao mexi")
        return
    v = recebido_stone(ym)
    if isinstance(v, str) or not v:
        avisos.append(f"{_mes_pt(ym)} fechou mas {v or 'a Stone nao mostra recebimento'} - "
                      f"receita recebida do Fluxo continua projetada")
        return
    op("Fluxo_Caixa", flx["recebida"], c, "num", v, "Receita recebida", atual, f"Fluxo recebido {_mes_pt(ym)}")
    op("Fluxo_Caixa", flx["status"], c, "txt", "REAL (receita)", "Status do m")


def main():
    simular = "--simular" in sys.argv
    forcar = "--forcar" in sys.argv

    if not PAINEL.exists():
        print("planilha nao encontrada neste computador - nada a fazer")
        return 0
    if (PAINEL.parent / ("~$" + PAINEL.name)).exists() and not simular:
        print("planilha aberta no Excel - fica para a proxima rodada")
        return 0

    hoje = datetime.date.today()
    # --hoje=AAAA-MM-DD so vale com --simular: ensaio da virada de mes sem gravar
    for a in sys.argv:
        if a.startswith("--hoje=") and simular:
            hoje = datetime.date.fromisoformat(a.split("=", 1)[1])
    mes = hoje.strftime("%Y-%m")
    dias_mes = calendar.monthrange(hoje.year, hoje.month)[1]

    rec = {u: receita_trinks(b) for u, b in UNIDADES}
    st = stone()
    m = mapa_painel()
    dre, flx, val = m["dre"], m["fluxo"], m["valores"]

    ops, mudou, avisos = [], [], []
    if st and len({d for _, d in st["por_loja"]}) > 1:
        avisos.append("extratos da Stone com datas diferentes ("
                      + ", ".join(f"{n} ate {d:%d/%m}" for n, d in st["por_loja"])
                      + ") - liquidado e saldo da loja atrasada estao parciais")

    def op(aba, linha, coluna, tipo, valor, guarda="", atual=None, rotulo=""):
        igual = (atual is not None
                 and ((tipo == "num" and isinstance(atual, (int, float)) and abs(atual - float(valor)) < TOL)
                      or (tipo in ("txt", "f") and str(atual) == str(valor))))
        if igual and not forcar:
            return
        if rotulo:
            de = _fmt(atual) if isinstance(atual, (int, float)) else (str(atual)[:40] if atual else "vazio")
            para = _fmt(float(valor)) if tipo == "num" else str(valor)[:60]
            mudou.append(f"{rotulo}: {de} -> {para}")
        ops.append({"aba": aba, "linha": linha, "coluna": coluna, "tipo": tipo,
                    "valor": f"{float(valor):.2f}" if tipo == "num" else valor, "guarda": guarda})

    # ---------------- 1. mes em curso ----------------
    r_esc = rec["escova"]["meses"].get(mes, 0.0)
    r_spa = rec["spa"]["meses"].get(mes, 0.0)
    datas = [x["ate"] for x in rec.values() if x["ate"]]
    ate = max(datas) if datas else None
    corridos = min(int(ate[8:10]), dias_mes) if ate and ate[:7] == mes else 0
    # projecao do painel nas duas lojas; sem ela, dias corridos (uma projecao so, 22/12/2026)
    projs = [x["projecao"].get(mes) for x in rec.values()]
    if corridos and all(projs):
        ritmo, pela = round(sum(projs), 2), "pela proje\u00e7\u00e3o do painel"
    else:
        ritmo = round((r_esc + r_spa) / corridos * dias_mes, 2) if corridos else 0.0
        pela = f"no ritmo dos {corridos} dias corridos"
    ate_br = f"{ate[8:10]}/{ate[5:7]}" if ate else "\u2014"

    op("DRE", dre["curso_barra"], 1, "txt",
       f"\U0001F4E1 M\u00caS EM CURSO ({_mes_pt(mes)}) \u2014 dados frescos do Trinks e da Stone"
       f" (o agente atualiza sozinho todo dia)", "", val["curso_barra_txt"])
    op("DRE", dre["curso_escova"], 2, "num", r_esc, "apurada no m",
       val["curso"].get("curso_escova"), "DRE receita Escova do mes")
    op("DRE", dre["curso_spa"], 2, "num", r_spa, "apurada no m",
       val["curso"].get("curso_spa"), "DRE receita Spa do mes")
    op("DRE", dre["curso_escova"], 3, "txt", f"real at\u00e9 {ate_br}", "apurada no m",
       val["curso_nota"].get("curso_escova"))
    op("DRE", dre["curso_spa"], 3, "txt", f"real at\u00e9 {ate_br}", "apurada no m",
       val["curso_nota"].get("curso_spa"))
    op("DRE", dre["curso_cons"], 3, "txt",
       (f"{pela}, o m\u00eas fecha em ~{_fmt(ritmo)}"
        if ritmo else "\u2014"), "apurada no m", val["curso_nota"].get("curso_cons"))

    col = flx["cols"].get(mes)
    if col:
        fr, letra = val["frescos"], get_column_letter(col)
        op("Fluxo_Caixa", flx["fr_escova"], col, "num", r_esc, "apurada no m", fr["fr_escova"].get(mes))
        op("Fluxo_Caixa", flx["fr_spa"], col, "num", r_spa, "apurada no m", fr["fr_spa"].get(mes))
        op("Fluxo_Caixa", flx["fr_cons"], col, "f",
           f"={letra}{flx['fr_escova']}+{letra}{flx['fr_spa']}", "apurada no m",
           val["fr_cons_f"].get(mes))
        op("Fluxo_Caixa", flx["fr_ritmo"], col, "num", ritmo, "pelo ritmo", fr["fr_ritmo"].get(mes))
        # Stone so entra na coluna do mes se o extrato for deste mes: um extrato
        # velho na coluna nova mostraria saldo de outro mes como se fosse de hoje.
        if st and st["ate"].strftime("%Y-%m") == mes:
            op("Fluxo_Caixa", flx["fr_liquidado"], col, "num", st["creditos"].get(mes, 0.0),
               "Liquidado pela Stone", fr["fr_liquidado"].get(mes), "Fluxo liquidado Stone no mes")
            op("Fluxo_Caixa", flx["fr_saldo"], col, "num", st["saldo_total"],
               "Saldo da Stone", fr["fr_saldo"].get(mes), "Fluxo saldo Stone")
        elif st:
            avisos.append(f"o extrato da Stone e de {st['ate']:%d/%m} - as linhas da Stone do "
                          f"bloco de dados frescos ficaram como estavam (carregue extrato novo)")
        else:
            avisos.append("sem o extrato da Stone das duas lojas - as linhas da Stone do bloco "
                          "de dados frescos ficaram como estavam")
    else:
        avisos.append(f"o Fluxo nao tem coluna para {_mes_pt(mes)} - "
                      f"bloco de dados frescos nao foi atualizado")

    # ---------------- 1a. credito no cartao: agenda da Stone (22/12/2026) ----------------
    # Antes o Fluxo supunha 50,6% da receita (meta cheia) caindo inteira no mes seguinte.
    # Vale do mes 12/2026 em diante; mes que passou fica sem nada "a vender".
    ag = agenda_cartao(hoje)
    if "cc_agenda" not in flx:
        avisos.append("o Fluxo nao tem o bloco CREDITO NO CARTAO - receita recebida sem a agenda da Stone")
    elif isinstance(ag, str):
        avisos.append(f"credito no cartao do Fluxo ficou como estava - {ag}")
    else:
        ja = sum(v for r in rec.values() for d, v in r["dias"].items() if d[:7] == mes and d <= ag["ate"].isoformat())
        for ym, c in flx["cols"].items():
            if ym < "2026-12":
                continue
            op("Fluxo_Caixa", flx["cc_agenda"], c, "num", ag["por_mes"].get(ym, 0.0), "dito j",
               val["cc_formula"]("cc_agenda", c), f"Fluxo credito Stone {_mes_pt(ym)}")
            c_gr = dre["grid_cols"].get(ym)
            grade = "+".join(f"DRE!{get_column_letter(c_gr)}{r}" for r in dre["grid_receita"]) if c_gr else None
            if ym < mes:
                novo = ("num", 0.0)
            elif grade is None and not (ym == mes and corridos >= 7):
                avisos.append(f"a DRE nao tem projecao de {_mes_pt(ym)} - credito a vender desse mes ficou como estava")
                continue
            elif ym > mes:
                novo = ("f", "=" + grade)
            elif corridos >= 7:
                novo = ("num", round(max(0.0, ritmo - ja), 2))
            else:  # comeco de mes: o ritmo de poucos dias engana, vale a projecao da DRE
                novo = ("f", f"=MAX(0,{grade}-{ja:.2f})")
            op("Fluxo_Caixa", flx["cc_base"], c, *novo, "ainda a vender", val["cc_formula"]("cc_base", c))
        for i, v in enumerate(ag["curva"][:7]):
            atual = val["cc_formula"]("cc_curva", 2 + i)
            if not isinstance(atual, (int, float)) or abs(atual - v) > 0.0005:
                ops.append({"aba": "Fluxo_Caixa", "linha": flx["cc_curva"], "coluna": 2 + i, "tipo": "num",
                            "valor": f"{v:.4f}", "guarda": "dito que cai"})

    # ---------------- 1b. mes corrente real na DRE ----------------
    cor = m["corrente"]
    c_pl, c_gr = dre["pl_cols"].get(mes), dre["grid_cols"].get(mes)
    if c_pl and c_gr and not str(val["pl_status"].get(mes) or "").upper().startswith("REAL"):
        L_pl, L_gr = get_column_letter(c_pl), get_column_letter(c_gr)
        op("DRE", dre["pl_escova"], c_pl, "num", r_esc, "Receita bruta",
           val["pl_escova"].get(mes), f"P&L {_mes_pt(mes)} Escova (real ate {ate_br})")
        op("DRE", dre["pl_spa"], c_pl, "num", r_spa, "Receita bruta",
           val["pl_spa"].get(mes), f"P&L {_mes_pt(mes)} Spa (real ate {ate_br})")
        dias_dado = int(ate[8:10]) if ate and ate[:7] == mes else None
        form = formulas_mes_corrente(L_pl, cor["blk"],
                                     {"escova": dre["pl_escova"], "spa": dre["pl_spa"]},
                                     g=L_gr, grid_rec=dre["grid_receita"], dias=dias_dado)
        n_antes = len(ops)
        for u, pl_rec in (("escova", dre["pl_escova"]), ("spa", dre["pl_spa"])):
            for k, f in form[u].items():
                linha = cor["pl"][u][k]
                op("DRE", linha, c_pl, "f", f, k, cor["formula"](linha, c_pl))
        # grade do mes corrente: custos ficam na projecao; receita = maior entre a
        # projecao e o real apurado. Se a celula ainda nao tem a projecao (ex.: ja
        # aponta so para o P&L), nao inventa formula - avisa.
        for linha_gr, linha_pl in zip(dre["grid_receita"], (dre["pl_escova"], dre["pl_spa"])):
            atual = str(cor["formula"](linha_gr, c_gr) or "")
            real = f"DRE!{L_pl}{linha_pl}"
            if real in atual:
                continue
            if atual.startswith("=") and "Premissas" in atual:
                op("DRE", linha_gr, c_gr, "f", f"=MAX({atual[1:]},{real})", "Receita bruta", atual)
            else:
                avisos.append(f"DRE {_mes_pt(mes)} linha {linha_gr}: receita da grade nao e "
                              f"projecao ({atual[:40]}) - nao mexi; restaurar a formula do Pack")
        op("DRE", dre["pl_status"], c_pl, "txt", "EM CURSO (real + competência estimada)", "",
           val["pl_status"].get(mes))
        op("DRE", dre["grid_status"], c_gr, "txt", "EM CURSO (proj.)", "Status do m",
           cor["formula"](dre["grid_status"], c_gr))
        if len(ops) > n_antes:
            mudou.append(f"DRE {_mes_pt(mes)}: P&L do mes corrente com real + competencia; "
                         f"grade segue na projecao ({len(ops) - n_antes} celulas)")
    elif not c_pl and not c_gr:
        avisos.append(f"a DRE nao tem coluna para {_mes_pt(mes)}")

    # ---------------- 2. fechamento de mes ----------------
    for ym in sorted(set(rec["escova"]["meses"]) | set(rec["spa"]["meses"])):
        if ym >= mes:
            continue
        _receber_no_fluxo(ym, flx, val, op, avisos)
        v_esc = rec["escova"]["meses"].get(ym, 0.0)
        v_spa = rec["spa"]["meses"].get(ym, 0.0)
        c_pl = dre["pl_cols"].get(ym)
        if not c_pl:
            _fechar_na_grade(ym, rec, dre, cor["formula"], op, avisos)
            continue
        if str(val["pl_status"].get(ym) or "").upper().startswith("REAL"):
            for rot, atual, novo in (("Escova", val["pl_escova"].get(ym), v_esc),
                                     ("Spa", val["pl_spa"].get(ym), v_spa)):
                if isinstance(atual, (int, float)) and abs(atual - novo) > TOL_FECHADO:
                    avisos.append(f"DIVERGENCIA em {_mes_pt(ym)} {rot}: painel {_fmt(atual)} x "
                                  f"fontes hoje {_fmt(novo)} - mes ja fechado, nao mexi")
            continue

        op("DRE", dre["pl_escova"], c_pl, "num", v_esc, "Receita bruta",
           val["pl_escova"].get(ym), f"P&L {_mes_pt(ym)} Escova")
        op("DRE", dre["pl_spa"], c_pl, "num", v_spa, "Receita bruta",
           val["pl_spa"].get(ym), f"P&L {_mes_pt(ym)} Spa")
        op("DRE", dre["pl_status"], c_pl, "txt", "REAL (receita)", "",
           val["pl_status"].get(ym), f"P&L {_mes_pt(ym)} status")
        # a DRE do mes passa a puxar o P&L em vez da projecao do Pack
        c_gr = dre["grid_cols"].get(ym)
        if c_gr:
            letra = get_column_letter(c_pl)
            for linha_gr, linha_pl in zip(dre["grid_receita"], (dre["pl_escova"], dre["pl_spa"])):
                op("DRE", linha_gr, c_gr, "f", f"=DRE!{letra}{linha_pl}", "Receita bruta")
            # mes que passou pelo "EM CURSO": os custos do P&L eram a grade x dias corridos;
            # fechado, valem a grade cheia. O inverso (grade lendo o P&L) dava referencia
            # circular e zerava os custos do mes (ensaio de 22/12/2026).
            if str(val["pl_status"].get(ym) or "").upper().startswith("EM CURSO"):
                for u in ("escova", "spa"):
                    for k, linha in cor["pl"][u].items():
                        op("DRE", linha, c_pl, "f", f"=DRE!{get_column_letter(c_gr)}{cor['grid'][u][k]}", k)
            op("DRE", dre["grid_status"], c_gr, "txt", "REAL (receita)", "Status do m")

    # ---------------- 3. grava ----------------
    print(f"receita apurada em {_mes_pt(mes)}: Escova {_fmt(r_esc)} · Spa {_fmt(r_spa)} · "
          f"total {_fmt(r_esc + r_spa)}" + (f" · ritmo fecha em {_fmt(ritmo)}" if ritmo else ""))
    if st:
        print(f"Stone ate {st['ate']:%d/%m}: liquidou {_fmt(st['creditos'].get(mes, 0.0))} no mes · "
              f"saldo {_fmt(st['saldo_total'])} (conta {_fmt(st['saldo_conta'])} + "
              f"Reserva {_fmt(st['reserva'])})")
    for a in avisos:
        print(f"  ! {a}")
    for c in mudou:
        print(f"  ~ {c}")

    if not ops:
        print("sem novidade no painel - Excel nao foi aberto")
        return 0

    # O carimbo da hora entra so quando ja ha algo para gravar: se entrasse
    # sempre, o relogio sozinho abriria o Excel a cada rodada.
    ops.append({"aba": "DRE", "linha": dre["curso_fonte"], "coluna": 2, "tipo": "txt",
                "guarda": "Fonte e data",
                "valor": (f"Trinks até {ate_br} (transações do ano + fechamento do dia)"
                          + (f" · Stone até {st['ate']:%d/%m}" if st else "")
                          + f" · gravado em {datetime.datetime.now():%d/%m %H:%M}")})

    if simular:
        print(f"--simular: {len(ops)} celulas seriam gravadas, nada foi tocado")
        return 0

    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as fh:
        json.dump(ops, fh, ensure_ascii=False)
        caminho = fh.name
    try:
        env = dict(os.environ, FAST_XLSX=str(PAINEL), FAST_OPS=caminho)
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_GRAVAR],
                           env=env, capture_output=True, text=True, timeout=600)
        saida = (p.stdout or "").strip().splitlines()
        if p.returncode != 0 or not saida or saida[-1] != "GRAVADO":
            print(f"ERRO ao gravar no Excel (codigo {p.returncode}): "
                  f"{' | '.join(saida)[-400:]} {(p.stderr or '')[-200:]}")
            return 1
    finally:
        with contextlib.suppress(OSError):
            os.unlink(caminho)
    print(f"painel atualizado: {len(ops)} celulas gravadas na DRE e no Fluxo de Caixa")
    return 0


if __name__ == "__main__":
    sys.exit(main())
