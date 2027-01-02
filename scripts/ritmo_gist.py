#!/usr/bin/env python3
"""Leva os números de HOJE das duas lojas para um gist secreto, que o widget
"Lojas Fast" do iPhone do Rodrigo lê.

Por que existe (16/12/2026): o widget só via o dia anterior, porque o painel
fica criptografado no repositório público. O Rodrigo escolheu "Usa o link
secreto": a cada refresh de hora em hora, este passo grava ~15 números por loja
num gist secreto. Nada de cliente, profissional ou telefone; só vendas,
atendimentos, meta e ritmo. Nenhum número entra no repositório.

Roda DEPOIS do refresh (cofre aberto) e ANTES de "Fechar cofre".
Precisa de dois Secrets do repositório, criados pelo Rodrigo:
  GIST_TOKEN  chave do GitHub só com permissão de gist
  GIST_ID     o código do gist secreto (fica mascarado no log)
Sem eles, o passo só avisa e sai sem erro: o refresh segue normal.

Uso:
  python scripts/ritmo_gist.py            # monta e envia
  python scripts/ritmo_gist.py --mostrar  # só mostra o que seria enviado (PC)
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOJAS = [("Escova", RAIZ / "data" / "dashboard_data.json"),
         ("Spa", RAIZ / "data" / "spa" / "dashboard_data.json")]
ARQUIVO = "ritmo.json"


def _num(v):
    return round(float(v), 2) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def resumo_loja(nome, caminho):
    """~15 números de uma loja. Só valores agregados, sem nome de ninguém."""
    d = json.loads(caminho.read_text(encoding="utf-8"))
    abas = d.get("abas") or {}
    dia = abas.get("diario") or {}
    mes = abas.get("mensal") or {}
    kd, km = dia.get("kpis") or {}, mes.get("kpis") or {}
    pace = kd.get("pace_intraday") or {}
    md, mm = dia.get("meta") or {}, mes.get("meta") or {}
    return {
        "nome": nome,
        "data": kd.get("data"),
        "hora": pace.get("hora_atual_str"),
        "opera": pace.get("opera_hoje"),
        "hoje": _num(kd.get("caixa")),
        "atend": _num(kd.get("atend_fin")),
        "ticket": _num(kd.get("ticket_medio")),
        "meta_dia": _num(pace.get("meta_dia") or md.get("meta")),
        "esperado": _num(pace.get("meta_esperada_agora")),
        "ritmo_pct": _num(pace.get("pace_ratio_pct")),
        "proj_dia": _num(pace.get("projecao_dia")),
        "mes": _num(mm.get("realizado") if mm.get("realizado") is not None else km.get("caixa")),
        "meta_mes": _num(mm.get("meta")),
        "pct_mes": _num(mm.get("pct")),
        "proj_mes": _num(mm.get("projecao")),
        "falta_mes": _num(mm.get("falta")),
        "precisa_dia": _num(mm.get("necessario_dia")),
    }


def montar():
    lojas, at = [], None
    for nome, caminho in LOJAS:
        if not caminho.exists():
            print(f"[ritmo_gist] {nome}: painel não encontrado (cofre fechado?)")
            continue
        try:
            lojas.append(resumo_loja(nome, caminho))
            if at is None:
                at = json.loads(caminho.read_text(encoding="utf-8")).get("gerado_em")
        except Exception as e:  # um painel quebrado não derruba o outro
            print(f"[ritmo_gist] {nome}: não li o painel ({type(e).__name__})")
    return {"v": 1, "at": at, "lojas": lojas}


def enviar(conteudo, token, gist_id):
    corpo = json.dumps({"files": {ARQUIVO: {"content": json.dumps(conteudo, ensure_ascii=False)}}}).encode()
    req = urllib.request.Request(
        f"https://api.github.com/gists/{gist_id}", data=corpo, method="PATCH",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "fast-refresh"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def main():
    conteudo = montar()
    if "--mostrar" in sys.argv:
        print(json.dumps(conteudo, ensure_ascii=False, indent=2))
        return 0
    token, gist_id = os.environ.get("GIST_TOKEN", ""), os.environ.get("GIST_ID", "")
    if not token or not gist_id:
        print("::notice::ritmo_gist: GIST_TOKEN ou GIST_ID não configurado; widget segue com o dia anterior")
        return 0
    if not conteudo["lojas"]:
        print("::warning::ritmo_gist: nenhuma loja lida; gist não atualizado")
        return 1
    try:
        st = enviar(conteudo, token, gist_id)
        print(f"[ritmo_gist] ok · {len(conteudo['lojas'])} loja(s) · HTTP {st}")
        return 0
    except urllib.error.HTTPError as e:
        # 401/403 = chave errada ou sem permissão de gist; 404 = gist não achado
        print(f"::warning::ritmo_gist: GitHub respondeu HTTP {e.code}; gist não atualizado")
        return 1
    except Exception as e:
        print(f"::warning::ritmo_gist: falhou ({type(e).__name__}); gist não atualizado")
        return 1


if __name__ == "__main__":
    sys.exit(main())
