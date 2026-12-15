"""Baixa as vendas no cartao da conexao com a Stone (API de Conciliacao, layout 2.2).

Uso (so no PC, onde esta a chave):  python scripts/stone_api.py  [--teste]

Grava data/stone_cartao.json e data/spa/stone_cartao.json (arquivos de cofre),
sempre o periodo inteiro de 02/12 ate ontem. Se um dia falhar, nada e gravado.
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
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESDE = date(2026, 12, 2)  # o extrato carregado termina em 01/12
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
            if tentativa == 3 or getattr(e, "code", 500) < 500:
                raise
            time.sleep(5)


def main() -> None:
    env = dict(l.strip().split("=", 1) for l in
               (RAIZ / ".cofre/chaves.env").read_text(encoding="utf-8-sig").splitlines() if "=" in l)
    hoje = datetime.now(timezone(timedelta(hours=-3))).date()
    ate = hoje - timedelta(days=1)  # a Stone so gera arquivo de dia encerrado
    saidas = {}
    for pasta, (stonecode, nome) in LOJAS.items():
        vendas, canceladas = [], set()
        for i in range((ate - DESDE).days + 1):
            v, c = ler_dia(baixar(stonecode, env[nome], DESDE + timedelta(days=i)))
            vendas += v
            canceladas |= c
        saidas[pasta] = {
            "desde": DESDE.isoformat(), "ate": ate.isoformat(),
            "vendas": [{"dh": x["dh"], "v": x["v"]} for x in vendas if x["id"] not in canceladas],
            "aguardando": [{"data": d, "v": v} for d, v in AGUARDANDO[pasta]],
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
    print("ok")


if __name__ == "__main__":
    _teste() if "--teste" in sys.argv else main()
