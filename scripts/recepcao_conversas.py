#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tranca as "Conversas para resolver hoje" para a pagina da recepcao.

Le a lista privada (OneDrive, fora do repositorio):
  ...\\Atendimento_DMs\\Funil\\casos_recepcao.json
Grava, CIFRADO com a senha da recepcao:
  data/recepcao_conversas.json.enc

So passam os campos da lista CAMPOS. Telefone, e-mail e CPF derrubam a gravacao.
Nada e enviado a cliente.

Formato da lista:
  {"lido_ate": "2026-12-04T14:00", "placar": {"semana": "...", "escova": "...", "spa": "..."},
   "escova": [{"id","nome","canal","quando","tipo","assunto","fazer","resposta","quem"}], "spa": [...]}

Uso:  python scripts/recepcao_conversas.py              (so grava o arquivo trancado)
      python scripts/recepcao_conversas.py --publicar   (grava, commita so ele e envia)
"""
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

ENTRADA = (pathlib.Path.home() / "OneDrive" / "Franquia - FAST" / "Claude" / "Marketing"
           / "Atendimento_DMs" / "Funil" / "casos_recepcao.json")
SAIDA = "data/recepcao_conversas.json.enc"
CAMPOS = ("id", "nome", "canal", "quando", "tipo", "assunto", "fazer", "resposta", "quem")
MAXIMO = 10  # por loja
PESSOAL = re.compile(r"\d{4,5}[-\s]?\d{4}\b|\d{3}\.\d{3}\.\d{3}|[\w.+-]+@[\w-]+\.\w")


def montar(entrada: dict) -> dict:
    if not entrada.get("lido_ate"):
        sys.exit("[conversas] ERRO: falta 'lido_ate' (ate quando as conversas foram lidas)")
    saida = {"lido_ate": entrada["lido_ate"], "placar": entrada.get("placar") or {}, "fora": {}}
    for loja in ("escova", "spa"):
        casos = []
        for c in (entrada.get(loja) or [])[:MAXIMO]:
            if not c.get("id") or not c.get("fazer"):
                sys.exit(f"[conversas] ERRO: caso da loja {loja} sem 'id' ou sem 'fazer'")
            limpo = {k: str(c.get(k) or "")[:300] for k in CAMPOS}
            limpo["nome"] = (limpo["nome"].split() or [""])[0]  # so o primeiro nome
            if PESSOAL.search(" ".join(limpo.values())):
                sys.exit(f"[conversas] ERRO: caso {c['id']} tem telefone, CPF ou e-mail; retire antes")
            casos.append(limpo)
        saida[loja] = casos
        saida["fora"][loja] = max(0, len(entrada.get(loja) or []) - MAXIMO)  # a pagina avisa o que nao coube
    return saida


def git(*args):
    subprocess.run(["git", *args], cwd=REPO, check=True)


def main() -> int:
    from cofre import cifrar
    from recepcao_gerar import senha
    s = senha()
    if not s:
        sys.exit("[conversas] ERRO: falta FAST_RECEPCAO_SENHA")
    saida = montar(json.loads(ENTRADA.read_text(encoding="utf-8-sig")))
    (REPO / SAIDA).write_bytes(cifrar(json.dumps(saida, ensure_ascii=False).encode("utf-8"), s))
    print(f"[conversas] gravado: {len(saida['escova'])} da Escova, {len(saida['spa'])} do Spa, lido ate {saida['lido_ate']}")
    if "--publicar" in sys.argv:
        git("add", SAIDA)
        git("commit", "-m", "recepcao: conversas do dia (cifrado)", "--", SAIDA)
        git("pull", "--rebase", "--autostash")
        git("push")
        print("[conversas] enviado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
