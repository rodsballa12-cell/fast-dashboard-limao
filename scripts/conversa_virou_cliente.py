#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Conversa de anuncio que virou cliente no Trinks, por loja (Rodrigo, 05/12/2026: "2 sim").

A Meta nao entrega o telefone de quem conversou pelo anuncio. Quem ve o telefone
e o agente de atendimento que ja le o WhatsApp das duas lojas todo dia (tarefa do
PC, roteiro em docs/rotinas/recepcao_crm_whatsapp.md, Passo 7). Ele anota cada
conversa que CHEGOU POR ANUNCIO numa lista privada, no OneDrive (fora do repo):

  ...\\Claude\\Marketing\\Atendimento_DMs\\Funil\\conversas_anuncio.json
  {"lido_ate": "2026-12-05T03:00",
   "escova": [{"telefone": "11 9xxxx-xxxx", "data": "2026-12-04", "campanha": "PLASTICA"}],
   "spa":    [...]}

Este script cruza esse telefone com a base de clientes da loja e com as vendas
do Trinks (arquivos de cofre: rode depois de `python scripts/cofre.py abrir`)
e grava SO NUMEROS, sem telefone nem nome, em data/conversa_cliente.json (repo
publico). O Mapa de Campanhas le daqui o indicador "Conversa que virou cliente".

Regra: a conversa vira cliente quando a mesma pessoa tem VENDA no Trinks da loja
do dia da conversa ate 30 dias depois. "Nova" = nunca tinha comprado na loja
antes da conversa. Conversa com menos de 30 dias ainda pode virar: entra como
"em aberto", nunca como perdida. Nada e enviado a cliente.

Uso:  python scripts/conversa_virou_cliente.py            (grava data/conversa_cliente.json)
      python scripts/conversa_virou_cliente.py --entrada <arquivo.json>
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
BRT = dt.timezone(dt.timedelta(hours=-3))
ENTRADA = (pathlib.Path.home() / "OneDrive" / "Franquia - FAST" / "Claude" / "Marketing"
           / "Atendimento_DMs" / "Funil" / "conversas_anuncio.json")
SAIDA = REPO / "data" / "conversa_cliente.json"
LOJAS = {"escova": "", "spa": "spa/"}
PRAZO = 30   # dias para a conversa virar venda
JANELA = 30  # conversas dos ultimos 30 dias entram no placar


def _chave_tel(t) -> str:
    """DDD + numero (10 ou 11 digitos), sem o 55. Vazio se nao der para casar."""
    d = re.sub(r"\D", "", str(t or ""))
    if d.startswith("55") and len(d) in (12, 13):
        d = d[2:]
    if len(d) == 11 and d[2] == "9":
        return d
    if len(d) == 10:  # celular antigo sem o 9: acrescenta para casar com o cadastro novo
        return d[:2] + "9" + d[2:] if d[2] in "6789" else d
    return ""


def _json(p: pathlib.Path):
    if not p.exists():
        return None
    j = json.loads(p.read_text(encoding="utf-8"))
    return j.get("payload", j) if isinstance(j, dict) and "payload" in j else j


def _telefones_da_det(det: dict) -> list:
    t = (det or {}).get("telefone")
    if isinstance(t, list):
        return t
    tels = (det or {}).get("telefones") or []
    out = [t] if t else []
    for x in tels if isinstance(tels, list) else []:
        out.append(f"{x.get('ddd', '')}{x.get('telefone', '')}" if isinstance(x, dict) else x)
    return out


def base_da_loja(sub: str):
    """{chave_tel: id do cliente} e {id: [datas de venda]}; None se o cofre estiver fechado."""
    det = _json(REPO / "data" / sub / "clientes_detalhes.json")
    ano = _json(REPO / "data" / sub / "transacoes_ano_cache.json")
    if det is None or ano is None:
        return None, None
    mes = _json(REPO / "data" / sub / "transacoes_mes_cache.json") or []
    por_tel = {}
    for cid, d in (det or {}).items():
        for t in _telefones_da_det(d):
            k = _chave_tel(t)
            if k:
                por_tel.setdefault(k, str(cid))
    vendas, vistos = {}, set()
    for t in list(ano or []) + list(mes or []):
        cid = (t.get("cliente") or {}).get("id")
        q = str(t.get("dataReferencia") or t.get("dataHora") or "")[:10]
        if cid is None or len(q) != 10 or float(t.get("totalPagar") or 0) <= 0:
            continue
        uid = (t.get("id"), str(cid), q)
        if uid in vistos:  # o mes corrente pode estar nos dois caches
            continue
        vistos.add(uid)
        vendas.setdefault(str(cid), []).append(dt.date.fromisoformat(q))
    return por_tel, vendas


def cruzar(entrada: dict, hoje: dt.date) -> dict:
    saida = {"gerado_em": dt.datetime.now(BRT).isoformat(timespec="minutes"),
             "lido_ate": entrada.get("lido_ate"),
             "regra": f"conversa de anuncio vira cliente quando a mesma pessoa tem venda no Trinks da loja "
                      f"em ate {PRAZO} dias; conversas dos ultimos {JANELA} dias",
             "lojas": {}}
    for loja, sub in LOJAS.items():
        por_tel, vendas = base_da_loja(sub)
        if por_tel is None:
            saida["lojas"][loja] = {"erro": "base do Trinks ausente (cofre fechado?)"}
            continue
        ini = hoje - dt.timedelta(days=JANELA)
        conv, vistos = [], set()
        for c in entrada.get(loja) or []:
            try:
                d = dt.date.fromisoformat(str(c.get("data"))[:10])
            except ValueError:
                continue
            k = _chave_tel(c.get("telefone"))
            if not (ini <= d <= hoje) or (k, d) in vistos:
                continue
            vistos.add((k, d))
            conv.append((k, d, str(c.get("campanha") or "sem campanha").strip()[:40]))
        tot = {"conversas": 0, "sem_telefone": 0, "ja_cadastradas": 0, "viraram_cliente": 0,
               "novas": 0, "ja_clientes": 0, "em_aberto": 0, "dias_ate_venda": []}
        camp = {}
        for k, d, cp in conv:
            tot["conversas"] += 1
            pc = camp.setdefault(cp, {"conversas": 0, "viraram_cliente": 0})
            pc["conversas"] += 1
            if not k:
                tot["sem_telefone"] += 1
                continue
            cid = por_tel.get(k)
            datas = sorted(vendas.get(cid, [])) if cid else []
            if cid:
                tot["ja_cadastradas"] += 1
            depois = [x for x in datas if d <= x <= d + dt.timedelta(days=PRAZO)]
            if depois:
                tot["viraram_cliente"] += 1
                pc["viraram_cliente"] += 1
                tot["dias_ate_venda"].append((depois[0] - d).days)
                if any(x < d for x in datas):
                    tot["ja_clientes"] += 1
                else:
                    tot["novas"] += 1
            elif (hoje - d).days < PRAZO:
                tot["em_aberto"] += 1
        dias = sorted(tot.pop("dias_ate_venda"))
        desde = min((d for _, d, _ in conv), default=None)
        base = tot["conversas"] - tot["sem_telefone"]
        saida["lojas"][loja] = {
            **tot,
            "pct_viraram": round(100 * tot["viraram_cliente"] / base, 1) if base else None,
            "dias_ate_venda_mediana": dias[len(dias) // 2] if dias else None,
            "por_campanha": dict(sorted(camp.items(), key=lambda kv: -kv[1]["conversas"])),
            "desde": desde.isoformat() if desde else None,
            "completo": bool(desde) and (hoje - desde).days >= JANELA,
        }
    return saida


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--entrada", type=pathlib.Path, default=ENTRADA)
    a = ap.parse_args()
    if not a.entrada.exists():
        sys.exit(f"[conversa_cliente] lista de conversas de anuncio nao encontrada: {a.entrada}")
    entrada = json.loads(a.entrada.read_text(encoding="utf-8"))
    out = cruzar(entrada, dt.datetime.now(BRT).date())
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for loja, r in out["lojas"].items():
        if "erro" in r:
            print(f"[conversa_cliente] {loja}: {r['erro']}")
        else:
            print(f"[conversa_cliente] {loja}: {r['viraram_cliente']}/{r['conversas']} viraram cliente "
                  f"({r['pct_viraram']}%) · novas {r['novas']} · em aberto {r['em_aberto']}")
    print(f"[conversa_cliente] gravado {SAIDA.relative_to(REPO)} (so numeros)")


if __name__ == "__main__":
    main()
