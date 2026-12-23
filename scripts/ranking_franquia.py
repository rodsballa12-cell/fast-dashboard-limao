# -*- coding: utf-8 -*-
"""Guarda a posição do Limão no ranking de lojas que a franqueadora solta no
grupo "Avisos Unidades - Regional Érica Damasceno" (planilha .xlsx).

Cada planilha vira um retrato em data/ranking_franquia.json (arquivo do cofre):
posição e valor do Limão em cada indicador, total de lojas e o valor da rede.
A aba Rankings do painel desenha a evolução a partir daí.

Uso:
  python scripts/ranking_franquia.py <planilha.xlsx> --enviado 2026-12-15 [--marca escova|spa]

O mesmo mês pode ter vários retratos (parciais da semana + o fechado); a chave
é marca + mês + data de envio, então rodar de novo a mesma planilha não duplica.
"""
import argparse, json, re, sys, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import openpyxl

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "data" / "ranking_franquia.json"
BRT = timezone(timedelta(hours=-3))
MESES = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
         "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().lower()


def numero(v):
    """'R$ 136,14' -> 136.14 · '4,5%' -> 4.5 · 'NA' -> None."""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").replace("\xa0", " ").replace("R$", "").replace("%", "").strip()
    if not s or s.upper() == "NA":
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


assert numero("R$\xa0136,14") == 136.14 and numero("-16,9%") == -16.9 and numero("NA") is None


def ler(xlsx):
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    capa = " ".join(str(c) for r in wb.worksheets[0].iter_rows(max_row=10, values_only=True) for c in r if c)
    # Escova escreve "dez/2026"; Spa escreve "Dezembro · 2026".
    m = re.search(r"\b(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-z]*\W{1,4}(\d{4})", norm(capa))
    if not m:
        sys.exit(f"Nao achei o mes na capa: {capa[:120]!r}")
    mes = f"{m.group(2)}-{MESES[m.group(1)]:02d}"
    parcial = "andamento" in norm(capa)

    # A aba Resumo traz, numa linha só, o % de cada loja e da REDE em cada indicador
    # de mix; as abas de cada indicador trazem só a posição.
    abas, rede = {}, {}  # aba -> (cabecalho, {nome normalizado: linha}, total de lojas)
    for ws in wb.worksheets[1:]:
        cab, total, linhas = None, 0, {}
        for row in ws.iter_rows(values_only=True):
            if row and row[0] == "#":
                cab = [str(c or "") for c in row]
                continue
            if cab is None or len(row) < 3:
                continue
            if "rede" in (norm(row[0]), norm(row[2])):  # Escova: col C; Spa: col A
                rede = {norm(cab[i]): numero(row[i]) for i in range(3, len(cab)) if cab[i]}
                continue
            if isinstance(row[0], (int, float)):
                total += 1
            if row[2] and isinstance(row[0], (int, float)):  # so linha de loja (com posicao)
                linhas.setdefault(norm(row[2]), row)
        abas[ws.title] = (cab, linhas, total)
    return mes, parcial, abas, rede


def extrair(abas, rede, casa):
    """Indicadores de uma loja. casa(nome normalizado) -> bool diz qual linha é a loja."""
    def linha(aba):
        achou = [r for n, r in abas[aba][1].items() if casa(n)]
        if len(achou) > 1:  # duas lojas com o mesmo trecho no nome: melhor parar que misturar
            raise ValueError(f"o nome casa com {len(achou)} lojas na aba {aba}: {[r[2] for r in achou]}")
        return achou[0] if achou else None
    resumo = next((a for a in abas if norm(a) == "resumo"), None)
    r0 = linha(resumo) if resumo else None
    nosso = {norm(c): numero(r0[i]) for i, c in enumerate(abas[resumo][0]) if i >= 3 and c} if r0 else {}
    indicadores = {}
    for aba, (cab, _, total) in abas.items():
        if aba == resumo:
            continue
        achou = linha(aba)
        col = norm(cab[-1]) if cab and len(cab) > 3 and cab[-1] not in ("", "Tabela") else None
        indicadores[aba] = {
            # posicao None = a loja nao entrou no ranking daquele indicador
            # (ex.: Premium Repair sem venda; SSS de loja sem ano anterior).
            "posicao": int(achou[0]) if achou and isinstance(achou[0], (int, float)) else None,
            "total": total,
            "valor": numero(achou[len(cab) - 1]) if achou and col else None,
            "valor_rede": rede.get(col) if col else None,
        }
    # Retoque, Produto e Pacote: o % de cada um vem do Resumo.
    for aba, col in (("Retoque", "% fast retoque"), ("Produto", "% produto"), ("Pacote", "% pacote"),
                     ("Pacotes", "% pacote"), ("Vale Presente", "% vale presente")):
        if aba in indicadores and indicadores[aba]["valor"] is None:
            indicadores[aba]["valor"] = nosso.get(col)
            indicadores[aba]["valor_rede"] = rede.get(col)
    return indicadores


def mediana(v):
    v = sorted(v)
    return None if not v else (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2)


assert mediana([3, 1, 2]) == 2 and mediana([4, 1, 2, 3]) == 2.5 and mediana([]) is None


def benchmarks(abas, rede, nosso, cfg):
    """Loja de referência (vizinha que abriu junto) e a turma de lojas novas, lidas da
    mesma planilha. Só posição e valor que a franquia publicou; a turma vira mediana."""
    if not cfg:
        return None
    out = {}
    ref = cfg.get("referencia") or {}
    if ref.get("busca"):
        try:
            ind = extrair(abas, rede, lambda n: norm(ref["busca"]) in n)
        except ValueError as e:
            print(f"   AVISO referencia {ref['busca']!r}: {e} - ficou de fora")
            ind = {}
        if any(v["posicao"] is not None for v in ind.values()):
            out["referencia"] = {"nome": ref.get("nome", ref["busca"]), "indicadores":
                                 {k: {"posicao": v["posicao"], "valor": v["valor"]} for k, v in ind.items()}}
    # turma = lojas que abriram logo depois de nos; regiao = vizinhas (Zona Norte, 23/12/2026)
    for chave in ("turma", "regiao"):
        g = grupo(abas, rede, nosso, cfg.get(chave))
        if g:
            out[chave] = g
    return out or None


def grupo(abas, rede, nosso, cfg):
    """Mediana de um grupo de lojas (nomes exatos da planilha) e a nossa colocação nele."""
    turma = cfg or {}
    membros, nao_achadas, nomes = [], [], []
    for t in dict.fromkeys(turma.get("lojas", [])):  # sem repetir loja listada duas vezes
        m = extrair(abas, rede, lambda n, t=norm(t): n == t)
        if any(v["posicao"] is not None for v in m.values()):
            membros.append(m)
            nomes.append(t)
        else:
            nao_achadas.append(t)
    if membros:
        ind = {}
        for k, v in nosso.items():
            com = [m[k] for m in membros if k in m and m[k]["posicao"] is not None]
            pos = [x["posicao"] for x in com]
            # valor so das lojas com posicao: mediana e n falam do mesmo grupo
            val = [x["valor"] for x in com if x["valor"] is not None]
            ind[k] = {
                "mediana_posicao": mediana(pos), "mediana_valor": mediana(val), "n": len(pos),
                # nossa colocacao dentro da turma (1 = melhor), contando o Limao junto
                "nossa_posicao": sum(1 for p in pos if p < v["posicao"]) + 1 if v["posicao"] is not None and pos else None,
            }
        out = {"nome": turma.get("nome", "grupo"), "n": len(membros), "nao_achadas": nao_achadas, "indicadores": ind}
        if len(membros) <= 10:  # grupo pequeno (vizinhas): guarda loja a loja para a tabela do painel
            out["lojas"] = [{"nome": t, "indicadores": {k: {"posicao": v["posicao"], "valor": v["valor"]} for k, v in m.items()}}
                            for t, m in zip(nomes, membros)]
        return out
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--enviado", required=True, help="data em que a planilha foi postada no grupo (AAAA-MM-DD)")
    ap.add_argument("--marca", default="escova", choices=["escova", "spa"])
    a = ap.parse_args()
    datetime.strptime(a.enviado, "%Y-%m-%d")

    mes, parcial, abas, rede = ler(a.xlsx)
    ind = extrair(abas, rede, lambda n: "limao" in n)
    cfg = json.loads((RAIZ / "data" / "config.json").read_text(encoding="utf-8")).get("ranking_benchmarks", {})
    bench = benchmarks(abas, rede, ind, cfg.get(a.marca))
    parcial = parcial or a.enviado[:7] == mes  # capa do Spa nao diz "em andamento"
    if all(v["posicao"] is None for v in ind.values()):
        sys.exit("O Limao nao aparece em nenhuma aba: planilha de outra marca ou o nome mudou.")

    base = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {"retratos": []}
    chave = (a.marca, mes, a.enviado)
    base["retratos"] = [r for r in base["retratos"] if (r["marca"], r["mes"], r["enviado"]) != chave]
    base["retratos"].append({"marca": a.marca, "mes": mes, "enviado": a.enviado,
                             "parcial": parcial, "indicadores": ind, **({"benchmarks": bench} if bench else {})})
    base["retratos"].sort(key=lambda r: (r["marca"], r["mes"], r["enviado"]))
    base["gerado_em"] = datetime.now(BRT).isoformat(timespec="seconds")
    SAIDA.write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ranking] {a.marca} {mes} ({'parcial' if parcial else 'fechado'}) enviado {a.enviado}:")
    for k, v in ind.items():
        print(f"   {k:16} {v['posicao'] or '-':>4} de {v['total']:<4} valor {v['valor']}  rede {v['valor_rede']}")
    if bench:
        r = bench.get("referencia")
        print(f"   referencia: {r['nome'] if r else 'NAO ACHEI na planilha'} · turma: {bench['turma']['n'] if 'turma' in bench else 0} lojas · regiao: {bench['regiao']['n'] if 'regiao' in bench else 0} lojas")
    elif cfg.get(a.marca):
        print("   AVISO: nenhum benchmark achado na planilha (nomes mudaram?)")


if __name__ == "__main__":
    main()
