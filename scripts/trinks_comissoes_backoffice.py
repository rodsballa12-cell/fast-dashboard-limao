#!/usr/bin/env python3
"""Relatório de comissões OFICIAL do Trinks (BackOffice) → data/trinks_comissoes.json.

REGRA (Rodrigo, 02/12/2026): comissão oficial = Trinks BackOffice → Comissão →
"Relatório de comissões" (trinks.com/BackOffice/Comissao/Relatorio), coluna
"Total a Pagar" por profissional e mês. É o número que o Lucas usa para pagar.
O cálculo serviço × tabela (comissao_quinzena.py) fica só como reconstrução.

A API pública não tem esse relatório: o script entra no painel com Playwright,
filtra por "Data de Pagamento/Estorno" no período, todos os profissionais, e lê
a tabela aberta por profissional (o botão "Exportar" baixa o Excel, guardado
cru no cofre para conferência).

Credenciais (GitHub → Settings → Secrets → Actions), por unidade:
    TRINKS_PAINEL_USUARIO_ESCOVA / TRINKS_PAINEL_SENHA_ESCOVA
    TRINKS_PAINEL_USUARIO_SPA    / TRINKS_PAINEL_SENHA_SPA
Opcional, se o mesmo login enxerga as duas lojas:
    TRINKS_PAINEL_ESTABELECIMENTO_<UNIDADE>  (trecho do nome na troca de loja)

Uso:
    python scripts/trinks_comissoes_backoffice.py --unidade escova --ini 2026-07-01 --fim 2026-12-01
    python scripts/trinks_comissoes_backoffice.py --unidade spa --debug
--debug grava print + HTML de cada tela em /tmp/trinks_com_* (o workflow sobe
como artefato). Sem credencial ou sem achar a tabela, sai com erro (exit 1):
falha tem de aparecer vermelha no GitHub, não "sucesso" silencioso como o
scraper antigo fazia.
"""
import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "data" / "trinks_comissoes.json"
BRUTO = RAIZ / "data" / "trinks_comissoes_export"
URL_REL = "https://www.trinks.com/BackOffice/Comissao/Relatorio"
MESES = {"janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
         "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}


def num_br(s):
    s = re.sub(r"[^\d,.\-]", "", str(s or ""))
    if not s or s in ("-", ","):
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def dump(page, nome, debug):
    if not debug:
        return
    base = Path("/tmp") / f"trinks_com_{nome}"
    try:
        page.screenshot(path=str(base) + ".png", full_page=True)
        Path(str(base) + ".html").write_text(page.content(), encoding="utf-8")
        print(f"[debug] {base}.png / .html · url {page.url}")
    except Exception as e:  # noqa: BLE001
        print(f"[debug] dump falhou: {e}")


def login(page, usuario, senha, debug):
    page.goto(URL_REL, timeout=60000)
    page.wait_for_load_state("networkidle", timeout=60000)
    dump(page, "01_antes_login", debug)
    if "Comissao/Relatorio" in page.url and page.locator("text=Relatório de comissões").count():
        return  # sessão já válida
    page.locator("input[type='email'], input[name*='mail' i], input[name*='login' i], "
                 "input[name*='usuario' i], input[id*='mail' i]").first.fill(usuario, timeout=20000)
    page.locator("input[type='password']").first.fill(senha, timeout=10000)
    try:
        page.locator("button[type='submit'], input[type='submit'], button:has-text('Entrar'), "
                     "a:has-text('Entrar')").first.click(timeout=8000)
    except Exception:  # noqa: BLE001
        page.keyboard.press("Enter")
    page.wait_for_load_state("networkidle", timeout=60000)
    dump(page, "02_pos_login", debug)


def trocar_loja(page, trecho, debug):
    if not trecho or trecho.lower() in page.locator("body").inner_text().lower()[:3000]:
        return
    try:
        page.locator("header, nav").locator("select, [class*='estabelec' i], [class*='unidade' i]").first.click(timeout=8000)
        page.locator(f"text={trecho}").first.click(timeout=8000)
        page.wait_for_load_state("networkidle", timeout=60000)
    except Exception as e:  # noqa: BLE001
        print(f"[aviso] não consegui trocar para a loja '{trecho}': {e}")
    dump(page, "03_loja", debug)


def filtrar(page, ini, fim, debug):
    page.goto(URL_REL, timeout=60000)
    page.wait_for_load_state("networkidle", timeout=60000)
    # tipo de data: "Data de Pagamento/Estorno"
    try:
        sel = page.locator("select").filter(has_text="Pagamento").first
        sel.select_option(label=re.compile("Pagamento", re.I), timeout=5000)
    except Exception:  # noqa: BLE001
        pass
    campos = []
    for d in page.locator("input").all():
        try:
            if re.match(r"\d{2}/\d{2}/\d{4}$", (d.input_value(timeout=1000) or "").strip()):
                campos.append(d)
        except Exception:  # noqa: BLE001
            continue
    if len(campos) < 2:
        dump(page, "04_sem_campos_data", True)
        raise RuntimeError("não achei os dois campos de data do filtro")
    for campo, d in zip(campos[:2], (ini, fim)):
        campo.fill(d.strftime("%d/%m/%Y"))
    # profissional = todos (se houver opção)
    try:
        page.locator("select").filter(has_text="Todos").first.select_option(label=re.compile("Todos", re.I))
    except Exception:  # noqa: BLE001
        pass
    page.locator("button:has-text('Filtrar'), input[value='Filtrar'], a:has-text('Filtrar')").first.click(timeout=10000)
    page.wait_for_load_state("networkidle", timeout=120000)
    dump(page, "05_filtrado", debug)


def exportar(page, unidade, ini, fim, debug):
    """Baixa o Excel do botão Exportar (bruto, para conferência). Opcional."""
    try:
        page.locator("text=Exportar").first.click(timeout=8000)
        with page.expect_download(timeout=60000) as dl:
            page.locator("text=/Excel|xls/i").first.click(timeout=8000)
        BRUTO.mkdir(parents=True, exist_ok=True)
        alvo = BRUTO / f"{unidade}_{ini:%Y%m%d}_{fim:%Y%m%d}{Path(dl.value.suggested_filename).suffix or '.xlsx'}"
        dl.value.save_as(str(alvo))
        print(f"[export] {alvo.name}")
    except Exception as e:  # noqa: BLE001
        print(f"[aviso] export não baixou ({e}); sigo com a tabela da tela")
        dump(page, "06_export_falhou", debug)


def ler_tabela(page, debug):
    """Linhas da tabela por profissional: abre o 'Resumo do profissional' se
    existir; senão lê a tabela da tela (mês → profissional). Devolve
    [{mes:'YYYY-MM', profissional, valor, total_a_pagar, valor_comissao}]."""
    try:
        page.locator("text=Resumo do profissional").first.click(timeout=5000)
        page.wait_for_load_state("networkidle", timeout=60000)
        dump(page, "07_resumo_prof", debug)
    except Exception:  # noqa: BLE001
        pass
    # expande os meses (setas da tabela)
    for seta in page.locator("table tr td:first-child >> text=/\\d{4}/").all()[:24]:
        try:
            seta.click(timeout=2000)
        except Exception:  # noqa: BLE001
            pass
    page.wait_for_load_state("networkidle", timeout=60000)
    dump(page, "08_tabela", debug)
    linhas, mes_atual = [], None
    for tabela in page.locator("table").all():
        cab = [c.strip().lower() for c in tabela.locator("th").all_inner_texts()]
        if not any("total a pagar" in c for c in cab):
            continue
        i_tot = next(i for i, c in enumerate(cab) if "total a pagar" in c)
        i_com = next((i for i, c in enumerate(cab) if "valor comiss" in c), None)
        i_val = next((i for i, c in enumerate(cab) if c == "valor"), None)
        for tr in tabela.locator("tbody tr").all():
            cel = [c.strip() for c in tr.locator("td").all_inner_texts()]
            if not cel:
                continue
            rot = cel[0]
            m = re.match(r"(\w+)\s*/\s*(\d{4})", rot.lower())
            if m and m.group(1) in MESES:
                mes_atual = f"{m.group(2)}-{MESES[m.group(1)]:02d}"
                continue
            if rot.lower().startswith("total") or not mes_atual or len(cel) <= i_tot:
                continue
            linhas.append({"mes": mes_atual, "profissional": rot,
                           "valor": num_br(cel[i_val]) if i_val is not None and len(cel) > i_val else None,
                           "valor_comissao": num_br(cel[i_com]) if i_com is not None and len(cel) > i_com else None,
                           "total_a_pagar": num_br(cel[i_tot])})
    return linhas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unidade", required=True, choices=["escova", "spa"])
    hoje = date.today()
    ap.add_argument("--ini", default=(hoje.replace(day=1) - timedelta(days=62)).replace(day=1).isoformat())
    ap.add_argument("--fim", default=hoje.isoformat())
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    u = a.unidade.upper()
    usuario, senha = os.environ.get(f"TRINKS_PAINEL_USUARIO_{u}"), os.environ.get(f"TRINKS_PAINEL_SENHA_{u}")
    if not usuario or not senha:
        print(f"[erro] faltam os secrets TRINKS_PAINEL_USUARIO_{u} / TRINKS_PAINEL_SENHA_{u} no GitHub")
        return 1
    ini, fim = date.fromisoformat(a.ini), date.fromisoformat(a.fim)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=["--no-sandbox"])
        try:
            page = b.new_context(locale="pt-BR", accept_downloads=True).new_page()
            login(page, usuario, senha, a.debug)
            trocar_loja(page, os.environ.get(f"TRINKS_PAINEL_ESTABELECIMENTO_{u}"), a.debug)
            filtrar(page, ini, fim, a.debug)
            exportar(page, a.unidade, ini, fim, a.debug)
            linhas = ler_tabela(page, a.debug)
        except Exception as e:  # noqa: BLE001
            print(f"[erro] {type(e).__name__}: {e}")
            try:
                dump(page, "99_erro", True)
            except Exception:  # noqa: BLE001
                pass
            return 1
        finally:
            b.close()
    if not linhas:
        print("[erro] tabela do relatório sem linhas por profissional — ver dumps (rodar com --debug)")
        return 1
    dados = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {}
    bloco = dados.setdefault(a.unidade, {})
    por_mes = {}
    for l in linhas:
        por_mes.setdefault(l["mes"], {})[l["profissional"]] = {k: l[k] for k in ("valor", "valor_comissao", "total_a_pagar")}
    for mes, profs in por_mes.items():
        bloco[mes] = {"_fonte": f"Trinks BackOffice · Relatório de comissões · data de pagamento {ini:%d/%m/%Y} a {fim:%d/%m/%Y}",
                      "_lido_em": datetime.now().isoformat(timespec="seconds"),
                      "total_a_pagar": round(sum((v["total_a_pagar"] or 0) for v in profs.values()), 2),
                      "profissionais": profs}
        print(f"[ok] {a.unidade} {mes}: {len(profs)} profissionais · total a pagar R$ {bloco[mes]['total_a_pagar']:,.2f}")
    dados["_regra"] = "Comissão oficial = Trinks BackOffice → Relatório de comissões, 'Total a Pagar' (Rodrigo 02/12/2026)."
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
