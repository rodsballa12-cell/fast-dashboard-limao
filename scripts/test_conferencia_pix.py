# -*- coding: utf-8 -*-
"""Conferencia Pix Stone x Trinks. Rodar: python scripts/test_conferencia_pix.py"""
import json
import tempfile
from datetime import date, datetime
from pathlib import Path

from stone_processor import processar_stone_csv

CAB = "Movimentação,Tipo,Valor,Saldo antes,Saldo depois,Tarifa,Data,Horário,Origem"
LINHAS = ['Crédito,Pix,"99,00",0,0,0,31/10/2026 12:19,12:19:00,FULANA TESTE EXEMPLO DE TAL',
          'Crédito,Pix,"208,00",0,0,0,31/10/2026 15:38,15:38:00,CICLANA MODELO FICTICIA',
          'Crédito,Pix,"337,00",0,0,0,31/10/2026 18:37,18:37:00,BELTRANA FICTICIA',
          'Crédito,Pix,"337,00",0,0,0,31/10/2026 18:39,18:39:00,BELTRANA FICTICIA',
          'Crédito,Pix,"5,00",0,0,0,20/11/2026 10:00,10:00:00,ANA']


def venda(hora, cliente, valor, meio="PIX"):
    dh = datetime(2026, 10, 31, hora)
    return {"data": dh.date(), "data_hora": dh, "meio": meio, "valor": float(valor), "cliente": cliente}


VENDAS = [venda(19, "Cliente Um", 99), venda(14, "Fulana Exemplo ", 99),  # so um Pix de 99, e e da Fulana
          venda(18, "Ciclana Modelo Ficticia", 208, "Transferência entre Conta Corrente"),
          venda(11, "Cliente Dois", 198, "Transferência entre Conta Corrente"), venda(10, "Cliente Tres", 179, "Doc/Ted")]
BAIXAS = [{"tipo": "resolvido", "nivel": "controle", "data": "2026-10-31", "valor": 337.0, "cliente": "BELTRANA FICTICIA", "em": "31/12"}]

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        csv = Path(t) / "stone_extrato.csv"
        csv.write_text("\n".join([CAB, *LINHAS]), encoding="utf-8")
        csv.with_name("stone_em_aberto.json").write_text(
            json.dumps({"conferido_em": "2026-12-31", "itens": [], "baixas": BAIXAS}), encoding="utf-8")
        gap = processar_stone_csv(csv, VENDAS, hoje=date(2026, 12, 31))
    rk = gap["nao_conciliado"]["riscos"]
    assert {i["trinks"] for i in rk["itens"] if i["nivel"] == "risco"} == {"Cliente Um", "Cliente Dois", "Cliente Tres"}, rk
    assert (rk["risco_n"], rk["risco_v"]) == (3, 476.0) and "3 venda(s)" in rk["resumo"], rk["resumo"]
    assert "marcado como Doc/Ted" in next(i["pergunta"] for i in rk["itens"] if i["trinks"] == "Cliente Tres")
    assert [i["stone"] for i in rk["itens"] if i["nivel"] == "controle"] == ["BELTRANA FICTICIA", "ANA"], rk  # dois iguais, um baixado: fica um; baixada saiu do total
    nc = gap["nao_conciliado"]
    assert [o["origem"] for o in nc["orfaos_stone"]] == ["BELTRANA FICTICIA", "ANA"] and nc["orfaos_stone_v"] == 342.0, nc["orfaos_stone"]
    assert nc["orfaos_trinks_n"] == 3 and nc["total_valor_risco"] == 818.0  # baixada saiu tambem da lista bruta
    print("ok")
