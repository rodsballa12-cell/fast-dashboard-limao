#!/usr/bin/env python3
"""Sonda SO DE LEITURA (03/12/2026): a chave do usuario do sistema le as conversas?

O log e PUBLICO: imprime apenas contagens e codigos de erro. Nunca nome, texto,
id de conversa ou token. So GET, nada e respondido nem marcado como lido.
"""
import os
import requests

API = "https://graph.facebook.com/v20.0"
TOKEN = (os.environ.get("META_ACCESS_TOKEN") or "").strip()
PAGINA = "1177609485429072"          # Fast Escova Limao (data/config.json)
IG = "17841439811993335"
ANUNCIOS = "act_1310973560614050"


def get(caminho, token, **params):
    params["access_token"] = token
    try:
        d = requests.get(f"{API}/{caminho}", params=params, timeout=40).json()
    except Exception as e:
        return None, type(e).__name__
    if "error" in d:
        e = d["error"]
        return None, f"erro {e.get('code')}/{e.get('error_subcode', '-')}"
    return d, None


def main():
    _, err = get(IG, TOKEN, fields="id")
    print("Instagram da Escova:", err or "alcanca")
    _, err = get(ANUNCIOS, TOKEN, fields="id")
    print("Conta de anuncios da Escova:", err or "alcanca")
    pag, err = get(PAGINA, TOKEN, fields="access_token")
    tk = (pag or {}).get("access_token")
    if not tk:
        print("Chave da pagina:", err or "nao veio")
        return
    for plataforma in ("messenger", "instagram"):
        d, err = get(f"{PAGINA}/conversations", tk, platform=plataforma,
                     fields="updated_time", limit=25)
        if err:
            print(f"Conversas {plataforma}: {err}")
            continue
        datas = sorted(c.get("updated_time", "")[:10] for c in d.get("data", []))
        mais = " (ha mais)" if d.get("paging", {}).get("next") else ""
        recente = datas[-1] if datas else "-"
        print(f"Conversas {plataforma}: {len(datas)} na primeira pagina{mais}; mais recente {recente}")


if __name__ == "__main__":
    main()
