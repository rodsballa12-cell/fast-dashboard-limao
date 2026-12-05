#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lista, por loja e por grupo, quem a pagina da recepcao mandou contatar (Rodrigo, 05/12/2026).

E o ponto de partida da conferencia diaria do CRM das recepcoes
(docs/rotinas/recepcao_crm_whatsapp.md): o agente de atendimento do PC pega esta
lista, abre a conversa de cada cliente no WhatsApp da loja e confere se a
recepcao mandou a mensagem, e com que qualidade.

Grupos (os mesmos blocos da pagina recepcao.html):
  aniv     aniversario ontem                       janela: 7 dias antes ate 1 depois
  pos      atendida ontem (pos-venda)               janela: ate 2 dias depois
  renovar  pacote com 1 sessao ou menos            janela: ultimos 14 dias
  poucos   pacote com 2 sessoes                     janela: ultimos 14 dias
  resg     sumida ha 30+ dias (as primeiras da fila) janela: ultimos 7 dias
  ret15    retoque entre 15 e 25 dias (Escova)      janela: ultimos 10 dias
  retatr   retoque entre 26 e 60 dias (Escova)      janela: ultimos 10 dias
  retpkg   2+ retoques avulsos: oferecer pacote     janela: ultimos 14 dias
  conv     conversa para resolver hoje              janela: ate 1 dia depois

So IMPRIME na tela (tem nome e telefone de cliente). Nao grava nada, nao manda nada.
Precisa do cofre aberto no PC (python scripts/cofre.py abrir) e da senha da
recepcao em .cofre/chaves.env para os pacotes e as conversas.

Uso:  python scripts/conferir_recepcao.py            (as duas lojas)
      python scripts/conferir_recepcao.py --loja spa
"""
import argparse
import datetime as dt
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from recepcao_gerar import UNIDADES, _base, recorte, senha  # noqa: E402

BRT = dt.timezone(dt.timedelta(hours=-3))
LIMITE = {"resg": 20, "ret15": 15, "retatr": 15, "retpkg": 15}  # o resto da fila fica para os dias seguintes
JANELA = {"aniv": "7 dias antes ate 1 depois do aniversario", "pos": "ate 2 dias depois do atendimento",
          "renovar": "ultimos 14 dias", "poucos": "ultimos 14 dias", "resg": "ultimos 7 dias",
          "ret15": "ultimos 10 dias", "retatr": "ultimos 10 dias", "retpkg": "ultimos 14 dias",
          "conv": "ate 1 dia depois"}
NOME = {"aniv": "Aniversario ontem", "pos": "Pos-venda (atendidas ontem)", "renovar": "Pacote acabando (1 sessao ou menos)",
        "poucos": "Pacote com 2 sessoes", "resg": "Clientes sumidas (30+ dias)", "ret15": "Retoque 15-25 dias",
        "retatr": "Retoque atrasado 26-60 dias", "retpkg": "Oferecer pacote de retoque", "conv": "Conversas para resolver"}


def _cofre_recepcao(rel: str):
    f = REPO / rel
    s = senha()
    if not f.exists() or not s:
        return None
    try:
        from cofre import decifrar
        return json.loads(decifrar(f.read_bytes(), s).decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def grupos(u: str) -> dict:
    sub = "" if u == "escova" else "spa/"
    p = REPO / UNIDADES[u]
    if not p.exists():
        return {"_erro": f"{UNIDADES[u]} ausente: rode python scripts/cofre.py abrir"}
    d = json.loads(p.read_text(encoding="utf-8"))
    r = recorte(d, sub)
    ontem = dt.datetime.now(BRT).date() - dt.timedelta(days=1)
    g = {}
    g["aniv"] = [{"cliente": c["n"], "telefone": c.get("t", ""), "info": "aniversario " + c["a"]}
                 for c in _base(sub) if c.get("a") == ontem.strftime("%d/%m")]
    g["pos"] = [{"cliente": x["cliente"], "telefone": x.get("telefone", ""), "info": "atendida em " + x.get("dia", "")}
                for x in r.get("ontem", []) if x.get("dia") == ontem.isoformat()]
    pac = (_cofre_recepcao("data/recepcao_pacotes.json.enc") or {}).get(u)
    if pac is None:
        g["renovar"] = g["poucos"] = None  # sem o arquivo ou sem a senha: "nao sei", nunca lista vazia
    else:
        g["renovar"], g["poucos"] = [], []
        for x in pac:
            tot = sum(it.get("restante", 0) for it in x.get("itens", []))
            item = {"cliente": x["cliente"], "telefone": x.get("telefone", ""), "info": f"{x['pacote']} · faltam {tot}"}
            if tot <= 1:
                g["renovar"].append(item)
            elif tot == 2:
                g["poucos"].append(item)
    g["resg"] = [{"cliente": x["cliente"], "telefone": x.get("telefone", ""), "info": f"{x.get('dias_sem_vir')} dias sem vir"}
                 for x in r.get("resgate", []) if (x.get("dias_sem_vir") or 0) >= 30]
    ret = r.get("retoque") or {}
    if u == "escova":
        g["ret15"] = [{"cliente": x["cliente"], "telefone": x.get("telefone", ""), "info": f"ultimo retoque ha {x['dias']} dias"} for x in ret.get("lembrar", [])]
        g["retatr"] = [{"cliente": x["cliente"], "telefone": x.get("telefone", ""), "info": f"ultimo retoque ha {x['dias']} dias"} for x in ret.get("atrasadas", [])]
        g["retpkg"] = [{"cliente": x["cliente"], "telefone": x.get("telefone", ""), "info": f"{x['n']} retoques avulsos"} for x in ret.get("pacote", [])]
    conv = _cofre_recepcao("data/recepcao_conversas.json.enc")
    g["conv"] = None if conv is None else [
        {"cliente": x.get("nome", ""), "telefone": "", "info": f"{x.get('canal', '')} · {x.get('assunto', '')}"} for x in conv.get(u, [])]
    return g


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--loja", choices=list(UNIDADES), help="so uma loja (padrao: as duas)")
    a = ap.parse_args()
    ontem = (dt.datetime.now(BRT).date() - dt.timedelta(days=1)).strftime("%d/%m")
    print(f"Conferencia do CRM das recepcoes · referencia: ontem ({ontem})")
    for u in ([a.loja] if a.loja else list(UNIDADES)):
        g = grupos(u)
        print(f"\n#################### {u.upper()} ####################")
        if "_erro" in g:
            print("  ERRO:", g["_erro"])
            continue
        for k, itens in g.items():
            if itens is None:
                print(f"\n== {k} · {NOME[k]}: SEM DADO (arquivo do cofre da recepcao ausente ou sem senha)")
                continue
            lim = LIMITE.get(k)
            mostra = itens[:lim] if lim else itens
            extra = f" (conferir as {lim} primeiras de {len(itens)})" if lim and len(itens) > lim else ""
            print(f"\n== {k} · {NOME[k]} · {len(itens)} na lista{extra} · mensagem conta se: {JANELA[k]}")
            for x in mostra:
                print(f"   {x['cliente']} · {x.get('telefone') or 'sem telefone'} · {x['info']}")


if __name__ == "__main__":
    main()
