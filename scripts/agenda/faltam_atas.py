#!/usr/bin/env python3
"""Quais cargos ainda não têm parecer válido de um dia (para a reserva da nuvem).

Por que existe (16/12/2026): a reserva da madrugada no GitHub (`cargos_nuvem.yml`)
depende do agendador do GitHub, que de 08 a 16/12 chegou de 12 a 20 horas
atrasado. Das ~100 execuções agendadas, só 6 caíram na janela das 04h às 08h;
as outras terminaram em segundos como "fora da janela". Na noite em que o PC
falhou (atas de 08/12), nenhuma reserva entrou. A partir de agora quem dispara a
reserva é uma tarefa agendada do Claude, que pontua bem melhor que o GitHub: ela
roda este script e dispara o workflow à mão (workflow_dispatch), um cargo por
vez, só para os que faltam. Roteiro: docs/rotinas/reserva_madrugada.md.

Usa a mesma régua do workflow (`gravar_ata.ja_tem_parecer`): ata com o formato
do PROTOCOLO conta; ata de erro não conta.

Uso:
  python3 scripts/agenda/faltam_atas.py              # dia de referência = ontem (Brasília)
  python3 scripts/agenda/faltam_atas.py 2026-12-15
  python3 scripts/agenda/faltam_atas.py --json
Imprime um cargo por linha, na ordem da fila (o conselho por último, porque ele
lê os outros seis). Nada faltando = nada impresso e código de saída 0.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gravar_ata import ja_tem_parecer  # noqa: E402

FILA = ("memoria", "marketing", "financeiro", "relacionamento", "pessoas",
        "operacao-diaria", "conselho")
BRT = timezone(timedelta(hours=-3))


def faltam(dia: str) -> list[str]:
    return [c for c in FILA if not ja_tem_parecer(c, dia)]


def main(argv: list[str]) -> int:
    datas = [a for a in argv if not a.startswith("--")]
    dia = datas[0] if datas else (datetime.now(BRT) - timedelta(days=1)).strftime("%Y-%m-%d")
    lista = faltam(dia)
    if "--json" in argv:
        print(json.dumps({"dia": dia, "faltam": lista}, ensure_ascii=False))
    else:
        for c in lista:
            print(c)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
