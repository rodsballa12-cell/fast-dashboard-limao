#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tranca a lista de candidatos as vagas para a aba "Vagas" da pagina da recepcao (22/12/2026).

Le a lista privada (OneDrive, fora do repositorio, tem telefone):
  ...\\Franquia - FAST\\Claude\\Pessoas\\vagas_candidatos.json
Grava, CIFRADO com a senha da recepcao (FAST_RECEPCAO_SENHA):
  data/recepcao_vagas.json.enc

Formato da lista:
  {"lido_ate": "2026-12-22T12:00",
   "candidatos": [{"loja": "escova"|"spa", "vaga", "nome", "tel", "canal", "primeiro": "AAAA-MM-DD",
                   "exp", "status", "qual": 1-3, "id"}]}
Status aceitos: os de STATUS. Duplicado (mesmo telefone ou mesmo id na mesma loja) fica uma vez so.
Nada e enviado a ninguem: a pagina so abre o WhatsApp para a recepcao mandar.

Uso:  python scripts/recepcao_vagas.py              (so grava o arquivo trancado)
      python scripts/recepcao_vagas.py --publicar   (grava, commita so ele e envia)
      python scripts/recepcao_vagas.py --teste      (confere a montagem, sem gravar)
"""
import datetime
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

ENTRADA = pathlib.Path.home() / "OneDrive" / "Franquia - FAST" / "Claude" / "Pessoas" / "vagas_candidatos.json"
SAIDA = "data/recepcao_vagas.json.enc"
CAMPOS = ("loja", "vaga", "nome", "tel", "canal", "primeiro", "exp", "status", "qual", "id")
STATUS = ("contratada", "chamada para entrevista", "respondida", "sem resposta da loja", "desistiu")


def montar(entrada: dict) -> dict:
    if not entrada.get("lido_ate"):
        sys.exit("[vagas] ERRO: falta 'lido_ate' (ate quando as conversas foram lidas)")
    try:
        datetime.datetime.fromisoformat(entrada["lido_ate"])
    except ValueError:
        sys.exit(f"[vagas] ERRO: 'lido_ate' fora do formato AAAA-MM-DDTHH:MM: {entrada['lido_ate']!r}")
    if not entrada.get("candidatos"):
        sys.exit("[vagas] ERRO: lista sem candidatos; nada gravado (evita apagar a aba)")
    saida = {"lido_ate": entrada["lido_ate"], "escova": [], "spa": []}
    vistos = set()
    for c in entrada.get("candidatos") or []:
        x = {k: str(c.get(k) or "").strip()[:300] for k in CAMPOS}
        if x["loja"] not in ("escova", "spa"):
            sys.exit(f"[vagas] ERRO: loja invalida em {x['nome']!r}: {x['loja']!r}")
        if x["primeiro"] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["primeiro"]):
            sys.exit(f"[vagas] ERRO: 'primeiro' fora do formato AAAA-MM-DD em {x['nome']!r}: {x['primeiro']!r}")
        if x["status"] not in STATUS:
            sys.exit(f"[vagas] ERRO: status invalido em {x['nome']!r}: {x['status']!r}")
        dig = re.sub(r"\D", "", x["tel"])[-9:]
        chaves = {(x["loja"], "t", dig)} if dig else set()
        if x["id"]:
            chaves.add((x["loja"], "i", x["id"]))
        if chaves & vistos:
            continue
        vistos |= chaves
        x["qual"] = int(x["qual"] or 1)
        saida[x["loja"]].append(x)
    for loja in ("escova", "spa"):  # mais qualificados primeiro; dentro disso, mais recentes (sem data no fim)
        saida[loja].sort(key=lambda x: x["primeiro"], reverse=True)
        saida[loja].sort(key=lambda x: -x["qual"])
    return saida


def git(*args):
    subprocess.run(["git", *args], cwd=REPO, check=True)


def _teste():
    e = {"lido_ate": "2026-12-22T12:00", "candidatos": [
        {"loja": "spa", "nome": "A", "tel": "+55 11 91234-5678", "status": "respondida", "primeiro": "2026-12-01"},
        {"loja": "spa", "nome": "A de novo", "tel": "11 91234-5678", "status": "respondida"},
        {"loja": "spa", "nome": "B", "tel": "", "status": "respondida", "primeiro": "2026-12-10", "qual": 1},
        {"loja": "escova", "nome": "C", "tel": "", "status": "desistiu", "qual": 3}]}
    s = montar(e)
    assert [x["nome"] for x in s["spa"]] == ["B", "A"], s["spa"]  # duplicado saiu; mais recente antes
    assert s["escova"][0]["qual"] == 3
    print("[vagas] teste ok")


def main() -> int:
    if "--teste" in sys.argv:
        _teste()
        return 0
    from cofre import cifrar
    from recepcao_gerar import senha
    s = senha()
    if not s:
        sys.exit("[vagas] ERRO: falta FAST_RECEPCAO_SENHA")
    saida = montar(json.loads(ENTRADA.read_text(encoding="utf-8-sig")))
    (REPO / SAIDA).write_bytes(cifrar(json.dumps(saida, ensure_ascii=False).encode("utf-8"), s))
    print(f"[vagas] gravado: {len(saida['escova'])} da Escova, {len(saida['spa'])} do Spa, lido ate {saida['lido_ate']}")
    if "--publicar" in sys.argv:
        git("add", SAIDA)
        git("commit", "-m", "recepcao: candidatos as vagas (cifrado)", "--", SAIDA)
        git("pull", "--rebase", "--autostash")
        git("push")
        print("[vagas] enviado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
