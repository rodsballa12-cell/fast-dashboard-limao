#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lista unica da aba Stone: "o que pede explicacao" + "em aberto", com possiveis pares (15/12/2026).

Antes eram dois cards: os riscos que o stone_processor classifica sozinho e a lista que o Rodrigo
confere a mao (stone_em_aberto.json). Aqui viram UMA lista, uma linha por pendencia, e cada linha
traz os pares possiveis do outro lado (Trinks x Stone), com a forca e o motivo.

Lados: T = o Trinks diz que recebeu e a Stone nao mostra. S = a Stone mostra e o Trinks nao tem venda.
P = o processador ja propos um par ("confirmar"); aqui ele ganha uma outra leitura se houver uma mais forte.

Forca do par: forte = o sobrenome de quem pagou bate com os clientes; media = mesmo valor no mesmo dia
(ou quase); fraca = mesmo valor em dias diferentes. Nunca decide: so sugere.
"""
from __future__ import annotations

import sys
import unicodedata
from datetime import date
from itertools import combinations

LADO = {  # grupo da lista conferida a mao -> lado
    "Pix sem crédito na Stone nem na XP": "T",
    "Cartão no Trinks sem venda na Stone": "T",
    "Aguardando a Stone": "S",
    "Crédito ou venda na Stone sem venda no Trinks": "S",
    "Cobrança da Stone sem venda no Trinks": "S",
}
COMUNS = {"silva", "santos", "oliveira", "souza", "sousa", "pereira", "costa", "ferreira", "rodrigues", "almeida", "lima",
          "alves", "gomes", "martins", "araujo", "ribeiro", "carvalho", "melo", "barbosa", "cardoso", "rocha", "dias", "nascimento"}
ORDEM = {"risco": 0, "controle": 1, "aberto": 2, "confirmar": 3}
FORCA = {"forte": 3, "média": 2, "fraca": 1}


def _sa(t) -> str:
    s = unicodedata.normalize("NFD", str(t or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def _nm(t):
    w = [x for x in _sa(t).split() if len(x) >= 3]
    return (w[0], w[-1]) if len(w) >= 2 else None  # nome de uma palavra so nao identifica ninguem


def _d(x):
    return date.fromisoformat(str(x)[:10])


def _dias(a, b) -> int:
    return abs((_d(a) - _d(b)).days)


def _brl(v) -> str:
    return "R$ " + f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _dm(d) -> str:
    return f"{str(d)[8:10]}/{str(d)[5:7]}"


def _txt(it) -> str:
    return f"{(it.get('cliente') or '?').strip()} {_brl(it['valor'])} {_dm(it['data'])}"


def _sobrenome(a, b) -> bool:
    na, nb = _nm(a), _nm(b)
    return bool(na and nb and na[1] == nb[1] and na[1] not in COMUNS)  # "Silva" nao prova nada


def _pares(s, pool, limite=3):
    """Conjuntos do outro lado que podem pagar a cobranca `s`. Itens do pool: dict com data, valor, cliente, _ref."""
    out = []
    pool = [t for t in pool if t.get("via") == s.get("via")]  # Pix com Pix, cartao com cartao
    for t in pool:  # 1 para 1
        dd = _dias(s["data"], t["data"])
        if dd <= 7 and abs(s["valor"] - t["valor"]) <= 0.01:
            nm_s, nm_t = _nm(s.get("cliente")), _nm(t.get("cliente"))
            nome_inteiro = len(_sa(s.get("cliente")).split()) >= 2 and len(_sa(t.get("cliente")).split()) >= 2
            if nm_s and nm_t and nm_s == nm_t and nome_inteiro and dd <= 3 and nm_s[1] not in COMUNS:
                f, m = "forte", "mesmo nome de quem pagou"
            elif nm_s and nm_t and nm_s == nm_t and nome_inteiro and dd <= 3:
                f, m = "média", "mesmo nome de quem pagou (sobrenome comum)"
            elif _sobrenome(s.get("cliente"), t.get("cliente")) and dd <= 3:
                f, m = "média", "mesmo valor e mesmo sobrenome"
            elif dd <= 1:
                f, m = "média", "mesmo valor, dia vizinho"
            else:
                f, m = "fraca", f"mesmo valor, {dd} dias de diferença"
            out.append({"forca": f, "motivo": m, "itens": [t]})
    perto = sorted((t for t in pool if _dias(s["data"], t["data"]) <= 1), key=lambda t: _dias(s["data"], t["data"]))[:25]  # teto: C(n,3) explode
    for k in (2, 3):  # 2 ou 3 vendas pagas num Pix so
        for c in combinations(perto, k):
            if abs(sum(x["valor"] for x in c) - s["valor"]) <= 0.01:
                todos = all(_sobrenome(s.get("cliente"), x.get("cliente")) for x in c)
                algum = any(_sobrenome(s.get("cliente"), x.get("cliente")) for x in c)
                f = "forte" if todos else "média"
                m = (f"{k} vendas somam o valor, todas com o sobrenome de quem pagou" if todos
                     else f"{k} vendas somam o valor no mesmo dia" + (", uma com o sobrenome de quem pagou" if algum else ""))
                out.append({"forca": f, "motivo": m, "itens": list(c)})
    out.sort(key=lambda x: (-FORCA[x["forca"]], len(x["itens"])))
    if out and FORCA[out[0]["forca"]] > 1:
        out = [x for x in out if FORCA[x["forca"]] > 1]  # a fraca some quando ha melhor
    return out[:limite] if limite else out


def _chave_baixa(r):
    if r["nivel"] == "confirmar" and r.get("stone_itens"):
        return (r["stone_itens"][0]["data"], round(float(r["stone_itens"][0]["valor"]), 2), _sa(r["stone_itens"][0].get("origem")))
    return (r["data"], round(float(r["valor"]), 2), _sa(r["cliente"]))


def montar(riscos_itens: list, ledger_itens: list, baixas: list | None = None) -> list:
    """Uma linha por pendencia, com `possiveis` (pares sugeridos) e, nas linhas P, `alternativa`."""
    rows = []
    for k, i in enumerate(riscos_itens or []):
        nv = i["nivel"]
        r = {"id": f"p{k}", "nivel": nv, "lado": {"risco": "T", "controle": "S", "confirmar": "P"}[nv],
             "data": str(i["data"])[:10], "hora": "", "valor": float(i["valor"]),
             "grupo": {"risco": "Pix ou transferência no Trinks sem dinheiro na Stone", "controle": "Pix na Stone sem venda no Trinks",
                       "confirmar": "Pix provável de venda(s) do Trinks"}[nv],
             "texto": i["pergunta"], "quem": "Recepção", "origem": "painel", "nota": "", "possiveis": [], "via": "pix"}
        if nv == "risco":
            r["cliente"] = i.get("trinks") or "?"
        elif nv == "controle":
            r["cliente"] = i.get("stone") or "?"
        else:
            r["cliente"] = i.get("stone") or "?"
            r["trinks_itens"] = [dict(x, data=str(x["data"])[:10]) for x in i["trinks_itens"]]
            r["stone_itens"] = [dict(x, data=str(x["data"])[:10]) for x in i["stone_itens"]]
            r["quem"] = "Recepção (confirmar sim ou não)"
        rows.append(r)

    orfas = []  # baixa antes de juntar a lista manual: o item manual da linha baixada reaparece sozinho, nao some junto
    for b in baixas or []:  # resposta do Rodrigo a uma linha do painel: bate/resolvido some, nao_bate fica com a nota
        chave = (b["data"], round(float(b["valor"]), 2), _sa(b["cliente"]))
        alvo = None if chave[2] in ("", "?") else next((r for r in rows if r["nivel"] == b["nivel"] and _chave_baixa(r) == chave), None)
        if alvo is None:
            orfas.append(b)  # a baixa nao achou linha: nome/valor/data digitado diferente, ou o item ja saiu do painel
            continue
        if b["tipo"] == "nao_bate":
            if "não bate" not in alvo["nota"]:
                alvo["nota"] = (alvo["nota"] + f" Conferido à mão em {b['em']}: não bate.").strip()
        else:
            rows.remove(alvo)
    if orfas:
        print(f"[stone] AVISO: {len(orfas)} baixa(s) sem linha no painel (confira data, valor e nome): " + "; ".join(f"{b['data']} R$ {b['valor']} {b['cliente']}" for b in orfas))

    def chaves(r):  # (data, valor, primeiro nome) de tudo que a linha do painel representa
        its = (r.get("trinks_itens", []) + r.get("stone_itens", [])) or [{"data": r["data"], "valor": r["valor"], "cliente": r["cliente"]}]
        return [(str(x["data"])[:10], round(float(x["valor"]), 2), _nm(x.get("cliente") or x.get("origem")), "pix") for x in its]

    for k, i in enumerate(ledger_itens or []):
        chave = (i["data"], round(float(i["valor"]), 2), _nm(i.get("cliente")), i["via"])
        dono = next((r for r in rows if chave[2] and chave in chaves(r)), None)  # cliente vazio nunca funde
        extra = f" Par provável: {i['par']}." if i.get("tipo") == "par_provavel" and i.get("par") else ""
        if dono:  # a mesma coisa que o painel ja listava: junta, nao duplica
            dono["nota"] = (dono["nota"] + f" Conferido à mão: {i['o_que']}{extra}").strip()
            if dono["nivel"] != "confirmar":
                dono["quem"] = i["quem"]
            dono["hora"] = dono["hora"] or i["hora"]
            continue
        rows.append({"id": f"m{k}", "nivel": "aberto", "lado": LADO.get(i["grupo"], "?"), "data": i["data"], "hora": i["hora"],
                     "valor": float(i["valor"]), "cliente": i.get("cliente") or "", "grupo": i["grupo"], "texto": i["o_que"] + extra,
                     "quem": i["quem"], "origem": "manual", "nota": "", "possiveis": [], "via": i["via"]})

    t_pool, s_pool = [], []  # cada item guarda em _ref a linha de onde veio
    for r in rows:
        if r["lado"] == "T":
            t_pool.append({"data": r["data"], "valor": r["valor"], "cliente": r["cliente"], "via": r["via"], "_ref": (r["id"], 0)})
        elif r["lado"] == "S":
            s_pool.append({"data": r["data"], "valor": r["valor"], "cliente": r["cliente"], "via": r["via"], "_ref": (r["id"], 0)})
        else:
            t_pool += [dict(x, via="pix", _ref=(r["id"], n)) for n, x in enumerate(r["trinks_itens"])]
            s_pool += [dict(x, cliente=x.get("origem"), via="pix", _ref=(r["id"], n)) for n, x in enumerate(r["stone_itens"])]

    def ref_txt(its):
        return [_txt(x) for x in its]

    cache = {}  # pares de cada cobranca contra o pool inteiro, calculados uma vez so

    def pares_de(s):
        if s["_ref"] not in cache:
            cache[s["_ref"]] = _pares(s, t_pool, limite=None)
        return cache[s["_ref"]]

    for r in rows:
        if r["lado"] == "S":  # a cobranca procura as vendas do Trinks que a pagam
            s = next(x for x in s_pool if x["_ref"][0] == r["id"])
            for p in _pares(s, [t for t in t_pool if t["_ref"][0] != r["id"]]):  # limite 3 aqui: so exibe
                r["possiveis"].append({"forca": p["forca"], "motivo": p["motivo"], "com": ref_txt(p["itens"])})
        elif r["lado"] == "T":  # a venda procura as cobrancas que a pagam
            me = next(x for x in t_pool if x["_ref"][0] == r["id"])
            for s in s_pool:
                if s["_ref"][0] == r["id"]:
                    continue
                for p in pares_de(s):
                    if any(it["_ref"] == me["_ref"] for it in p["itens"]):
                        outras = [x for x in p["itens"] if x["_ref"] != me["_ref"]]
                        r["possiveis"].append({"forca": p["forca"],
                                               "motivo": p["motivo"] + (f"; junto com {', '.join(ref_txt(outras))}" if outras else ""),
                                               "com": [_txt(s) + " (Stone)"]})
            r["possiveis"].sort(key=lambda x: -FORCA[x["forca"]])
            r["possiveis"] = r["possiveis"][:3]
        else:  # P: o painel ja propos um par; mostra uma leitura mais forte, se existir
            soma_own = sum(x["valor"] for x in r["trinks_itens"])
            todos_own = bool(r["stone_itens"]) and all(_sobrenome(r["stone_itens"][0].get("origem"), x.get("cliente")) for x in r["trinks_itens"])
            if r["stone_itens"] and not todos_own:
                for n in range(len(r["stone_itens"])):
                    s = next(x for x in s_pool if x["_ref"] == (r["id"], n))
                    forte = [p for p in _pares(s, [t for t in t_pool if t["_ref"][0] != r["id"]])
                             if p["forca"] == "forte" and abs(sum(x["valor"] for x in p["itens"]) - soma_own) <= 0.01]
                    if forte:
                        r["alternativa"] = {"forca": "forte", "motivo": forte[0]["motivo"], "com": ref_txt(forte[0]["itens"])}
                        break
    rows.sort(key=lambda r: (ORDEM[r["nivel"]], -r["valor"]))
    return rows


def resumo(rows: list) -> dict:
    out = {}
    for nv in ("risco", "controle", "aberto", "confirmar"):
        xs = [r for r in rows if r["nivel"] == nv]
        out[nv + "_n"], out[nv + "_v"] = len(xs), round(sum(r["valor"] for r in xs), 2)
    out["com_par_n"] = sum(1 for r in rows if r["possiveis"] or r.get("alternativa"))
    return out


def _teste() -> None:
    risco = [{"nivel": "risco", "data": "2026-12-02", "valor": 149.0, "trinks": n, "pergunta": "?"}
             for n in ("Leandro Ferrari", "Fernanda P M Ferrari", "Ana Paula Monteiro")]
    conf = [{"nivel": "confirmar", "data": "2026-12-02", "valor": 298.0, "trinks": "lucas ferron", "stone": "FERNANDA POCHECA M FERRARI",
             "pergunta": "?", "trinks_itens": [{"cliente": "lucas ferron", "valor": 298.0, "data": "2026-12-09"}],
             "stone_itens": [{"origem": "FERNANDA POCHECA M FERRARI", "valor": 298.0, "data": "2026-12-02"}]}]
    manual = [{"grupo": "Pix sem crédito na Stone nem na XP", "data": "2026-12-09", "hora": "08:40", "valor": 298.0,
               "cliente": "lucas ferron", "o_que": "Sem crédito.", "quem": "Recepção do Spa", "tipo": "aberto", "via": "pix"},
              {"grupo": "Cartão no Trinks sem venda na Stone", "data": "2026-12-01", "hora": "08:27", "valor": 599.0,
               "cliente": "Daniely", "o_que": "Sem venda.", "quem": "Rodrigo", "tipo": "aberto", "via": "cartao"}]
    rows = montar(risco + conf, manual)
    bx = [{"tipo": "resolvido", "nivel": "risco", "data": "2026-12-02", "valor": 149.0, "cliente": "Ana Paula Monteiro", "em": "15/12"},
          {"tipo": "nao_bate", "nivel": "confirmar", "data": "2026-12-02", "valor": 298.0, "cliente": "FERNANDA POCHECA M FERRARI", "em": "15/12"}]
    rb = montar(risco + conf, manual, bx)
    assert not any(r["cliente"] == "Ana Paula Monteiro" for r in rb) and len(rb) == len(rows) - 1
    assert "não bate" in next(r for r in rb if r["lado"] == "P")["nota"]
    p = next(r for r in rows if r["lado"] == "P")
    assert p["alternativa"]["forca"] == "forte" and len(p["alternativa"]["com"]) == 2, p   # os dois Ferrari
    assert "Conferido à mão" in p["nota"], p                                              # o lucas manual juntou no par
    t = {r["cliente"]: r for r in rows if r["lado"] == "T"}
    assert t["Leandro Ferrari"]["possiveis"][0]["forca"] == "forte", t["Leandro Ferrari"]
    assert not t["Ana Paula Monteiro"]["possiveis"] or t["Ana Paula Monteiro"]["possiveis"][0]["forca"] != "forte"
    assert any(r["origem"] == "manual" and r["valor"] == 599.0 and not r["possiveis"] for r in rows)
    assert len(rows) == 3 + 1 + 1, len(rows)  # 3 riscos + 1 par + o 599 (o lucas manual foi juntado ao par)
    print("ok")


if __name__ == "__main__":
    _teste() if "--teste" in sys.argv else print(__doc__)
