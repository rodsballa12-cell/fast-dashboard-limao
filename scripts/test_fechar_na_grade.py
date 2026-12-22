# -*- coding: utf-8 -*-
"""Fechamento de mes direto na grade da DRE (jan/27+). Rodar: python scripts/test_fechar_na_grade.py"""
from atualiza_painel import _fechar_na_grade

DRE = {"grid_cols": {"2027-01": 10}, "grid_receita": [8, 26], "grid_status": 3}
PROJ = {3: "PROJ.", 8: "=MAX(Premissas!$B$129,1)", 26: "=MAX(Premissas!$B$128,1)"}
CHEIO = [f"2027-01-{d:02d}" for d in range(1, 32)] + ["2027-02-01"]


def rodar(cel=None, spa=20.0, dias=CHEIO, lista="2027-01-20", ym="2027-01", dre=DRE):
    rec = {"escova": {"meses": {ym: 10.0}, "dias": dict.fromkeys(CHEIO, 1), "cache_ate": None},
           "spa": {"meses": {ym: spa}, "dias": dict.fromkeys(dias, 1), "cache_ate": lista}}
    ops, avisos = [], []
    cel = {**PROJ, **(cel or {})}
    _fechar_na_grade(ym, rec, dre, lambda r, c: cel[r], lambda *a: ops.append(a[1:5]), avisos)
    return ops, avisos


if __name__ == "__main__":
    grava = [(8, 10, "num", 10.0), (26, 10, "num", 20.0), (3, 10, "txt", "REAL (receita)")]
    buraco = [d for d in CHEIO if d != "2027-01-12"]
    assert rodar() == (grava, [])
    assert rodar(dias=buraco, lista="2027-02-01") == (grava, [])  # lista cobre o mes: dia sem venda
    for caso in ({"dias": buraco}, {"dias": buraco, "lista": "2028-01-02"}, {"dias": CHEIO[:-1]}, {"spa": 0.0},
                 {"cel": {26: 50000}}, {"ym": "2031-05"}, {"dre": {**DRE, "grid_receita": [8]}},
                 {"cel": {3: "REAL (receita)", 8: 500.0, 26: 20.0}}):
        ops, avisos = rodar(**caso)
        assert not ops and len(avisos) == 1, caso
    assert rodar(cel={3: "REAL (pago)", 8: 10.0, 26: 20.0}) == ([], [])
    print("ok")
