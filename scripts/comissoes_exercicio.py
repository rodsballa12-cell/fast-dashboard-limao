# -*- coding: utf-8 -*-
"""Exercício de comissões para a conversa Rodrigo × Lucas: por profissional e
por quinzena, o que o Trinks diz que era devido × o que foi pago por Pix.

POR QUE EXISTE (02/12/2026)
A primeira versão deste Excel (feita à mão numa sessão de 02/12) separava a
produção de quem estava na casa numa aba "Desligadas" e os Pix dessas pessoas
numa aba "Pagos sem cadastro". Motivo: no Trinks a VENDA e a AGENDA usam números
de cadastro diferentes para a mesma profissional, e a lista de profissionais só
tinha os da agenda. Resultado: pagamento visível no extrato da XP que não
aparecia na aba da profissional. Aqui o nome de cada cadastro vem da agenda
(mesma lógica de scripts/conciliacao_comissoes.py) e cada Pix cai na aba da
pessoa.

REGRAS
- Devido: serviço executado × taxa da categoria (data/comissoes.json; Spa 25%).
  Sessão de pacote entra pelo preço de tabela. Data = data de referência da venda.
- Quinzenas (Rodrigo 02/12/2026): 1ª = dia 1 a 15, paga dia 16; 2ª = dia 16 ao
  fim, paga dia 1º do mês seguinte.
- Pago: Pix da conta XP marcados como comissão, Pix da Stone do Spa para quem
  produziu e Pix "A classificar" para quem produziu.
- Cada Pix vai para uma quinzena pela data: dia 1–5 → 2ª do mês anterior;
  dia 14–20 → 1ª do mês; dia 28–31 → 2ª do mês (calendário antigo); o resto é
  marcado "fora do calendário" e vai para a quinzena mais próxima.

Uso:  python scripts/comissoes_exercicio.py          → grava um Excel novo na pasta Claude
Nome de pessoa só existe no Excel (OneDrive), nunca no repositório.
"""
import collections
import datetime as dt
import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conciliacao_comissoes as cc  # noqa: E402

RAIZ = cc.RAIZ
ANTERIOR_GLOB = "Conciliacao_Comissoes_Trinks_x_Pago_*.xlsx"
FONTE = "Montserrat"
AZUL, CINZA, VERDE, VERM = "1F3864", "5B6568", "047857", "B91C1C"


def q_de(d: dt.date) -> str:
    return f"{d:%Y-%m}-Q{1 if d.day <= 15 else 2}"


def q_periodo(q: str) -> str:
    return ("01–15/" if q.endswith("Q1") else "16–fim/") + q[5:7]


def q_anterior(q: str) -> str:
    y, m, n = int(q[:4]), int(q[5:7]), q[-1]
    if n == "2":
        return f"{y}-{m:02d}-Q1"
    m -= 1
    if m == 0:
        y, m = y - 1, 12
    return f"{y}-{m:02d}-Q2"


def q_do_pix(d: dt.date):
    """Quinzena que o Pix paga, e a regra usada."""
    if d.day <= 5:
        return q_anterior(f"{d:%Y-%m}-Q1"), "pago dia 1º → 2ª quinzena anterior"
    if 14 <= d.day <= 20:
        return f"{d:%Y-%m}-Q1", "pago dia 16 → 1ª quinzena"
    if d.day >= 28:
        return f"{d:%Y-%m}-Q2", "pago no fim do mês → 2ª quinzena (calendário antigo)"
    alvo = f"{d:%Y-%m}-Q1" if d.day < 14 else f"{d:%Y-%m}-Q2"
    return alvo, "⚠️ fora do calendário (ajuste/avulso)"


def devido_por_pessoa():
    """{nome: {"unid": set, "q": {q: [n, base, base_pacote, devido]}}}"""
    regras = cc.ler_json(RAIZ / "data" / "comissoes.json", {}) or {}
    taxa = {k.lower().strip(): v for k, v in (regras.get("por_categoria") or {}).items()}
    padrao = regras.get("regra_padrao_pct", 0.30)
    over = (cc.ler_json(RAIZ / "data" / "prof_overrides.json", {}) or {}).get("profs", {}) or {}
    over = {**over, **((cc.ler_json(cc.ALIASES, {}) or {}).get("desligadas_trinks") or {})}
    out = collections.defaultdict(lambda: {"unid": set(), "q": collections.defaultdict(lambda: [0, 0.0, 0.0, 0.0])})
    for unid, pasta, spa in (("escova", RAIZ / "data", False), ("spa", RAIZ / "data" / "spa", True)):
        pm = ((cc.ler_json(pasta / "profissionais_cache.json", {}) or {}).get("payload") or {}).get("prof_map", {})
        cat_preco = {s.get("id"): float(s.get("preco") or 0)
                     for s in ((cc.ler_json(pasta / "servicos_cache.json", {}) or {}).get("payload") or [])}
        agenda = cc._nomes_pela_agenda(pasta)
        for tx in ((cc.ler_json(pasta / "transacoes_ano_cache.json", {}) or {}).get("payload") or []):
            d = dt.datetime.fromisoformat(tx.get("dataReferencia") or tx["dataHora"]).date()
            if d < cc.INICIO:
                continue
            for s in tx.get("servicos") or []:
                pid = s.get("idProfissionalQueRealizouServico")
                if not pid:
                    continue
                nome = (pm.get(str(pid)) or over.get(str(pid)) or agenda.get(str(pid))
                        or f"Desligada #{pid}").strip().title()
                preco = float(s.get("preco") or 0)
                v = preco or cat_preco.get(s.get("id"), 0)
                t = 0.25 if spa else taxa.get((s.get("categoria") or "").lower().strip(), padrao)
                c = out[nome]["q"][q_de(d)]
                c[0] += 1; c[1] += v; c[2] += (v if not preco else 0); c[3] += v * t
                out[nome]["unid"].add(unid)
    return out


def pagos_por_pessoa(dev):
    """{nome: [(data, valor, conta, nome_no_extrato)]} e os que não casaram."""
    al = cc.ler_json(cc.ALIASES, {}) or {}
    aliases = {cc.norm(k): v for k, v in (al.get("pix_para_trinks") or {}).items()}
    chaves = {cc.norm(n): n for n in dev}
    pagos = cc.pagos_razao()
    por, sem = collections.defaultdict(list), []
    for kp, ps in pagos.items():
        alvo = cc.casar(kp, {k: 1 for k in chaves}, aliases)
        conta = "Stone Spa" if kp.startswith("stone:") else ("XP (a classificar)" if kp.startswith("aclass:") else "XP")
        bruto = kp.split(":", 1)[-1] if ":" in kp else kp
        if alvo == "__descartar__":
            continue
        for d, v in ps:
            if d < cc.INICIO:
                continue
            if alvo and alvo in chaves:
                por[chaves[alvo]].append((d, v, conta, bruto.title()))
            else:
                sem.append((bruto.title(), d, v, conta))
    return por, sem


def observacoes_anteriores():
    """Observações escritas na versão anterior do Excel (coluna G do Resumo)."""
    arqs = sorted(cc.PASTA.glob(ANTERIOR_GLOB))
    obs = {}
    for a in arqs:
        try:
            ws = openpyxl.load_workbook(a, data_only=True, read_only=True)["Resumo"]
            for row in ws.iter_rows(min_row=3, values_only=True):
                if row and row[0] and len(row) >= 7 and row[6]:
                    obs[str(row[0]).strip().title()] = str(row[6])
        except Exception:
            continue
    return obs


def main():
    dev = devido_por_pessoa()
    por, sem = pagos_por_pessoa(dev)
    obs = observacoes_anteriores()
    hoje = dt.date.today()
    fontes = dict(cc.FONTES_ATE)

    def tot(nome):
        d = sum(c[3] for c in dev[nome]["q"].values())
        p = sum(v for _, v, _, _ in por.get(nome, []))
        return round(d, 2), round(p, 2)

    ativos = sorted([n for n in dev if not n.startswith("Desligada")], key=lambda n: -(tot(n)[1] - tot(n)[0]))
    deslig = [n for n in dev if n.startswith("Desligada")]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Resumo"
    B = Font(name=FONTE, bold=True)
    N = Font(name=FONTE)
    ws["A1"] = "RESUMO — comissão devida pelo Trinks × paga (jul–nov/26) · versão corrigida"
    ws["A1"].font = Font(name=FONTE, bold=True, size=14, color=AZUL)
    ws["A2"] = (f"Gerado em {hoje:%d/%m/%Y}. Trinks até {max((max(v['q']) for v in dev.values()), default='?')}; "
                f"Pix XP até {fontes.get('razao_xp', '?')}; Stone do Spa até {fontes.get('stone_spa', '?')}. "
                "Nome de cada cadastro identificado pela agenda do Trinks: os Pix agora caem na aba da profissional.")
    ws["A2"].font = Font(name=FONTE, italic=True, size=9, color=CINZA)
    cab = ["Profissional", "Unidade", "Devido Trinks (R$)", "Pago (R$)", "Diferença (R$)", "Pago ÷ devido", "Observação"]
    for i, c in enumerate(cab, 1):
        x = ws.cell(4, i, c); x.font = Font(name=FONTE, bold=True, color="FFFFFF")
        x.fill = PatternFill("solid", fgColor=AZUL); x.alignment = Alignment(wrap_text=True)
    r = 5
    sd = sp = 0.0
    for n in ativos:
        d, p = tot(n)
        sd += d; sp += p
        vals = [n, " + ".join(sorted(dev[n]["unid"])), d, p, round(p - d, 2), (p / d if d else None), obs.get(n, "")]
        for i, v in enumerate(vals, 1):
            x = ws.cell(r, i, v); x.font = N
            if i in (3, 4, 5):
                x.number_format = 'R$ #,##0.00'
            if i == 6 and v is not None:
                x.number_format = '0%'
            if i == 5:
                x.font = Font(name=FONTE, color=(VERDE if v >= 0 else VERM))
            if i == 7:
                x.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    dd = round(sum(sum(c[3] for c in dev[n]["q"].values()) for n in deslig), 2)
    ps = round(sum(v for _, _, v, _ in sem), 2)
    for lin, fonte_b in ((["Subtotal identificadas", "", round(sd, 2), round(sp, 2), round(sp - sd, 2), sp / sd if sd else None,
                           ""], True),
                         (["Sem identificação (cadastro sem agenda × Pix sem produção)", "", dd, ps, round(ps - dd, 2), None,
                           "ver aba 'Sem identificação' — inclui a gerente, que não tem produção como comissionada"], False),
                         (["TOTAL GERAL", "", round(sd + dd, 2), round(sp + ps, 2), round(sp + ps - sd - dd, 2), None,
                           "Spa: a tabela de 25% pode não ser a regra real (terapeutas acima dela)"], True)):
        for i, v in enumerate(lin, 1):
            x = ws.cell(r, i, v); x.font = Font(name=FONTE, bold=fonte_b)
            if i in (3, 4, 5) and isinstance(v, (int, float)):
                x.number_format = 'R$ #,##0.00'
            if i == 6 and v is not None:
                x.number_format = '0%'
        r += 1
    for i, w in enumerate([34, 14, 16, 14, 14, 12, 70], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A5"

    # Como ler
    cl = wb.create_sheet("Como ler")
    for i, t in enumerate([
        "CONCILIAÇÃO DE COMISSÕES — Trinks (o que deveria ser) × o que foi pago · versão corrigida",
        f"Gerado em {hoje:%d/%m/%Y} para a conversa Rodrigo × Lucas. Substitui a versão das 07:15 de 02/12.",
        "O QUE MUDOU: no Trinks a venda e a agenda usam números de cadastro diferentes para a mesma profissional.",
        "A versão anterior separava a produção dessas pessoas em 'Desligadas' e os Pix em 'Pagos sem cadastro'.",
        "Agora o nome de cada cadastro vem da agenda (mesma cliente, mesmo dia, mesmo serviço) e tudo cai na aba da pessoa.",
        "TRINKS (DEVIDO): serviço executado × taxa da categoria (Escova 30%, Unhas 50%, Maquiagem/Retoque 40%, Spa 25%).",
        "Sessão de pacote entra pelo preço de tabela. A data é a data de referência da venda no Trinks.",
        "Quinzenas (Rodrigo 02/12/2026): 1ª = dia 1 a 15, paga dia 16; 2ª = dia 16 ao fim, paga dia 1º do mês seguinte.",
        "PAGO: Pix da XP marcados como comissão + Pix da Stone do Spa + Pix 'A classificar' de quem produziu.",
        "Cada Pix vai para uma quinzena pela data: dia 1–5 → 2ª quinzena anterior; dia 14–20 → 1ª quinzena; dia 28–31 → 2ª (calendário antigo).",
        "Outras datas são marcadas 'fora do calendário' (ajuste ou avulso).",
        "DIFERENÇA = pago − devido. Olhe a coluna ACUMULADA: atraso de uma quinzena se compensa na seguinte.",
        "Acumulada positiva e crescente = pagou-se mais que a tabela (garantia, outra função, regra diferente no Spa).",
        "Outros pagamentos à pessoa (vale-transporte, reembolso, salário) aparecem na aba só como contexto, fora da conta.",
    ], 1):
        x = cl.cell(i, 1, t); x.font = Font(name=FONTE, bold=(i == 1), size=(13 if i == 1 else 10))
    cl.column_dimensions["A"].width = 140

    # Outros pagamentos (contexto)
    outros = collections.defaultdict(list)
    try:
        import shutil, tempfile
        tmp = Path(tempfile.gettempdir()) / "exercicio_comissoes_xp.xlsx"
        shutil.copy2(cc.PAINEL, tmp)
        xw = openpyxl.load_workbook(tmp, data_only=True, read_only=True)["Conta_XP"]
        chaves = {cc.norm(n): n for n in ativos}
        for row in xw.iter_rows(min_row=16, max_col=7, values_only=True):
            a, b, c, v, _e, _f, g = row
            if not (isinstance(a, dt.datetime) and isinstance(v, (int, float)) and v < 0):
                continue
            cat = str(g or "")
            if cat.startswith("OPEX (Comiss") or cat.strip().lower() == "a classificar":
                continue
            alvo = cc.casar(cc.norm(b), {k: 1 for k in chaves}, {})
            if alvo in chaves:
                outros[chaves[alvo]].append((a.date(), round(-v, 2), cat, str(c or "")))
    except Exception as e:
        print("aviso: outros pagamentos fora:", e)

    usados = set()
    for n in sorted(ativos):
        titulo = n[:31]
        k = 2
        while titulo in usados:
            titulo = f"{n[:28]} {k}"; k += 1
        usados.add(titulo)
        s = wb.create_sheet(titulo)
        s["A1"] = n; s["A1"].font = Font(name=FONTE, bold=True, size=13, color=AZUL)
        s["A2"] = "Unidade: " + " + ".join(sorted(dev[n]["unid"])); s["A2"].font = N
        lin = 3
        if obs.get(n):
            s.cell(lin, 1, "⚠️ " + obs[n]).font = Font(name=FONTE, color=VERM); lin += 1
        cab = ["Quinzena", "Período", "Serviços", "Base dos serviços (R$)", "dos quais pacote (R$)", "Devido Trinks (R$)",
               "Pago atribuído (R$)", "Diferença (R$)", "Diferença acumulada (R$)", "Pix atribuídos"]
        for i, c in enumerate(cab, 1):
            x = s.cell(lin, i, c); x.font = Font(name=FONTE, bold=True, color="FFFFFF")
            x.fill = PatternFill("solid", fgColor=AZUL); x.alignment = Alignment(wrap_text=True)
        lin += 1
        pix_q = collections.defaultdict(list)
        pix_det = []
        for d, v, conta, bruto in sorted(por.get(n, [])):
            q, regra = q_do_pix(d)
            pix_q[q].append((d, v, conta))
            pix_det.append((d, v, conta, q, regra, bruto))
        qs = sorted(set(dev[n]["q"]) | set(pix_q))
        acum = 0.0
        t = [0, 0.0, 0.0, 0.0, 0.0]
        for q in qs:
            c = dev[n]["q"].get(q, [0, 0.0, 0.0, 0.0])
            pago = sum(v for _, v, _ in pix_q.get(q, []))
            dif = pago - c[3]; acum += dif
            vals = [q, q_periodo(q), c[0], round(c[1], 2), round(c[2], 2), round(c[3], 2), round(pago, 2), round(dif, 2),
                    round(acum, 2), " · ".join(f"{d:%d/%m} R$ {v:,.2f} ({conta})" for d, v, conta in pix_q.get(q, []))]
            for i, v in enumerate(vals, 1):
                x = s.cell(lin, i, v); x.font = N
                if 4 <= i <= 9:
                    x.number_format = 'R$ #,##0.00'
                if i in (8, 9):
                    x.font = Font(name=FONTE, color=(VERDE if v >= 0 else VERM))
            t[0] += c[0]; t[1] += c[1]; t[2] += c[2]; t[3] += c[3]; t[4] += pago
            lin += 1
        for i, v in enumerate(["TOTAL", "", t[0], round(t[1], 2), round(t[2], 2), round(t[3], 2), round(t[4], 2),
                               round(t[4] - t[3], 2)], 1):
            x = s.cell(lin, i, v); x.font = B
            if 4 <= i <= 8:
                x.number_format = 'R$ #,##0.00'
        lin += 2
        s.cell(lin, 1, "CADA PIX DE COMISSÃO").font = B; lin += 1
        for i, c in enumerate(["Data", "Valor (R$)", "Conta", "Quinzena atribuída", "Regra", "Nome no extrato"], 1):
            s.cell(lin, i, c).font = B
        lin += 1
        for d, v, conta, q, regra, bruto in pix_det:
            for i, val in enumerate([d, v, conta, q, regra, bruto], 1):
                x = s.cell(lin, i, val); x.font = N
                if i == 1: x.number_format = "dd/mm/yyyy"
                if i == 2: x.number_format = 'R$ #,##0.00'
            lin += 1
        if outros.get(n):
            lin += 1
            s.cell(lin, 1, "OUTROS PAGAMENTOS À MESMA PESSOA (contexto, fora da conta)").font = B; lin += 1
            for i, c in enumerate(["Data", "Valor (R$)", "Categoria no razão", "Descrição"], 1):
                s.cell(lin, i, c).font = B
            lin += 1
            for d, v, cat, desc in sorted(outros[n]):
                for i, val in enumerate([d, v, cat, desc], 1):
                    x = s.cell(lin, i, val); x.font = N
                    if i == 1: x.number_format = "dd/mm/yyyy"
                    if i == 2: x.number_format = 'R$ #,##0.00'
                lin += 1
        for i, w in enumerate([12, 11, 9, 14, 14, 14, 14, 13, 15, 60], 1):
            s.column_dimensions[get_column_letter(i)].width = w

    # Sem identificação
    si = wb.create_sheet("Sem identificação")
    si["A1"] = "Cadastros do Trinks sem nome na agenda (devido) e Pix para quem não tem produção (pago)"
    si["A1"].font = Font(name=FONTE, bold=True, size=12, color=AZUL)
    lin = 3
    for i, c in enumerate(["Cadastro / nome", "Unidade", "Quinzena", "Serviços", "Devido (R$)"], 1):
        si.cell(lin, i, c).font = B
    lin += 1
    for n in sorted(deslig):
        for q, c in sorted(dev[n]["q"].items()):
            for i, v in enumerate([n, " + ".join(sorted(dev[n]["unid"])), q, c[0], round(c[3], 2)], 1):
                x = si.cell(lin, i, v); x.font = N
                if i == 5: x.number_format = 'R$ #,##0.00'
            lin += 1
    lin += 1
    for i, c in enumerate(["Nome no extrato", "Data", "Valor (R$)", "Conta"], 1):
        si.cell(lin, i, c).font = B
    lin += 1
    for nome, d, v, conta in sorted(sem):
        for i, val in enumerate([nome, d, v, conta], 1):
            x = si.cell(lin, i, val); x.font = N
            if i == 2: x.number_format = "dd/mm/yyyy"
            if i == 3: x.number_format = 'R$ #,##0.00'
        lin += 1
    for i, w in enumerate([40, 14, 12, 12, 14], 1):
        si.column_dimensions[get_column_letter(i)].width = w

    saida = cc.PASTA / f"Conciliacao_Comissoes_Trinks_x_Pago_{hoje:%Y-%m-%d}_corrigida.xlsx"
    wb.save(saida)
    print(f"gravado: {saida}")
    print(f"identificadas: devido R$ {sd:,.2f} × pago R$ {sp:,.2f} (dif R$ {sp - sd:,.2f}) · {len(ativos)} pessoas")
    print(f"sem identificação: devido R$ {dd:,.2f} ({len(deslig)} cadastros) × Pix R$ {ps:,.2f} ({len(sem)} Pix)")


if __name__ == "__main__":
    main()
