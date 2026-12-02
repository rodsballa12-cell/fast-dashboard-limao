#!/usr/bin/env python3
"""Registra a resposta do Rodrigo às decisões do Conselho: "1 sim, 2 não".

Por que existe (30/11/2026): de 22/10 a 30/11 nenhuma decisão do Conselho
foi fechada. Toda decisão nascia "pendente, aguarda o Rodrigo aprovar", mas
não havia jeito simples de aprovar. Ela ficava aberta, e na noite seguinte o
Conselho pedia de novo. O extrato da Stone foi pedido 7 vezes.

Agora a resposta curta fecha a decisão:
  sim -> **APROVADA** (sai da fila de "sem desfecho"; executar é com o executor)
  não -> **RECUSADA**
Quem não responde em 2 dias sai da fila sozinho (ver PRAZO_RESPOSTA_DIAS em
decisoes_abertas.py). O arquivo não é apagado.

Uso:
  python scripts/responder_conselho.py "1 sim, 2 não, 3 sim"
  python scripts/responder_conselho.py "1 sim" --data 2026-11-29
  python scripts/responder_conselho.py "2 não" --nota "comissão eu confiro à mão"
  python scripts/responder_conselho.py "1 sim" --simular     # mostra, não grava

Sem --data, vale o Conselho mais recente que tem decisões em docs/decisoes/.
Decisão já respondida não é sobrescrita: diz isso e segue.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "docs" / "decisoes"
BRT = timezone(timedelta(hours=-3))

JA_RESPONDIDA = re.compile(r"\*\*(?:APROVADA|RECUSADA|SUPERADA|EXECUTADA)\b", re.I)
# (?<![A-Za-z]): "F1 sim" e ajuste de ficha, não a decisão 1 (02/12/2026).
RESPOSTA = re.compile(r"(?<![A-Za-z])(\d+)\s*[.:=\-–)]?\s*(sim|s|ok|n[ãa]o|n)\b", re.I)


def ler_respostas(texto: str) -> dict[int, bool]:
    resp = {}
    for n, r in RESPOSTA.findall(texto):
        resp[int(n)] = r.lower() in ("sim", "s", "ok")
    return resp


def arquivos_do_conselho(data: str | None) -> tuple[str, dict[int, Path]]:
    todos = sorted(PASTA.glob("*-conselho-*.md"))
    if not todos:
        raise SystemExit("Não achei nenhuma decisão do Conselho em docs/decisoes/.")
    if not data:
        data = max(f.name[:10] for f in todos)
    por_numero = {}
    for f in todos:
        if f.name[:10] != data:
            continue
        cabeca = f.read_text(encoding="utf-8", errors="replace")[:300]
        m = re.search(r"Decisão #(\d+)", cabeca)
        if m:
            por_numero[int(m.group(1))] = f
    if not por_numero:
        raise SystemExit(f"Nenhuma decisão do Conselho de {data} em docs/decisoes/.")
    return data, por_numero


def titulo_curto(texto: str) -> str:
    t = texto.splitlines()[0].lstrip("# ")
    t = re.sub(r"^Conselho \d{4}-\d{2}-\d{2} · Decisão #\d+ · ", "", t)
    t = re.sub(r"\*\*|`", "", t)
    return re.split(r"\s+-\s+", t)[0].strip(" .")[:90]


def registrar(f: Path, aprovada: bool, nota: str, simular: bool) -> str:
    t = f.read_text(encoding="utf-8")
    titulo = titulo_curto(t)
    if JA_RESPONDIDA.search(t):
        return f"   já respondida antes, não mexi · {titulo}"
    agora = datetime.now(BRT)
    marca = "**APROVADA**" if aprovada else "**RECUSADA**"
    linha = f"{marca} pelo Rodrigo em {agora:%d/%m/%Y às %H:%M}."
    if aprovada:
        linha += " Executar agora é com quem está em `## Executor`."
    if nota:
        linha += f" Nota dele: {nota}"
    if "## Resultado" in t:
        novo = re.sub(r"(## Resultado\s*\n)(?:_\(em branco[^\n]*\n?)?",
                      lambda m: m.group(1) + "\n" + linha + "\n", t, count=1)
    else:
        novo = t.rstrip() + f"\n\n## Resultado\n\n{linha}\n"
    novo = novo.replace("**Status inicial:** pendente (aguarda o Rodrigo aprovar)",
                        f"**Status inicial:** pendente · **respondida:** "
                        f"{'sim' if aprovada else 'não'} em {agora:%d/%m}", 1)
    if not simular:
        f.write_text(novo, encoding="utf-8")
    return f"   {'SIM' if aprovada else 'NÃO'} · {titulo}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("resposta", help='ex.: "1 sim, 2 não, 3 sim"')
    ap.add_argument("--data", help="data do Conselho (AAAA-MM-DD); padrão: o mais recente")
    ap.add_argument("--nota", default="", help="comentário dele, vai junto no registro")
    ap.add_argument("--simular", action="store_true", help="mostra sem gravar")
    a = ap.parse_args()

    resp = ler_respostas(a.resposta)
    if not resp:
        print('Não entendi a resposta. Formato: "1 sim, 2 não, 3 sim".')
        return 1
    data, decisoes = arquivos_do_conselho(a.data)
    print(f"Conselho de {data}{' (simulação, nada gravado)' if a.simular else ''}:")
    erro = 0
    for n in sorted(resp):
        if n not in decisoes:
            print(f"   decisão {n} não existe nesse Conselho (tem: "
                  f"{', '.join(map(str, sorted(decisoes)))})")
            erro = 1
            continue
        print(registrar(decisoes[n], resp[n], a.nota, a.simular))
    faltam = sorted(set(decisoes) - set(resp))
    if faltam:
        print(f"   sem resposta: {', '.join(map(str, faltam))} "
              f"(sai da fila sozinha depois de 2 dias)")
    return erro


if __name__ == "__main__":
    sys.exit(main())
