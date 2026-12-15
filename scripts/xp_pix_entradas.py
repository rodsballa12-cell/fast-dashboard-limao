#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entradas de Pix na conta corrente da XP, só para a conciliação de vendas.

POR QUE EXISTE (02/12/2026)
Pedido do Rodrigo: "os recebimentos podem acontecer também direto no Pix da XP;
não devemos ter montantes não recebidos". A conciliação comparava o Trinks só
com a Stone, e um Pix de cliente que caiu na XP virava "venda sem dinheiro".

O QUE NÃO É
Receita. A regra do projeto continua: a receita vem do Trinks, e a conta XP é
conta de pagamento, com aporte de sócio e lote de transferência. Este arquivo
só serve para o stone_processor.py achar, na XP, o Pix de uma venda que não
apareceu na Stone. Aportes, Siibello, Stone e investimento ficam de fora.

ONDE RODA
Só no PC: lê a aba Conta_XP do Excel da Siibello (cópia, sem travar a
planilha) e grava data/xp_pix_entradas.json, que vai para o cofre.

Uso: python scripts/xp_pix_entradas.py
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import sys
import tempfile
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# O mesmo Excel que o conciliacao_comissoes.py e o atualiza_painel.py leem.
PAINEL = Path(r"C:\Users\rods_\OneDrive\Franquia - FAST\Claude") / "Painel_Gestao_Financeira_SIIBELLO.xlsx"

SAIDA = RAIZ / "data" / "xp_pix_entradas.json"

# Entradas que não são pagamento de cliente. A lista de sócios vem da mesma
# regra do extrato_xp.py (NAO_OPERACIONAL).
FORA = re.compile(
    r"siibello|stone|pagar\.me|conta investimento|resgate|rendimento|aplica|cdb|"
    r"rodrigo de pinho|rosangela siqueira|lucas de pinho|opiniao advisory|estorno|devolu",
    re.I)


def _norm(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower().strip()


def ler() -> dict:
    tmp = Path(tempfile.gettempdir()) / "painel_xp_pix.xlsx"
    shutil.copy2(PAINEL, tmp)
    import openpyxl
    x = openpyxl.load_workbook(tmp, data_only=True, read_only=True)["Conta_XP"]
    itens, ate = [], None
    for row in x.iter_rows(min_row=16, max_col=7, values_only=True):
        a, b, _c, v, _e, _f, g = row
        if not isinstance(a, dt.datetime) or not isinstance(v, (int, float)):
            continue
        ate = max(ate or a.date(), a.date())
        if v <= 0:
            continue
        desc = " ".join(str(b or "").split())
        # "Recebimento de cliente (fora da Stone)" e justamente o Pix direto na XP: nao pode cair no filtro de "stone".
        sem_fora = lambda t: " ".join(_norm(t).split()).replace("fora da stone", "")
        if FORA.search(sem_fora(desc)) or FORA.search(sem_fora(g)):
            continue
        itens.append({"data": a.date().isoformat(), "valor": round(float(v), 2),
                      "origem": desc, "categoria": str(g or "").strip()})
    return {"gerado_em": dt.datetime.now().isoformat(timespec="minutes"),
            "cobre_ate": ate.isoformat() if ate else None,
            "fonte": "Excel Siibello, aba Conta_XP (só entradas que podem ser cliente)",
            "itens": itens}


def main() -> int:
    d = ler()
    SAIDA.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[xp] {len(d['itens'])} entradas de Pix candidatas · extrato XP até {d['cobre_ate']} → {SAIDA.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
