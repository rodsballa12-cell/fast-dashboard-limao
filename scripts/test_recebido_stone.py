# -*- coding: utf-8 -*-
"""Recebido da Stone por mes fechado. Rodar: python scripts/test_recebido_stone.py"""
import tempfile
from pathlib import Path

from atualiza_painel import recebido_stone

CAB = "Movimentação,Tipo,Valor,Saldo antes,Saldo depois,Data,Horário,Origem"
BASE = ['Crédito,Pix,"5,00","0,00","5,00",30/12/2026 10:00,10:00:00,ANA',
        'Crédito,Recebível de Cartão,"100,00","5,00","105,00",05/01/2027 10:00,10:00:00,',
        'Débito,Transação,"-50,00","105,00","55,00",06/01/2027 10:00,10:00:00,',
        'Crédito,Transação,"40,00","55,00","95,00",07/01/2027 10:00,10:00:00,Desconhecido',
        'Crédito,Pix,"30,00","95,00","125,00",08/01/2027 10:00,10:00:00,SIIBELLO STUDIO LTDA',
        'Crédito,Transação,"20,00","125,00","145,00",31/01/2027 10:00,10:00:00,BIA',
        'Crédito,Pix,"7,00","145,00","152,00",01/02/2027 10:00,10:00:00,CIDA']


def rodar(spa=BASE):
    with tempfile.TemporaryDirectory() as t:
        bases = []
        for nome, linhas in (("escova", BASE), ("spa", spa)):
            (Path(t) / nome).mkdir()
            (Path(t) / nome / "stone_extrato.csv").write_text("\n".join([CAB, *linhas[::-1]]), encoding="utf-8")
            bases.append((nome, Path(t) / nome))
        return recebido_stone("2027-01", bases)


if __name__ == "__main__":
    assert rodar() == 240.0  # 120 por loja: sem resgate, sem dinheiro proprio, sem dez e fev
    assert "vai ate" in rodar(BASE[:-1])
    assert "so comeca" in rodar(BASE[1:])
    assert "faltam" in rodar(BASE[:1] + BASE[2:]) and "faltam" in rodar(BASE[:5] + BASE[6:])
    assert "vazio" in rodar([])
    assert "nao li" in rodar(BASE[:1] + [BASE[1].replace('"100,00"', "")] + BASE[2:])
    assert "nao li" in rodar(BASE + ["Crédito"])
    print("ok")
