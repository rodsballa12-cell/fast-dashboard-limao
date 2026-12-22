"""Baixa as vendas no cartao da conexao com a Stone (API de Conciliacao, layout 2.2).

Uso (so no PC, onde esta a chave):  python scripts/stone_api.py  [--teste]

Grava data/stone_cartao.json e data/spa/stone_cartao.json (arquivos de cofre),
as vendas de 02/12 ate ontem e a agenda do que falta cair (valor liquido e data de cada
parcela, das vendas desde a abertura). Se um dia falhar, nada e gravado.
So leitura na Stone. A conexao nao traz Pix nem saldo: isso segue no extrato.
"""
from __future__ import annotations

import base64
import gzip
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESDE = date(2026, 12, 2)  # o extrato carregado termina em 01/12
# shortcut: le tudo desde a abertura (1 pedido por dia e loja); encurtar quando passar de ~2 anos.
ABERTURA = date(2026, 7, 20)
LOJAS = {  # pasta: (StoneCode, nome da chave em .cofre/chaves.env)
    "": ("162989011", "STONE_CONCILIACAO_CHAVE"),
    "spa/": ("101094549", "STONE_CONCILIACAO_CHAVE_SPA"),
}
# "Recebivel de Cartao" do extrato que a conexao nao traz. Tirar daqui quando a Stone explicar.
AGUARDANDO = {
    "": [("2026-11-30", 152.20), ("2026-12-01", 86.79)],
    "spa/": [("2026-11-30", 768.11), ("2026-11-30", 192.95)],
}


def ler_dia(xml: bytes) -> tuple[list[dict], set[str]]:
    """(vendas capturadas no dia, chaves de vendas canceladas/estornadas no dia)."""
    raiz = ET.fromstring(xml)
    if raiz.tag != "Conciliation":
        raise ValueError(f"resposta inesperada: <{raiz.tag}>")
    vendas = []
    for t in raiz.findall("FinancialTransactions/Transaction"):
        dh = datetime.strptime(t.findtext("CaptureLocalDateTime"), "%Y%m%d%H%M%S")
        vendas.append({"id": t.findtext("AcquirerTransactionKey"),
                       "dh": dh.isoformat(timespec="minutes"),
                       "v": round(float(t.findtext("CapturedAmount")), 2)})
    qtd = int(raiz.findtext("Trailer/CapturedTransactionsQuantity", "-1"))
    if qtd != len(vendas):
        raise ValueError(f"arquivo incompleto: a Stone diz {qtd} vendas, li {len(vendas)}")
    canceladas = {
        t.findtext("AcquirerTransactionKey")
        for t in raiz.iter("Transaction")
        if any(int(t.findtext(f"Events/{e}") or 0) for e in ("Cancellations", "Chargebacks"))
    }
    return vendas, canceladas


def ler_parcelas(xml: bytes) -> tuple[list[dict], set[tuple]]:
    """(parcelas das vendas do dia, chaves (venda, parcela) que a Stone pagou no dia)."""
    raiz = ET.fromstring(xml)
    parcelas, pagas = [], set()
    for t in raiz.findall("FinancialTransactions/Transaction"):
        venda = datetime.strptime(t.findtext("CaptureLocalDateTime")[:8], "%Y%m%d").date()
        for p in t.findall("Installments/Installment"):
            cai = datetime.strptime(p.findtext("PrevisionPaymentDate"), "%Y%m%d").date()
            parcelas.append({"id": t.findtext("AcquirerTransactionKey"), "n": p.findtext("InstallmentNumber"),
                             "tipo": "credito" if t.findtext("AccountType") == "2" else "debito",  # 1 debito, 3 e 4 pre-pago
                             "venda": venda, "cai": cai,
                             "bruto": float(p.findtext("GrossAmount")), "liq": float(p.findtext("NetAmount"))})
    for t in raiz.findall("FinancialTransactionsAccounts/Transaction"):
        for p in t.findall("Installments/Installment"):
            if p.findtext("PaymentDate"):
                pagas.add((t.findtext("AcquirerTransactionKey"), p.findtext("InstallmentNumber")))
    return parcelas, pagas


def montar_agenda(parcelas: list[dict], pagas: set, canceladas: set, ate: date) -> dict:
    """O que falta cair, por dia e modalidade, e a condicao medida (taxa e prazo) dos ultimos 60 dias."""
    vivas = [p for p in parcelas if p["id"] not in canceladas]
    dias: dict = {}
    for p in vivas:
        if (p["id"], p["n"]) not in pagas:
            d = dias.setdefault((p["cai"].isoformat(), p["tipo"]), [0, 0.0, 0.0])
            d[0] += 1; d[1] += p["bruto"]; d[2] += p["liq"]
    condicoes = {}
    for tipo in ("debito", "credito"):
        r = [p for p in vivas if p["tipo"] == tipo and p["venda"] > ate - timedelta(days=60)]
        bruto = sum(p["bruto"] for p in r)
        if bruto:
            condicoes[tipo] = {
                "taxa_pct": round((1 - sum(p["liq"] for p in r) / bruto) * 100, 2),
                "prazo_medio": round(sum(p["bruto"] * (p["cai"] - p["venda"]).days for p in r) / bruto, 1)}
    # Para o Fluxo de Caixa do Excel: credito por mes em que cai (pago ou nao) e, de cada
    # real vendido no credito, quanto entra (sem a taxa) 0, 1, 2... meses depois da venda.
    cred = [p for p in vivas if p["tipo"] == "credito"]
    por_mes: dict = {}
    for p in cred:
        por_mes[f"{p['cai']:%Y-%m}"] = por_mes.get(f"{p['cai']:%Y-%m}", 0) + p["liq"]
    curva = {"bruto": 0.0, "liq": [0.0] * 13}
    for p in cred:
        if p["venda"] > ate - timedelta(days=60):
            i = (p["cai"].year - p["venda"].year) * 12 + p["cai"].month - p["venda"].month
            if not 0 <= i < 13:
                raise ValueError(f"parcela cai {i} meses depois da venda: fora da curva de 0 a 12")
            curva["bruto"] += p["bruto"]
            curva["liq"][i] += p["liq"]
    return {"credito_por_mes": {m: round(v, 2) for m, v in sorted(por_mes.items())},
            "curva_credito": {"bruto": round(curva["bruto"], 2), "liq": [round(v, 2) for v in curva["liq"]]},
            "agenda": [{"data": d, "tipo": t, "n": n, "bruto": round(b, 2), "liq": round(q, 2)}
                       for (d, t), (n, b, q) in sorted(dias.items())],
            "condicoes": condicoes}


def baixar(stonecode: str, chave: str, dia: date) -> bytes:
    url = (f"https://conciliation.stone.com.br/v2/merchant/{stonecode}"
           f"/conciliation-file/{dia:%Y%m%d}?layout=2.2")
    req = urllib.request.Request(url, headers={
        "Accept-Encoding": "gzip", "x-user-type": "client"})
    # nao segue para outro endereco se a resposta redirecionar
    req.add_unredirected_header("Authorization", "Basic " + base64.b64encode(f"{chave}:".encode()).decode())
    for tentativa in (1, 2, 3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                corpo = r.read()
            return gzip.decompress(corpo) if corpo[:2] == b"\x1f\x8b" else corpo
        except (urllib.error.URLError, TimeoutError) as e:
            codigo = getattr(e, "code", 500)
            if tentativa == 3 or (codigo < 500 and codigo != 429):
                raise
            time.sleep(20 if codigo == 429 else 5)


def main() -> None:
    env = dict(l.strip().split("=", 1) for l in
               (RAIZ / ".cofre/chaves.env").read_text(encoding="utf-8-sig").splitlines() if "=" in l)
    hoje = datetime.now(timezone(timedelta(hours=-3))).date()
    ate = hoje - timedelta(days=1)  # a Stone so gera arquivo de dia encerrado
    saidas = {}
    for pasta, (stonecode, nome) in LOJAS.items():
        vendas, canceladas, parcelas, pagas = [], set(), [], set()
        dias = [ABERTURA + timedelta(days=i) for i in range((ate - ABERTURA).days + 1)]
        with ThreadPoolExecutor(4) as ex:
            for dia, xml in zip(dias, ex.map(lambda d: baixar(stonecode, env[nome], d), dias)):
                v, c = ler_dia(xml)
                vendas += v if dia >= DESDE else []
                canceladas |= c
                p, g = ler_parcelas(xml)
                parcelas += p
                pagas |= g
        saidas[pasta] = {
            "desde": DESDE.isoformat(), "ate": ate.isoformat(),
            "vendas": [{"dh": x["dh"], "v": x["v"]} for x in vendas if x["id"] not in canceladas],
            "aguardando": [{"data": d, "v": v} for d, v in AGUARDANDO[pasta]],
            **montar_agenda(parcelas, pagas, canceladas, ate),
        }
    for pasta, dados in saidas.items():
        (RAIZ / f"data/{pasta}stone_cartao.json").write_text(json.dumps(dados, indent=1), encoding="utf-8")
        print(f"[stone_api] {pasta or 'escova/'} {len(dados['vendas'])} vendas no cartao ate {dados['ate']}")
    # fecha so estes dois: sem o .enc a nuvem nao os ve e um "cofre abrir" traria o antigo
    subprocess.run([sys.executable, "scripts/cofre.py", "fechar",
                    "data/stone_cartao.json", "data/spa/stone_cartao.json"], cwd=RAIZ, check=True)
    print("[stone_api] para aparecer no painel: commit e push dos dois .enc")


def _teste() -> None:
    sys.path.insert(0, str(RAIZ / "scripts"))
    from stone_processor import conferir_cartao
    d = date(2026, 12, 2)
    t = lambda v, c="", dia=d: {"data": dia, "valor": v, "cliente": c}
    dados = {"desde": "2026-12-02", "ate": "2026-12-03", "aguardando": [{"v": 10.0}],
             "vendas": [{"dh": "2026-12-02T10:00", "v": v} for v in (100.0, 567.0, 33.0)]}
    trinks = [t(100.0), t(100.0), t(418.0, "Ana"), t(149.0, "Ana"), t(100.0, dia=date(2026, 12, 1)),
              t(20.0, "Bia"), t(13.0, "Carla"), t(33.0, dia=date(2026, 12, 3))]
    ok, r = conferir_cartao(trinks, dados)
    assert ok == {id(trinks[0]), id(trinks[2]), id(trinks[3])}, ok  # repetida, outro dia e soma de clientes diferentes ficam de fora
    assert (r["conferidas_n"], r["conferidas_v"]) == (3, 667.0), r
    assert (r["sem_venda_n"], r["sem_venda_v"], r["aguardando_v"]) == (1, 33.0, 10.0), r
    xml = (b"<Conciliation><FinancialTransactions><Transaction><AcquirerTransactionKey>1</AcquirerTransactionKey>"
           b"<CaptureLocalDateTime>20261202101500</CaptureLocalDateTime><CapturedAmount>89.000000</CapturedAmount>"
           b"<Events><Cancellations>1</Cancellations></Events></Transaction></FinancialTransactions>"
           b"<Trailer><CapturedTransactionsQuantity>1</CapturedTransactionsQuantity></Trailer></Conciliation>")
    assert ler_dia(xml) == ([{"id": "1", "dh": "2026-12-02T10:15", "v": 89.0}], {"1"})
    p = lambda i, n, cai, b, q: {"id": i, "n": n, "tipo": "credito", "venda": d, "cai": cai, "bruto": b, "liq": q}
    a = montar_agenda([p("1", "1", date(2027, 1, 1), 50, 49), p("1", "2", date(2027, 1, 31), 50, 49), p("2", "1", d, 9, 9)],
                      {("1", "1")}, {"2"}, d)
    assert a.pop("credito_por_mes") == {"2027-01": 98}
    assert a.pop("curva_credito") == {"bruto": 100, "liq": [0.0, 98] + [0.0] * 11}
    assert a == {"agenda": [{"data": "2027-01-31", "tipo": "credito", "n": 1, "bruto": 50, "liq": 49}],
                 "condicoes": {"credito": {"taxa_pct": 2.0, "prazo_medio": 45.0}}}, a  # paga e cancelada ficam fora
    print("ok")


if __name__ == "__main__":
    _teste() if "--teste" in sys.argv else main()
