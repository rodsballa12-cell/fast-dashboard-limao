#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Confere, por loja e por dia, se o parabens de aniversario saiu (Rodrigo, 05/12/2026).

O parabens e rotina da RECEPCAO, pela pagina recepcao.html: ela abre o WhatsApp
com o texto pronto e toca "Marcar como enviada". Esse toque vai para o registro
compartilhado (planilha do Google via Apps Script, Secrets FAST_RECEPCAO_SYNC_URL
e FAST_RECEPCAO_SYNC_TOKEN), com a chave "<loja>|aniv|<nome da cliente>".

Este script cruza esse registro com os aniversariantes de cada dia (base do
Trinks, data/<loja>/clientes_detalhes.json, cofre aberto) e grava SO NUMEROS,
sem nome de cliente, em data/aniversarios_conferencia.json (repo publico).

Conta como "mensagem registrada" o toque feito de 7 dias antes ate 1 dia depois
do aniversario (a pagina mostra a cliente 30 dias antes, e a mensagem de "esta
chegando" vale). O que ele NAO ve: a conversa do WhatsApp em si. Mensagem
mandada sem o toque em "Marcar como enviada" aparece aqui como nao enviada.

Roda no refresh do GitHub (logo depois da pagina da recepcao). Nada e enviado.
Uso: python3 scripts/conferir_aniversarios.py [--dias 7]
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import sys
import urllib.parse
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from recepcao_gerar import _base  # noqa: E402  (mesma base que a pagina mostra)

BRT = dt.timezone(dt.timedelta(hours=-3))
SAIDA = REPO / "data" / "aniversarios_conferencia.json"
LOJAS = {"escova": "", "spa": "spa/"}


def _norm(s: str) -> str:
    return " ".join(str(s or "").split()).casefold()


def ler_registro() -> tuple:
    url = os.environ.get("FAST_RECEPCAO_SYNC_URL", "").strip()
    tok = os.environ.get("FAST_RECEPCAO_SYNC_TOKEN", "").strip()
    if not url or not tok:
        return None, "registro compartilhado nao configurado (faltam os Secrets do sync)"
    sep = "&" if "?" in url else "?"
    try:
        with urllib.request.urlopen(url + sep + "token=" + urllib.parse.quote(tok), timeout=40) as r:
            j = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return None, f"falha ao ler o registro: {type(e).__name__}"
    if not j or not j.get("ok"):
        return None, "o registro respondeu sem ok"
    return j.get("registros") or {}, ""


def _quando(rec: dict):
    try:
        return dt.datetime.fromisoformat(str(rec.get("t")).replace("Z", "+00:00")).astimezone(BRT)
    except Exception:  # noqa: BLE001
        return None


def conferir(dias: int) -> dict:
    hoje = dt.datetime.now(BRT).date()
    registros, erro = ler_registro()
    saida = {"gerado_em": dt.datetime.now(BRT).isoformat(timespec="minutes"),
             "registro_ok": registros is not None, "registro_erro": erro,
             "regra": "aniversariante conta como atendida se a recepcao marcou 'enviada' de 7 dias antes a 1 dia depois",
             "lojas": {}}
    # toques de aniversario por loja e cliente (o mais recente, sem os desfeitos)
    toques = {u: {} for u in LOJAS}
    quem = {}
    for k, rec in (registros or {}).items():
        partes = str(k).split("|", 2)
        if len(partes) != 3 or partes[1] != "aniv" or partes[0] not in LOJAS or rec.get("x"):
            continue
        q = _quando(rec)
        if q:
            toques[partes[0]][_norm(partes[2])] = q
            if rec.get("por"):
                quem[rec["por"]] = quem.get(rec["por"], 0) + 1
    for u, sub in LOJAS.items():
        base = _base(sub)
        if not base:
            saida["lojas"][u] = {"erro": "base de clientes ausente (cofre fechado?)"}
            continue
        linhas = []
        for i in range(dias, -1, -1):  # do mais antigo para hoje
            d = hoje - dt.timedelta(days=i)
            ddmm = d.strftime("%d/%m")
            aniv = [c for c in base if c.get("a") == ddmm]
            com_tel = [c for c in aniv if c.get("t")]
            env = 0
            for c in aniv:
                q = toques[u].get(_norm(c["n"]))
                if q and d - dt.timedelta(days=7) <= q.date() <= d + dt.timedelta(days=1):
                    env += 1
            if registros is None:  # sem registro nao ha como saber: None, nunca zero
                env = None
            linhas.append({"data": d.isoformat(), "aniversariantes": len(aniv), "com_telefone": len(com_tel),
                           "marcadas_enviadas": env, "sem_registro": None if env is None else len(aniv) - env,
                           "dia_em_curso": d == hoje})
        fechados = [x for x in linhas if not x["dia_em_curso"]]
        tot = sum(x["aniversariantes"] for x in fechados)
        envs = None if registros is None else sum(x["marcadas_enviadas"] for x in fechados)
        tel = sum(x["com_telefone"] for x in fechados)
        dias_zero = None if registros is None else sum(
            1 for x in fechados if x["aniversariantes"] and not x["marcadas_enviadas"])
        saida["lojas"][u] = {
            "dias": linhas,
            "periodo": {"de": fechados[0]["data"] if fechados else None, "ate": fechados[-1]["data"] if fechados else None,
                        "aniversariantes": tot, "com_telefone": tel, "marcadas_enviadas": envs,
                        "pct_enviadas": round(100 * envs / tot) if tot and envs is not None else None,
                        "pct_sobre_com_telefone": round(100 * envs / tel) if tel and envs is not None else None,
                        "dias_com_aniversariante_e_nenhum_envio": dias_zero},
            "ultimo_toque_de_aniversario": max(toques[u].values()).isoformat(timespec="minutes") if toques[u] else None,
        }
    saida["marcado_por"] = dict(sorted(quem.items(), key=lambda kv: -kv[1]))
    return saida


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dias", type=int, default=7, help="dias fechados para tras (padrao 7)")
    ap.add_argument("--nomes", metavar="AAAA-MM-DD", nargs="?", const="ontem",
                    help="so imprime na tela os aniversariantes do dia (padrao ontem), por loja, com telefone; "
                         "nao grava nada. Uso do agente de atendimento no PC (cofre aberto)")
    a = ap.parse_args()
    if a.nomes:
        hoje = dt.datetime.now(BRT).date()
        d = hoje - dt.timedelta(days=1) if a.nomes == "ontem" else dt.date.fromisoformat(a.nomes)
        for u, sub in LOJAS.items():
            aniv = [c for c in _base(sub) if c.get("a") == d.strftime("%d/%m")]
            print(f"== {u} · {d.strftime('%d/%m')} · {len(aniv)} aniversariante(s)")
            for c in aniv:
                print(f"   {c['n']} · {c.get('t') or 'sem telefone'}")
        return
    s = conferir(a.dias)
    SAIDA.write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[aniversarios] registro_ok={s['registro_ok']} {s['registro_erro']}")
    for u, x in s["lojas"].items():
        if x.get("erro"):
            print(f"[aniversarios] {u}: {x['erro']}")
            continue
        p = x["periodo"]
        print(f"[aniversarios] {u}: {p['marcadas_enviadas']}/{p['aniversariantes']} marcadas "
              f"({p['pct_enviadas']}%) de {p['de']} a {p['ate']}")


if __name__ == "__main__":
    main()
