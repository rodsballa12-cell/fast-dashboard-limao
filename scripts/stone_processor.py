"""Processa CSV extrato Stone e cruza com Trinks — segmentado por dia/semana/mês/ano.

Retorna estrutura:
{
  "periodo_ini": ..., "periodo_fim": ..., "total_lancamentos": ...,
  "nao_conciliado": {  # prioridade máxima
    "total_valor_risco": ...,
    "orfaos_stone": [...],       # dinheiro caiu, sem match Trinks
    "orfaos_trinks": [...],       # registrado, não caiu
    "a_receber_d30": ...,         # cartões em D+30
    "vendas_sem_transacao_stone": [...],  # cartão vendido, ainda não creditou
  },
  "por_periodo": {
    "hoje":   {pix:{...}, cartao:{...}, resumo:{...}},
    "semana": {...},
    "mes":    {...},
    "ano":    {...}
  },
  "taxa_pix_pct": 0.637,
  "fluxo_caixa": {"entradas":..., "saidas":..., "varredura":...},
  "recebiveis_cartao": [...]
}
"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# BRT (UTC-3, sem horário de verão desde 2019). Todo o processador opera em BRT
# — datas do CSV Stone vêm sem timezone e são tratadas como local BRT.
BRT = timezone(timedelta(hours=-3))


def _hoje_brt() -> date:
    """Data de hoje em Brasília, independente do TZ do sistema (container = UTC)."""
    return datetime.now(BRT).date()


def _agora_brt_naive() -> datetime:
    """Datetime naive representando 'agora' em BRT — pra comparar com CSV naive."""
    return datetime.now(BRT).replace(tzinfo=None)

# A recepcao tambem lanca Pix como transferencia ou Doc/Ted. Fora daqui, a venda nem entrava na
# conferencia: 11 vendas do Spa sem dinheiro localizado nao apareciam (31/12/2026).
PIX_MEIOS = ("PIX", "Transferência entre Conta Corrente", "Doc/Ted")
CARTAO_MEIOS = {"Mastercard", "Visa", "Elo Débito", "Maestro/Redeshop",
                "Visa Electron", "American Express", "Elo Crédito", "Hipercard"}

# Modalidade Stone: débito cai em D+1 · crédito 1x cai em D+30
DEBITO_MEIOS = {"Elo Débito", "Maestro/Redeshop", "Visa Electron"}
# Taxas Stone oficiais SIIBELLO (StoneCode 162989011) — MDR sobre venda · antecipação sobre valor a receber
TAXA_MDR = {"debito": 0.0146, "credito1x": 0.0208}
TAXA_ANTECIPACAO_MENSAL = 0.0166  # Automática 1,66% a.m. (Pontual seria 2,26%)


def _pv(s):
    s = str(s or "").replace("R$", "").replace(".", "").replace(",", ".").strip()
    try: return float(s)
    except: return 0.0


def _parse_dt(s):
    if not s: return None
    for fmt in ["%d/%m/%Y %H:%M", "%d/%m/%Y"]:
        try: return datetime.strptime(s[:16] if len(s) > 10 else s[:10], fmt).date()
        except: pass
    return None


def _r(v): return round(float(v or 0), 2)


def _matchear_pix(stone_pix_list, trinks_pix_list):
    """Match em 3 passes:
       1) 1:1 exato por (data, valor ±0.5)
       2) Composto: 1 Trinks = soma de N Stones do MESMO DIA (ex: pagou em 2 PIX)
       3) 1:1 com 1 dia de diferenca, so com valor IGUAL e sem ambiguidade
    Retorna (matches, orfaos_stone, orfaos_trinks)."""
    matches = []
    usados_trinks = set()
    usados_stone = set()

    # --- PASS 1: match 1:1 exato ---
    # Quem tem o mesmo nome casa primeiro. Sem isso, com varias vendas de R$ 99 no dia,
    # sobrava como "risco" justamente quem tinha Pix no proprio nome (31/12/2026).
    def _palavras(n):
        return [w for w in _sem_acento(n).split() if len(w) >= 4]
    nomes_t = [_palavras(t.get("cliente")) for t in trinks_pix_list]
    nomes_s = [_palavras(s.get("origem")) for s in stone_pix_list]

    def _nome_bate(si, i, rodada):
        a, b = nomes_s[si], nomes_t[i]
        if rodada == 0: return len(set(a) & set(b)) >= 2
        if rodada == 1: return bool(a and b and a[0] == b[0])
        return True
    for rodada, si in [(r, k) for r in (0, 1, 2) for k in range(len(stone_pix_list))]:
        if si in usados_stone: continue
        s = stone_pix_list[si]
        ds = s["data"]; vs = s["valor"]
        best_i, best_diff = None, 1e9
        for i, t in enumerate(trinks_pix_list):
            if i in usados_trinks: continue
            if t["data"] != ds or not _nome_bate(si, i, rodada): continue
            diff = abs(t["valor"] - vs)
            if diff < best_diff and diff <= 0.5:
                best_diff, best_i = diff, i
        if best_i is not None:
            usados_trinks.add(best_i)
            usados_stone.add(si)
            matches.append({
                "data": ds.isoformat(), "valor": vs,
                "cliente_trinks": trinks_pix_list[best_i]["cliente"],
                "origem_stone": s["origem"], "tipo": "1:1",
            })

    # --- PASS 2: match composto (múltiplos Stones = 1 Trinks) ---
    # Para cada Trinks órfão, procurar subset de Stones órfãos do mesmo dia que somem o valor
    from itertools import combinations
    for ti, t in enumerate(trinks_pix_list):
        if ti in usados_trinks: continue
        stones_dia = [(si, stone_pix_list[si]) for si in range(len(stone_pix_list))
                      if si not in usados_stone and stone_pix_list[si]["data"] == t["data"]]
        if len(stones_dia) < 2: continue  # composição precisa 2+
        # tenta combinações de 2 a 4 elementos (evita explosão combinatória)
        achou = None
        for tam in range(2, min(5, len(stones_dia) + 1)):
            for combo in combinations(stones_dia, tam):
                soma = sum(x[1]["valor"] for x in combo)
                if abs(soma - t["valor"]) <= 0.5:
                    achou = combo
                    break
            if achou: break
        if achou:
            usados_trinks.add(ti)
            for si, _ in achou:
                usados_stone.add(si)
            origens = " + ".join(f"{x[1]['origem']} R$ {x[1]['valor']:.0f}" for x in achou)
            matches.append({
                "data": t["data"].isoformat(),
                "valor": sum(x[1]["valor"] for x in achou),
                "cliente_trinks": t["cliente"],
                "origem_stone": f"[COMPOSTO {len(achou)}×] {origens}",
                "tipo": f"composto_{len(achou)}",
            })

    # --- PASS 3: 1 dia de diferença, valor idêntico, sem ambiguidade ---
    # O caso que motivou este passo (15-16/09/2026): entrou na Stone
    # "ODONTOLOGIA SORRINI LTDA · R$ 186" no dia 15, e o Trinks registrou
    # "Laura Armani Santini · R$ 186" no dia 16. O mesmo pagamento, feito pela
    # conta da clínica, lançado no dia seguinte. Pelos passos 1 e 2 isso vira
    # DOIS alarmes ao mesmo tempo — "dinheiro que entrou sem venda" e "venda
    # que não caiu" — apontando para a mesma nota de R$ 186.
    #
    # As três travas que tornam isso seguro, e por que cada uma existe:
    #
    # 1. VALOR IDÊNTICO (±R$ 0,01), não a tolerância de R$ 0,50 dos outros
    #    passos. Abrir a data já é uma concessão; abrir as duas ao mesmo tempo
    #    é chute.
    # 2. JANELA DE UM DIA. Lançamento atrasado é de um dia; dois dias já é
    #    outra história, e uma janela maior varre meia semana de preços
    #    repetidos.
    # 3. SEM AMBIGUIDADE — a trava que mais importa. Num salão os preços se
    #    repetem o dia inteiro: R$ 79 a escova, R$ 47 as mãos. Se houver mais
    #    de um candidato daquele valor na janela, de qualquer um dos lados,
    #    o passo NÃO escolhe: deixa os dois como órfãos para uma pessoa olhar.
    #    Casar errado é pior do que não casar — um alarme a mais custa uma
    #    conferência; uma conciliação errada esconde dinheiro de verdade.
    #
    # O nome NÃO entra na decisão, de propósito: no caso Sorrini/Laura os nomes
    # são diferentes, e é exatamente esse o tipo de caso que o passo resolve.
    def _sobra_stone():
        return [(i, x) for i, x in enumerate(stone_pix_list) if i not in usados_stone]

    def _sobra_trinks():
        return [(i, x) for i, x in enumerate(trinks_pix_list) if i not in usados_trinks]

    for si, s_reg in list(_sobra_stone()):
        if si in usados_stone:
            continue
        ds, vs = s_reg["data"], s_reg["valor"]
        if not ds:
            continue

        # candidatos do Trinks: mesmo valor exato, no dia anterior ou seguinte
        cands = [(i, t) for i, t in _sobra_trinks()
                 if t["data"] and abs((t["data"] - ds).days) == 1
                 and abs(t["valor"] - vs) <= 0.01]
        if len(cands) != 1:
            continue  # zero candidatos, ou mais de um: não adivinha

        # e do outro lado? se dois lançamentos da Stone disputam o mesmo
        # Trinks, também não dá para saber qual é qual.
        rivais = [j for j, x in _sobra_stone()
                  if j != si and x["data"] and abs((x["data"] - ds).days) <= 1
                  and abs(x["valor"] - vs) <= 0.01]
        if rivais:
            continue

        ti, t_reg = cands[0]
        dias = (t_reg["data"] - ds).days   # +1 = Trinks lançou depois
        usados_stone.add(si)
        usados_trinks.add(ti)
        matches.append({
            "data": ds.isoformat(),
            "data_trinks": t_reg["data"].isoformat(),
            "valor": vs,
            "cliente_trinks": t_reg["cliente"],
            "origem_stone": s_reg["origem"],
            "tipo": "1:1_d1",
            "defasagem_dias": dias,
            "nota": ("Valor idêntico com {} dia de diferença e nenhum outro "
                     "candidato — provável lançamento fora do dia do pagamento."
                     ).format(abs(dias)),
        })

    # --- PASS 4: janela larga (até 14 dias), valor exato, NOME SIMILAR, sem ambiguidade ---
    # Caso que motivou (SPA out/26): no inicio da operacao os clientes pagavam PIX
    # ANTES do lancamento ser feito no Trinks (gap de 8-10 dias documentado para
    # Patricia Feruglio, Thais Lirio e outros). O pass 3 (apenas ±1 dia) nao
    # cobre, mas o nome diz tudo quando bate junto com valor idêntico.
    #
    # Travas de seguranca (herdadas do pass 3, mais o nome):
    # 1. VALOR IDENTICO (±R$ 0,01)
    # 2. JANELA 14 DIAS (cobre gap de implementacao do SPA)
    # 3. NOME SIMILAR >= 0.70 (SequenceMatcher) — remove acentos, caixa alta
    # 4. SEM AMBIGUIDADE — se mais de um candidato bater, nao escolhe
    from difflib import SequenceMatcher
    import unicodedata as _ud

    def _norm_nome(n):
        s = _ud.normalize('NFKD', str(n or '')).encode('ascii', 'ignore').decode().lower()
        return ' '.join(s.split())

    for si, s_reg in list(_sobra_stone()):
        if si in usados_stone:
            continue
        ds, vs = s_reg["data"], s_reg["valor"]
        if not ds or vs < 1:  # ignora valores minusculos (teste R$ 0,01)
            continue
        nome_stone = _norm_nome(s_reg.get("origem", ""))
        if not nome_stone:
            continue

        # candidatos Trinks: janela ampla, valor exato, nome similar
        cands = []
        for ti, t in _sobra_trinks():
            if not t.get("data"): continue
            dias_gap = (t["data"] - ds).days
            if not (0 <= dias_gap <= 14):  # trinks lanca DEPOIS do PIX (0 a 14 dias)
                continue
            if abs(t["valor"] - vs) > 0.01:
                continue
            nome_t = _norm_nome(t.get("cliente", ""))
            if not nome_t: continue
            sim = SequenceMatcher(None, nome_stone, nome_t).ratio()
            # tambem aceita quando o nome stone contem o trinks (ou vice-versa)
            # 1a palavra bate (ex: "patricia")
            prim_stone = nome_stone.split()[0] if nome_stone else ""
            prim_t = nome_t.split()[0] if nome_t else ""
            # criterio: similaridade >= 0.70 OU 1a palavra identica (nome)
            if sim >= 0.70 or (len(prim_stone) >= 4 and prim_stone == prim_t):
                cands.append((ti, t, sim, dias_gap))

        if len(cands) != 1:
            continue  # zero ou ambiguo

        # verificar o OUTRO lado tambem: nenhum rival Stone sem par para esse Trinks
        ti, t_reg, sim, dias = cands[0]
        rivais = []
        for sj, s2 in _sobra_stone():
            if sj == si: continue
            if not s2.get("data"): continue
            g = (t_reg["data"] - s2["data"]).days
            if not (0 <= g <= 14): continue
            if abs(s2["valor"] - vs) > 0.01: continue
            n2 = _norm_nome(s2.get("origem", ""))
            s2sim = SequenceMatcher(None, _norm_nome(t_reg.get("cliente", "")), n2).ratio() if n2 else 0
            prim2 = n2.split()[0] if n2 else ""
            prim_t = _norm_nome(t_reg.get("cliente","")).split()[0] if t_reg.get("cliente") else ""
            if s2sim >= 0.70 or (len(prim2) >= 4 and prim2 == prim_t):
                rivais.append(sj)
        if rivais:
            continue  # ambiguidade do lado stone

        usados_stone.add(si)
        usados_trinks.add(ti)
        matches.append({
            "data": ds.isoformat(),
            "data_trinks": t_reg["data"].isoformat(),
            "valor": vs,
            "cliente_trinks": t_reg["cliente"],
            "origem_stone": s_reg["origem"],
            "tipo": "1:1_d14_nome",
            "defasagem_dias": dias,
            "similaridade_nome": round(sim, 2),
            "nota": (f"PIX recebido {dias} dia(s) ANTES do lancamento no Trinks "
                     f"(nome similar {sim:.0%}) — padrão de implementação SPA."),
        })

    # --- ÓRFÃOS finais ---
    orfaos_stone = [
        {"data": stone_pix_list[si]["data"].isoformat() if stone_pix_list[si]["data"] else None,
         "valor": stone_pix_list[si]["valor"], "origem": stone_pix_list[si]["origem"],
         "tarifa": stone_pix_list[si]["tarifa"]}
        for si in range(len(stone_pix_list)) if si not in usados_stone
    ]
    orfaos_trinks = [
        {"data": trinks_pix_list[i]["data"].isoformat(),
         # A hora da venda, quando o Trinks informa. Sem ela nao da pra saber se
         # um PIX de hoje e um pagamento que sumiu ou um pagamento que o extrato
         # ainda nao alcanca — ver o filtro de cobertura mais abaixo.
         "data_hora": (trinks_pix_list[i].get("data_hora").isoformat(timespec="minutes")
                       if trinks_pix_list[i].get("data_hora") else None),
         "valor": trinks_pix_list[i]["valor"],
         "cliente": trinks_pix_list[i]["cliente"],
         "meio": trinks_pix_list[i].get("meio") or "PIX"}
        for i in range(len(trinks_pix_list)) if i not in usados_trinks
    ]
    return matches, orfaos_stone, orfaos_trinks


def _agregar_periodo(pix_stone, pix_trinks, cartao_stone_recebiveis, cartao_trinks_vendas, dinheiro_trinks=None):
    """Calcula agregados de um recorte já filtrado por período."""
    matches, orf_s, orf_t = _matchear_pix(pix_stone, pix_trinks)
    pix_bruto = sum(x["valor"] for x in pix_stone)
    pix_tarifa = sum(x["tarifa"] for x in pix_stone)
    pix_trinks_tot = sum(x["valor"] for x in pix_trinks)
    cart_recebido = sum(x["valor"] for x in cartao_stone_recebiveis)
    cart_vendido = sum(x["valor"] for x in cartao_trinks_vendas)
    a_receber = max(0, cart_vendido * 0.965 - cart_recebido)
    din = dinheiro_trinks or []
    din_total = sum(x["valor"] for x in din)

    return {
        "pix": {
            "stone_bruto": _r(pix_bruto),
            "stone_liquido": _r(pix_bruto - pix_tarifa),
            "stone_tarifa": _r(pix_tarifa),
            "stone_n": len(pix_stone),
            "trinks_valor": _r(pix_trinks_tot),
            "trinks_n": len(pix_trinks),
            "matches_n": len(matches),
            "orfaos_stone": orf_s,
            "orfaos_trinks": orf_t,
            "diff": _r(pix_bruto - pix_trinks_tot),
        },
        "cartao": {
            "stone_recebido": _r(cart_recebido),
            "stone_n": len(cartao_stone_recebiveis),
            "trinks_vendido": _r(cart_vendido),
            "trinks_n": len(cartao_trinks_vendas),
            "a_receber_d30": _r(a_receber),
        },
        "dinheiro": {
            "total": _r(din_total),
            "n": len(din),
            "transacoes": [{"data": x["data"].isoformat() if x.get("data") else None,
                            "valor": _r(x["valor"]),
                            "cliente": x.get("cliente", "")} for x in din],
        },
        "resumo": {
            "recebido_total": _r(pix_bruto - pix_tarifa + cart_recebido + din_total),
            "a_receber": _r(a_receber),
        },
    }



# === CLASSIFICACAO OBJETIVA DO QUE SOBROU (02/12/2026) ===
# Pedido do Rodrigo: "tem um, nao tem outro, deve ser o nome de outra pessoa;
# quero saber de fato o que e risco e o que nao e, para pedir as explicacoes".
#
# Os passes de casamento acima sao conservadores de proposito: casar errado
# esconde dinheiro. O preco disso e que o mesmo PIX pago por OUTRA pessoa
# (marido, empresa, amiga) e lancado num dia diferente sai duas vezes: um
# "dinheiro sem venda" na Stone e uma "venda sem dinheiro" no Trinks. Aqui
# esses pares NAO sao conciliados sozinhos: viram "provavel mesmo pagamento",
# com uma pergunta de confirmacao, e saem da conta do risco.
#
# Tres niveis, cada um com a pergunta pronta para a recepcao:
#   risco     venda marcada como PIX no Trinks sem nenhum dinheiro parecido na
#             Stone (dentro do periodo que o extrato cobre). Pode nao ter entrado.
#   controle  dinheiro que entrou na Stone sem venda no Trinks. O dinheiro esta
#             na conta; o que falta e o lancamento (pacote, sinal, produto).
#   confirmar par provavel Stone x Trinks com o mesmo valor em ate 7 dias e
#             nomes diferentes, ou um PIX que soma 2-3 vendas. Uma pergunta resolve.
VALOR_MINIMO_RISCO = 2.0     # PIX de teste (R$ 0,01) nao vira alarme
JANELA_PROVAVEL_DIAS = 7
JANELA_MESMO_NOME_DIAS = 60  # mesma pessoa, mesmo valor, meses diferentes (pagou antes)

# Dinheiro que entra na Stone e NAO e de cliente (02/12/2026, achado do Rodrigo
# no Spa: R$ 3.818 de R$ 6.632 eram Stone Credito, Siibello e um fornecedor).
# Movimentacao interna sai da conta de "lancar no Trinks" e aparece a parte.
import re as _re_int
INTERNO = _re_int.compile(
    r"siibello|stone (sociedade|instituicao|pagamentos)|sociedade de credito|"
    r"rodrigo de pinho|rosangela siqueira|lucas de pinho|opiniao advisory|"
    r"fast escova|fast spa|bomtempo", _re_int.I)
# Empresa (LTDA, ME, S/A...) sem venda no Trinks costuma ser fornecedor
# devolvendo dinheiro. Nao some da lista: vira "conferir", fora do total.
# "S/A" e "S.A." com a barra ou o ponto: "de Sa" e sobrenome (caso real de 02/12/2026).
EMPRESA = _re_int.compile(r"\b(ltda|eireli|epp)\b|\bs\s*[/.]\s*a\b\.?|\b(me|mei)\s*$", _re_int.I)


def _sem_acento(t):
    import unicodedata as _u
    return _u.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()


def _d(x):
    try:
        return date.fromisoformat(str(x)[:10])
    except Exception:
        return None


def _br(v):
    return ("R$ " + f"{float(v):,.2f}").replace(",", "~").replace(".", ",").replace("~", ".")


def _dm(iso):
    d = _d(iso)
    return d.strftime("%d/%m") if d else "?"


def _tirar_resolvidos(nc, por_periodo, orf_s, orf_t):
    """Tira das listas brutas (geral e por periodo) o que ja foi explicado: baixa, XP ou nao-cliente."""
    def chave(o, campo):
        return str(o.get("data"))[:10], round(float(o.get("valor") or 0), 2), _sem_acento(o.get(campo) or "?")
    # Por quantidade, nao so por chave: duas vendas iguais no dia e uma baixada deixam uma na lista.
    from collections import Counter
    fora_t, fora_s = Counter(chave(o, "cliente") for o in orf_t), Counter(chave(o, "origem") for o in orf_s)
    for i in nc["riscos"]["itens"]:
        if i["nivel"] == "confirmar":
            fora_t.subtract(chave(x, "cliente") for x in i["trinks_itens"])
            fora_s.subtract(chave(x, "origem") for x in i["stone_itens"])
        elif i["nivel"] == "risco":
            fora_t[chave(i, "trinks")] -= 1
        else:
            fora_s[chave(i, "stone")] -= 1

    def sobra(lista, fora, campo):
        falta, out = Counter(fora), []
        for o in lista:
            k = chave(o, campo)
            if falta[k] > 0:
                falta[k] -= 1
            else:
                out.append(o)
        return out
    s, t = sobra(orf_s, fora_s, "origem"), sobra(orf_t, fora_t, "cliente")
    vs, vt = sum(o["valor"] for o in s), sum(o["valor"] for o in t)
    nc.update(orfaos_stone=s[:50], orfaos_stone_n=len(s), orfaos_stone_v=round(vs, 2),
              orfaos_trinks=t[:50], orfaos_trinks_n=len(t), orfaos_trinks_v=round(vt, 2),
              total_valor_risco=round(vs + vt, 2))
    for p in por_periodo.values():
        p["pix"]["orfaos_stone"] = sobra(p["pix"]["orfaos_stone"], fora_s, "origem")
        p["pix"]["orfaos_trinks"] = sobra(p["pix"]["orfaos_trinks"], fora_t, "cliente")


def _totais_riscos(itens, xp_n, xp_v, tem_xp):
    """Totais e frase do card. Roda de novo depois das baixas, para a frase nao somar item ja resolvido."""
    def soma(nivel):
        xs = [x for x in itens if x["nivel"] == nivel]
        return len(xs), round(sum(x["valor"] for x in xs), 2)
    n_r, v_r = soma("risco"); n_c, v_c = soma("controle"); n_p, v_p = soma("confirmar")
    if n_r:
        resumo = (f"{n_r} venda(s) marcada(s) como Pix ou transferência sem dinheiro na Stone ({_br(v_r)}): "
                  "é o único risco de dinheiro que pode não ter entrado.")
    elif n_c or n_p:
        resumo = "Nenhum dinheiro faltando. O que sobra é lançamento a acertar ou par a confirmar."
    else:
        resumo = "Conciliação limpa: todo PIX do período tem par."
    if xp_n:
        resumo += f" {xp_n} venda(s) ({_br(xp_v)}) foram achadas na conta XP e não são risco."
    if not tem_xp:
        resumo += " A conta XP não entrou nesta conferência (rode o xp_pix_entradas.py no PC)."
    return {"resumo": resumo, "risco_n": n_r, "risco_v": v_r, "controle_n": n_c, "controle_v": v_c,
            "confirmar_n": n_p, "confirmar_v": v_p}


def classificar_sobras(orfaos_stone, orfaos_trinks, xp=None):
    """Devolve o bloco `riscos` a partir dos orfaos que sobraram do casamento."""
    from itertools import combinations
    internos, empresas = [], []
    st = []
    for i, o in enumerate(orfaos_stone or []):
        if float(o.get("valor") or 0) < VALOR_MINIMO_RISCO:
            continue
        org = _sem_acento(o.get("origem"))
        if INTERNO.search(org):
            internos.append(o)
            continue
        st.append(dict(o, _i=i))
    tr = [dict(o, _i=i) for i, o in enumerate(orfaos_trinks or [])
          if float(o.get("valor") or 0) >= VALOR_MINIMO_RISCO]
    usados_s, usados_t = set(), set()
    provaveis = []

    def perto(a, b, dias):
        da, db = _d(a.get("data")), _d(b.get("data"))
        return da and db and abs((da - db).days) <= dias

    # 1) mesmo valor, ate 7 dias, sem ambiguidade dos dois lados
    for s in st:
        cands = [t for t in tr if t["_i"] not in usados_t and perto(s, t, JANELA_PROVAVEL_DIAS)
                 and abs(float(s["valor"]) - float(t["valor"])) <= 0.01]
        if len(cands) != 1:
            continue
        t = cands[0]
        rivais = [x for x in st if x is not s and x["_i"] not in usados_s
                  and perto(x, t, JANELA_PROVAVEL_DIAS)
                  and abs(float(x["valor"]) - float(t["valor"])) <= 0.01]
        if rivais:
            continue
        usados_s.add(s["_i"]); usados_t.add(t["_i"])
        provaveis.append({"stone": [s], "trinks": [t], "tipo": "pagador_ou_dia_diferente"})

    # 1b) mesma pessoa, mesmo valor, ate 60 dias: pagou num mes, foi atendida
    #     (ou lancada) noutro. Nome tem que bater (primeiro e ultimo nome).
    def _nomes(t):
        w = [x for x in _sem_acento(t).split() if len(x) >= 3]
        return (w[0], w[-1]) if w else None
    for s_ in st:
        if s_["_i"] in usados_s:
            continue
        ns = _nomes(s_.get("origem"))
        if not ns:
            continue
        cands = [t for t in tr if t["_i"] not in usados_t and perto(s_, t, JANELA_MESMO_NOME_DIAS)
                 and abs(float(s_["valor"]) - float(t["valor"])) <= 0.01
                 and _nomes(t.get("cliente")) and _nomes(t.get("cliente"))[0] == ns[0]
                 and (_nomes(t.get("cliente"))[1] == ns[1] or len(_sem_acento(t.get("cliente")).split()) == 1)]
        if len(cands) == 1:
            usados_s.add(s_["_i"]); usados_t.add(cands[0]["_i"])
            provaveis.append({"stone": [s_], "trinks": [cands[0]], "tipo": "mesma_pessoa_outro_mes"})

    # 2) um PIX que paga 2 ou 3 vendas (alguem pagou por mais de uma cliente)
    for s in st:
        if s["_i"] in usados_s:
            continue
        livres = [t for t in tr if t["_i"] not in usados_t and perto(s, t, 1)]
        achou = None
        for k in (2, 3):
            if len(livres) < k:
                break
            combos = [c for c in combinations(livres, k)
                      if abs(sum(float(x["valor"]) for x in c) - float(s["valor"])) <= 0.5]
            if len(combos) == 1:
                achou = combos[0]
                break
            if len(combos) > 1:
                break  # ambiguo: nao escolhe
        if achou:
            usados_s.add(s["_i"])
            for t in achou:
                usados_t.add(t["_i"])
            provaveis.append({"stone": [s], "trinks": list(achou), "tipo": "um_pix_varias_vendas"})

    # 3) uma venda paga em 2 ou 3 PIX em dias vizinhos (o mesmo dia ja e casado antes)
    for t in tr:
        if t["_i"] in usados_t:
            continue
        livres = [s for s in st if s["_i"] not in usados_s and perto(s, t, 1)]
        achou = None
        for k in (2, 3):
            if len(livres) < k:
                break
            combos = [c for c in combinations(livres, k)
                      if abs(sum(float(x["valor"]) for x in c) - float(t["valor"])) <= 0.5]
            if len(combos) == 1:
                achou = combos[0]
                break
            if len(combos) > 1:
                break
        if achou:
            usados_t.add(t["_i"])
            for s in achou:
                usados_s.add(s["_i"])
            provaveis.append({"stone": list(achou), "trinks": [t], "tipo": "uma_venda_varios_pix"})

    # 4) Pix que caiu direto na conta XP (02/12/2026). Uma venda PIX sem par na
    #    Stone procura, na XP, uma entrada do mesmo valor do dia anterior a 7 dias
    #    depois. Só vale sem ambiguidade. A XP não vira receita: só tira a venda
    #    da lista de "pode não ter entrado".
    xp = xp or {}
    xp_itens = [dict(x, _k=k) for k, x in enumerate(xp.get("itens") or [])]
    xp_ate = xp.get("cobre_ate")
    usados_x = set()
    recebidos_xp = []
    for t in tr:
        if t["_i"] in usados_t:
            continue
        dt_ = _d(t.get("data"))
        if not dt_:
            continue
        cands = [x for x in xp_itens if x["_k"] not in usados_x and _d(x.get("data"))
                 and -1 <= (_d(x["data"]) - dt_).days <= 7
                 and abs(float(x["valor"]) - float(t["valor"])) <= 0.01]
        if len(cands) != 1:
            continue
        x = cands[0]
        rivais = [o for o in tr if o is not t and o["_i"] not in usados_t and _d(o.get("data"))
                  and -1 <= (_d(x["data"]) - _d(o["data"])).days <= 7
                  and abs(float(o["valor"]) - float(x["valor"])) <= 0.01]
        if rivais:
            continue
        usados_t.add(t["_i"]); usados_x.add(x["_k"])
        recebidos_xp.append({
            "valor": round(float(t["valor"]), 2), "data": t.get("data"),
            "trinks": t.get("cliente") or "?", "xp": f"{x.get('origem') or '?'} ({_dm(x.get('data'))})",
        })

    itens = []
    for pv in provaveis:
        v = sum(float(x["valor"]) for x in pv["trinks"])
        quem_t = " + ".join(f"{x.get('cliente') or '?'} ({_br(x['valor'])}, {_dm(x.get('data'))})" for x in pv["trinks"])
        quem_s = " + ".join(f"{x.get('origem') or '?'} ({_br(x['valor'])}, {_dm(x.get('data'))})" for x in pv["stone"])
        itens.append({
            "nivel": "confirmar", "valor": round(v, 2),
            "data": min(str(x.get("data")) for x in pv["trinks"] + pv["stone"]),
            "trinks": quem_t, "stone": quem_s, "tipo": pv["tipo"],
            "trinks_itens": [{"cliente": x.get("cliente") or "?", "valor": round(float(x["valor"]), 2), "data": str(x.get("data"))[:10]} for x in pv["trinks"]],
            "stone_itens": [{"origem": x.get("origem") or "?", "valor": round(float(x["valor"]), 2), "data": str(x.get("data"))[:10]} for x in pv["stone"]],
            "pergunta": f"O PIX de {quem_s} é o pagamento de {quem_t}? (sim/não)",
        })
    for t in tr:
        if t["_i"] in usados_t:
            continue
        fora_xp = bool(xp_ate) and str(t.get("data") or "") > xp_ate
        itens.append({
            "nivel": "risco", "xp_nao_cobre": fora_xp, "valor": round(float(t["valor"]), 2), "data": t.get("data"),
            "trinks": t.get("cliente") or "?", "stone": None,
            "pergunta": (f"{t.get('cliente') or '?'}, {_br(t['valor'])} em {_dm(t.get('data'))}, "
                         f"marcado como {t.get('meio') or 'PIX'} no Trinks: não achei o dinheiro na Stone"
                         + (" (a XP só foi conferida até " + _dm(xp_ate) + ")" if fora_xp
                            else (" nem na XP" if xp_itens else "")) +
                         ". Tem comprovante? Ou foi outra forma de pagamento?"),
        })
    for s in st:
        if s["_i"] in usados_s:
            continue
        if EMPRESA.search(_sem_acento(s.get("origem")).strip()):
            empresas.append(s)
            continue
        itens.append({
            "nivel": "controle", "valor": round(float(s["valor"]), 2), "data": s.get("data"),
            "trinks": None, "stone": s.get("origem") or "?",
            "pergunta": (f"Entrou um PIX de {s.get('origem') or '?'}, {_br(s['valor'])} em "
                         f"{_dm(s.get('data'))}, sem venda no Trinks. De qual cliente e serviço "
                         "é (pacote, sinal, produto)? Lançar no Trinks."),
        })
    ordem = {"risco": 0, "controle": 1, "confirmar": 2}
    itens.sort(key=lambda x: (ordem[x["nivel"]], -x["valor"]))

    def _lista(xs):
        return [{"data": x.get("data"), "valor": round(float(x.get("valor") or 0), 2),
                 "origem": x.get("origem")} for x in xs]
    v_int = round(sum(float(x.get("valor") or 0) for x in internos), 2)
    v_emp = round(sum(float(x.get("valor") or 0) for x in empresas), 2)
    v_xp = round(sum(x["valor"] for x in recebidos_xp), 2)
    return {
        **_totais_riscos(itens, len(recebidos_xp), v_xp, bool(xp_itens)),
        "interno_n": len(internos), "interno_v": v_int, "internos": _lista(internos)[:40],
        "empresa_n": len(empresas), "empresa_v": v_emp, "empresas": _lista(empresas)[:40],
        "recebido_xp_n": len(recebidos_xp), "recebido_xp_v": v_xp,
        "recebidos_xp": recebidos_xp[:60], "xp_cobre_ate": xp_ate,
        "itens": itens,  # sem corte: os totais sao refeitos sobre esta lista depois das baixas
    }


def conferir_cartao(trinks_tx: list, dados: dict) -> tuple[set, dict]:
    """Casa vendas no cartao do Trinks com as da conexao Stone (scripts/stone_api.py).

    Devolve (id() das vendas do Trinks confirmadas, resumo). So confirma mesmo valor no
    mesmo dia, ou a soma de um mesmo cliente no dia: somar clientes ou aceitar outro
    dia confirmava venda por coincidencia de preco (revisao de 14/12/2026).
    """
    ini, fim = _d(dados["desde"]), _d(dados["ate"])
    datas = [t["data"] for t in trinks_tx if t.get("data")]
    if datas:  # sem isso, em janeiro o dezembro da Stone viraria "venda sem Trinks"
        ini = max(ini, min(datas))
    tr = [t for t in trinks_tx if t.get("data") and ini <= t["data"] <= fim and t.get("valor", 0) > 0]
    st = [{"data": _d(x["dh"]), "valor": x["v"]} for x in dados["vendas"] if ini <= _d(x["dh"]) <= fim]
    usados, ok = set(), set()

    def casar(grupo, valor, dia):
        for s in st:
            if id(s) not in usados and s["data"] == dia and round(abs(s["valor"] - valor), 2) <= 0.01:
                usados.add(id(s)); ok.update(id(t) for t in grupo)
                return

    for t in tr:
        casar([t], t["valor"], t["data"])
    por_cliente = defaultdict(list)
    for t in tr:
        if id(t) not in ok and t.get("cliente"):
            por_cliente[(t["cliente"], t["data"])].append(t)
    for (_, dia), grupo in por_cliente.items():
        if len(grupo) > 1:
            casar(grupo, sum(t["valor"] for t in grupo), dia)

    conf = [t for t in tr if id(t) in ok]
    sobra = [s for s in st if id(s) not in usados]
    ag = dados.get("aguardando") or []
    return ok, {
        "conexao_desde": dados["desde"], "conexao_ate": dados["ate"],
        "conferidas_n": len(conf), "conferidas_v": _r(sum(t["valor"] for t in conf)),
        "sem_venda_n": len(sobra), "sem_venda_v": _r(sum(s["valor"] for s in sobra)),
        "aguardando_n": len(ag), "aguardando_v": _r(sum(a["v"] for a in ag)),
    }


def _ler_agenda(arq: Path, hoje: date) -> tuple:
    """(parcelas que ainda vao cair, condicoes medidas, ate quando a conexao foi lida) ou (None, {}, None)."""
    import json as _ja
    try:
        d = _ja.loads(arq.read_text(encoding="utf-8"))
        if (hoje - date.fromisoformat(d["ate"])).days > 4:
            raise ValueError(f"agenda parada em {d['ate']}")
        # entre `ate` e hoje ja caiu; vencida ate `ate` e sem pagamento e atraso da Stone: continua a receber
        return ([a for a in d["agenda"] if a["data"] >= hoje.isoformat() or a["data"] <= d["ate"]],
                d["condicoes"], d["ate"])
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"[stone] AVISO: sem a agenda da Stone em {arq.parent.name}/, o a receber volta a ser estimativa: {e!r}")
        return None, {}, None


def _bloco_agenda(itens: list, cond: dict, hoje: date, taxa: float, prazo: int) -> dict:
    # taxa e prazo de tabela so valem se nao houve venda dessa modalidade em 60 dias
    prazo = cond.get("prazo_medio", prazo)
    bruto, liq = sum(a["bruto"] for a in itens), sum(a["liq"] for a in itens)
    falta = [(a["liq"], max((date.fromisoformat(a["data"]) - hoje).days, 0)) for a in itens]
    custo = sum(v * TAXA_ANTECIPACAO_MENSAL / 30 * n for v, n in falta)
    return {"bruto": round(bruto, 2), "n": sum(a["n"] for a in itens), "mdr_pct": cond.get("taxa_pct", taxa * 100),
            "liq_espera": round(liq, 2), "liq_antecipar": round(liq - custo, 2), "custo_antecipacao": round(custo, 2),
            "dias_medio_recebimento": prazo, "prazo_dias": prazo,
            "dias_medio_restante": round(sum(v * n for v, n in falta) / liq, 1) if liq else 0}


def ler_em_aberto(arq: Path) -> dict:
    """Lista "Em aberto" da aba Stone, conferida a mao em 15/12/2026 (stone_em_aberto.json, cofre).

    Tipo "aberto" = falta resposta; "par_provavel" = a soma fecha com um par no Trinks, falta confirmar.
    Item sem campo obrigatorio levanta erro: o chamador mostra {"erro":1} em vez de esconder a lista.
    """
    import json as _jab
    d = _jab.loads(arq.read_text(encoding="utf-8"))
    itens = d["itens"]
    for i in itens:
        if (i["tipo"] not in ("aberto", "par_provavel") or isinstance(i["valor"], bool)
                or not isinstance(i["valor"], (int, float)) or i["valor"] <= 0):
            raise ValueError(f"item invalido: {i}")
        date.fromisoformat(i["data"])  # data mal digitada vira erro, nao "5-1" na tela
        if i["via"] not in ("pix", "cartao"):
            raise ValueError(f"item sem via pix ou cartao: {i}")
        for k in ("grupo", "data", "hora", "o_que", "quem"):
            if not i[k]:
                raise ValueError(f"item sem {k}: {i}")
    ab = [i for i in itens if i["tipo"] == "aberto"]
    pp = [i for i in itens if i["tipo"] == "par_provavel"]
    date.fromisoformat(d["conferido_em"])
    baixas = []  # respostas do Rodrigo a linhas que o painel gera sozinho (bate / resolvido / nao_bate)
    for b in d.get("baixas") or []:
        try:
            ok = (b["tipo"] in ("bate", "resolvido", "nao_bate") and b["nivel"] in ("risco", "controle", "confirmar")
                  and not isinstance(b["valor"], bool) and isinstance(b["valor"], (int, float)) and b["valor"] > 0
                  and bool(b["cliente"]) and bool(b["em"]) and len(b["data"]) == 10 and date.fromisoformat(b["data"]))
        except (KeyError, TypeError, ValueError):
            ok = False
        if ok:
            baixas.append(b)
        else:
            print(f"[stone] AVISO: baixa invalida ignorada em {arq.parent.name}/{arq.name}: {b}")
    return {"conferido_em": d["conferido_em"], "base": d.get("base", ""), "itens": itens, "baixas": baixas,
            "aberto_n": len(ab), "aberto_v": _r(sum(i["valor"] for i in ab)),
            "par_n": len(pp), "par_v": _r(sum(i["valor"] for i in pp))}


def processar_stone_csv(csv_path: Path, transacoes_trinks: list, hoje: date | None = None) -> dict | None:
    if not csv_path.exists():
        return None
    hoje = hoje or _hoje_brt()  # BRT · container roda UTC, date.today() daria dia +1 entre 21-00h BRT

    # ==== 1. LER CSV STONE ====
    recs = []
    for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
        try:
            with open(csv_path, encoding=enc, newline="") as f:
                for row in csv.DictReader(f): recs.append(row)
            break
        except Exception:
            continue
    if not recs:
        return None

    # Categorizar Stone
    pix_stone_all = []
    cartao_stone_all = []
    transf_stone = []
    debitos_transacao = []
    pix_enviados = []
    resgates_aplicacao = []

    for r in recs:
        tipo = r.get("Tipo", "")
        mov = r.get("Movimentação", "")
        origem = r.get("Origem", "")
        data = _parse_dt(r.get("Data"))
        valor = _pv(r.get("Valor"))
        tarifa = _pv(r.get("Tarifa"))

        if mov == "Crédito" and (tipo == "Pix" or (tipo == "Transação" and origem and origem != "Desconhecido")):
            pix_stone_all.append({"data": data, "valor": valor, "tarifa": tarifa, "origem": origem or ""})
        elif (mov == "Crédito" and tipo == "Transação"
              and origem in ("", "Desconhecido")
              and "STONE" in (r.get("Origem Instituição") or "").upper()):
            # RESGATE da aplicação: dinheiro voltando da reserva para a conta.
            # Não é entrada nova (não é venda) — é caixa que já estava contabilizado
            # saindo da reserva, normalmente para uma sangria via PIX logo em seguida.
            # Sem esta categoria o resgate ficava invisível e o saldo da reserva só
            # crescia: em 04/09 saíram R$ 28.965,12 para a conta XP e o painel seguiu
            # mostrando o valor como se ainda estivesse aplicado.
            resgates_aplicacao.append({"data": data, "valor": valor})
        elif mov == "Crédito" and tipo == "Recebível de Cartão":
            cartao_stone_all.append({"data": data, "valor": valor})
        elif mov == "Crédito" and tipo == "Transferência entre contas Stone":
            transf_stone.append({"data": data, "valor": valor})
        elif mov == "Débito" and tipo == "Transação":
            debitos_transacao.append({"data": data, "valor": abs(valor)})
        elif mov == "Débito" and tipo == "Pix":
            pix_enviados.append({"data": data, "valor": abs(valor)})

    datas_stone = sorted({r["data"] for r in pix_stone_all + cartao_stone_all if r["data"]})
    ini = datas_stone[0] if datas_stone else None
    fim = datas_stone[-1] if datas_stone else None

    # Ate que HORA o extrato enxerga. O extrato de 18/09/2026 terminava as 08h20
    # — a varredura da manha. Tratar "cobre ate 18/09" como "cobre o dia 18
    # inteiro" transformou tres PIX da tarde em "pagamento que nao caiu".
    ultima_dt_stone = None
    for row in recs:
        data_str = (row.get("Data") or "")[:16]
        for fmt in ["%d/%m/%Y %H:%M", "%d/%m/%Y"]:
            try:
                dt_row = datetime.strptime(data_str, fmt)
                if ultima_dt_stone is None or dt_row > ultima_dt_stone:
                    ultima_dt_stone = dt_row
                break
            except Exception:
                pass

    # ==== 2. NORMALIZAR TRINKS (separa débito D+1 de crédito D+30) ====
    pix_trinks_all = []
    cartao_trinks_all = []
    debito_trinks_all = []
    credito_trinks_all = []
    dinheiro_trinks_all = []
    for t in transacoes_trinks:
        if not t.get("data") or not t.get("meio"): continue
        if t["meio"] in PIX_MEIOS:
            pix_trinks_all.append({"meio": t["meio"],
                                   "data": t["data"], "valor": t["valor"],
                                   "cliente": t.get("cliente", ""),
                                   "data_hora": t.get("data_hora")})
        elif t["meio"] in CARTAO_MEIOS:
            item = {"data": t["data"], "valor": t["valor"], "cliente": t.get("cliente", ""), "meio": t["meio"], "parcelas": t.get("parcelas", 1)}
            cartao_trinks_all.append(item)
            if t["meio"] in DEBITO_MEIOS:
                debito_trinks_all.append(item)
            else:
                credito_trinks_all.append(item)
        elif t["meio"] == "Dinheiro":
            if t["valor"] > 0:
                dinheiro_trinks_all.append({"data": t["data"], "valor": t["valor"], "cliente": t.get("cliente", "")})

    # ==== 3. FUNÇÃO FILTRO POR PERÍODO ====
    def filtrar(items, ini_p, fim_p):
        return [x for x in items if x.get("data") and ini_p <= x["data"] <= fim_p]

    seg = hoje - timedelta(days=hoje.weekday())    # segunda da semana atual
    dom = seg + timedelta(days=6)
    ini_mes = date(hoje.year, hoje.month, 1)
    from calendar import monthrange
    fim_mes = date(hoje.year, hoje.month, monthrange(hoje.year, hoje.month)[1])
    ini_ano = date(hoje.year, 1, 1)
    fim_ano = date(hoje.year, 12, 31)

    periodos = {
        "hoje":   (hoje, hoje),
        "semana": (seg, dom),
        "mes":    (ini_mes, fim_mes),
        "ano":    (ini_ano, fim_ano),
    }

    por_periodo = {}
    for nome, (a, b) in periodos.items():
        por_periodo[nome] = _agregar_periodo(
            filtrar(pix_stone_all, a, b),
            filtrar(pix_trinks_all, a, b),
            filtrar(cartao_stone_all, a, b),
            filtrar(cartao_trinks_all, a, b),
            filtrar(dinheiro_trinks_all, a, b),
        )
        por_periodo[nome]["periodo_ini"] = a.isoformat()
        por_periodo[nome]["periodo_fim"] = b.isoformat()

    # ==== 4. NÃO CONCILIADO CONSOLIDADO (todo o extrato) ====
    matches_all, orf_s_all, orf_t_all = _matchear_pix(pix_stone_all, pix_trinks_all)

    # Cartões: vendas Trinks sem crédito Stone (D+30 pendente)
    cartao_trinks_periodo = filtrar(cartao_trinks_all, ini or hoje, fim or hoje)
    cart_stone_periodo = filtrar(cartao_stone_all, ini or hoje, fim or hoje)
    total_vendido_cart = sum(x["valor"] for x in cartao_trinks_periodo)
    total_recebido_cart = sum(x["valor"] for x in cart_stone_periodo)
    a_receber_total = max(0, total_vendido_cart * 0.965 - total_recebido_cart)
    # A conexao com a Stone diz o liquido e o dia de cada parcela: com ela, nada de estimar.
    agenda, condicoes, agenda_ate = _ler_agenda(csv_path.with_name("stone_cartao.json"), hoje)
    if agenda is not None:
        a_receber_total = sum(a["liq"] for a in agenda)

    # === RECONCILIAÇÕES MANUAIS: filtra órfãos Trinks confirmados fora do Stone ===
    # (ex: PIX que foi feito direto pra conta XP, não passou pelo Stone).
    # Lista vem de data/config.json > reconciliacoes_manuais.itens.
    import json as _json, os as _os
    reconc_manuais = []
    reconc_compostas = []
    try:
        cfg_path = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "data", "config.json")
        _cfg = _json.loads(open(cfg_path, encoding="utf-8").read())
        reconc_manuais = (_cfg.get("reconciliacoes_manuais") or {}).get("itens") or []
        reconc_compostas = (_cfg.get("reconciliacoes_compostas") or {}).get("itens") or []
    except Exception:
        reconc_manuais = []
        reconc_compostas = []

    # === RECONCILIAÇÕES COMPOSTAS: pares explícitos Stone<->Trinks ===
    # Formato: {"stone": [{data,valor,origem_contem}], "trinks": [{data,valor,cliente_contem}], "motivo"}
    # Remove órfãos encontrados dos dois lados ao mesmo tempo.
    def _match_item_stone(orf, item):
        if orf.get("data") != item.get("data"): return False
        if abs(float(orf.get("valor", 0)) - float(item.get("valor", 0))) > 0.01: return False
        token = (item.get("origem_contem") or "").lower().strip()
        if token and token not in (orf.get("origem") or "").lower(): return False
        return True

    def _match_item_trinks(orf, item):
        if orf.get("data") != item.get("data"): return False
        if abs(float(orf.get("valor", 0)) - float(item.get("valor", 0))) > 0.01: return False
        token = (item.get("cliente_contem") or "").lower().strip()
        if token and token not in (orf.get("cliente") or "").lower(): return False
        return True

    orfaos_compostos_resolvidos = []
    for comp in reconc_compostas:
        stone_items = comp.get("stone") or []
        trinks_items = comp.get("trinks") or []
        # Para cada item stone, achar o 1o orfao que bate; mesmo pra trinks
        stone_matches = []
        for it in stone_items:
            for i, orf in enumerate(orf_s_all):
                if i in [m[0] for m in stone_matches]: continue
                if _match_item_stone(orf, it):
                    stone_matches.append((i, orf, it))
                    break
        trinks_matches = []
        for it in trinks_items:
            for i, orf in enumerate(orf_t_all):
                if i in [m[0] for m in trinks_matches]: continue
                if _match_item_trinks(orf, it):
                    trinks_matches.append((i, orf, it))
                    break
        # So aplica se encontrou TODOS os itens dos dois lados
        if len(stone_matches) == len(stone_items) and len(trinks_matches) == len(trinks_items):
            orfaos_compostos_resolvidos.append({
                "stone": [m[1] for m in stone_matches],
                "trinks": [m[1] for m in trinks_matches],
                "diff_esperado": comp.get("diff_esperado"),
                "motivo": comp.get("motivo", ""),
                "confirmado_em": comp.get("confirmado_em"),
            })
            # Remove das listas de orfaos (do fim pro inicio pra nao bagunçar indices)
            for i, _, _ in sorted(stone_matches, key=lambda x: -x[0]):
                orf_s_all.pop(i)
            for i, _, _ in sorted(trinks_matches, key=lambda x: -x[0]):
                orf_t_all.pop(i)

    def _bate_reconc(orf, reconc):
        try:
            if orf.get("data") != reconc.get("data"): return False
            if abs(float(orf.get("valor", 0)) - float(reconc.get("valor", 0))) > 0.01: return False
            token = (reconc.get("cliente_contem") or "").lower().strip()
            if token and token not in (orf.get("cliente") or "").lower(): return False
            return True
        except Exception:
            return False

    orf_t_reconciliados = []
    orf_t_pendentes = []
    for orf in orf_t_all:
        marcado = next((r for r in reconc_manuais if _bate_reconc(orf, r)), None)
        if marcado:
            orf_t_reconciliados.append({**orf, "motivo": marcado.get("motivo", ""), "confirmado_em": marcado.get("confirmado_em")})
        else:
            orf_t_pendentes.append(orf)

    # === FORA DA COBERTURA DO EXTRATO ===
    # Um PIX registrado no Trinks depois do último lançamento do extrato Stone
    # NÃO é um pagamento que não caiu: é um pagamento que o extrato ainda não
    # alcança. Tratar os dois como a mesma coisa transforma extrato atrasado em
    # alarme falso — em 15/09/2026 o briefing das 09h abriu com "15 PIX sem
    # confirmação, R$ 1.599, conferir com cada cliente hoje", e 14 deles
    # (R$ 1.564) eram simplesmente posteriores a 09/09, o último dia do extrato.
    # Sobrava um órfão real de R$ 35.
    # A comparacao e por HORA, nao por dia. Com granularidade de dia, um PIX
    # das 17h de hoje caia no lado errado sempre que o extrato do dia tivesse
    # sido exportado de manha — que e o caso normal.
    fim_cobertura = fim.isoformat() if fim else None
    corte = ultima_dt_stone.isoformat(timespec="minutes") if ultima_dt_stone else None

    def _fora_da_cobertura(o):
        if not corte:
            return False
        # Quando o Trinks nao deu a hora, assume o fim do dia: um PIX sem hora
        # so conta como coberto se o extrato passou da meia-noite seguinte.
        quando = o.get("data_hora") or ((o.get("data") or "") + "T23:59")
        return quando > corte

    if corte:
        orf_t_fora = [o for o in orf_t_pendentes if _fora_da_cobertura(o)]
        orf_t_pendentes = [o for o in orf_t_pendentes if not _fora_da_cobertura(o)]
    else:
        orf_t_fora = []

    valor_orf_stone = sum(o["valor"] for o in orf_s_all)
    valor_orf_trinks = sum(o["valor"] for o in orf_t_pendentes)  # só pendentes contam como risco
    # Recebível de cartão no prazo NÃO é risco (lição de 14/09/2026): fica só em
    # a_receber_d30. Antes ele entrava aqui e inflava o "total em risco".
    total_risco = valor_orf_stone + valor_orf_trinks

    nao_conciliado = {
        "total_valor_risco": _r(total_risco),
        "extrato_cobre_ate": fim_cobertura,
        # Com a hora: "18/09" sozinho parece o dia inteiro, e quase nunca e.
        "extrato_cobre_ate_hora": corte,
        "orfaos_stone_n": len(orf_s_all),
        "orfaos_stone_v": _r(valor_orf_stone),
        "orfaos_stone": orf_s_all[:50],
        "orfaos_trinks_n": len(orf_t_pendentes),
        "orfaos_trinks_v": _r(valor_orf_trinks),
        "orfaos_trinks": orf_t_pendentes[:50],
        # Pendentes de extrato, não de pagamento. Some sozinho quando o Rodrigo
        # exporta um extrato novo; enquanto isso mede o atraso da exportação.
        "orfaos_fora_extrato_n": len(orf_t_fora),
        "orfaos_fora_extrato_v": _r(sum(o["valor"] for o in orf_t_fora)),
        "orfaos_fora_extrato": orf_t_fora[:50],
        "orfaos_trinks_reconciliados_n": len(orf_t_reconciliados),
        "orfaos_trinks_reconciliados_v": _r(sum(o["valor"] for o in orf_t_reconciliados)),
        "orfaos_trinks_reconciliados": orf_t_reconciliados[:50],
        "compostos_resolvidos_n": len(orfaos_compostos_resolvidos),
        "compostos_resolvidos": orfaos_compostos_resolvidos,
        "a_receber_d30": _r(a_receber_total),
        "a_receber_ate": agenda_ate or fim_cobertura,
        "matches_consolidados": len(matches_all),
    }
    _xp = None
    try:
        _arq_xp = Path(__file__).resolve().parent.parent / "data" / "xp_pix_entradas.json"
        if _arq_xp.exists():
            import json as _jxp
            _xp = _jxp.loads(_arq_xp.read_text(encoding="utf-8"))
    except Exception:
        _xp = None
    nao_conciliado["riscos"] = classificar_sobras(orf_s_all, orf_t_pendentes, _xp)

    # ==== 5. FLUXO CAIXA + META ====
    tot_pix_bruto = sum(x["valor"] for x in pix_stone_all)
    tot_pix_tarifa = sum(x["tarifa"] for x in pix_stone_all)
    tot_cart_liq = sum(x["valor"] for x in cartao_stone_all)
    tot_saidas = sum(x["valor"] for x in debitos_transacao)
    tot_retornos = sum(x["valor"] for x in transf_stone)
    fluxo = {
        "entradas_pix_liq": _r(tot_pix_bruto - tot_pix_tarifa),
        "entradas_cartao_liq": _r(tot_cart_liq),
        "transf_stone": _r(tot_retornos),
        "saidas_transacao": _r(tot_saidas),
        "pix_enviados_v": _r(sum(x["valor"] for x in pix_enviados)),
        "pix_enviados_n": len(pix_enviados),
    }

    # ==== 6. APLICAÇÃO RESERVA STONE ====
    # Padrão: cada crédito → débito "Transação" imediato = VARREDURA para a aplicação.
    # As varreduras se acumulam, MENOS os resgates (crédito "Transação" vindo da
    # própria Stone), que são dinheiro voltando da reserva para a conta — em geral
    # às vésperas de uma sangria via PIX para o banco principal.
    from collections import defaultdict
    aportes_dia = defaultdict(float)
    transfer_recebidas_dia = defaultdict(float)
    resgates_dia = defaultdict(float)
    for x in debitos_transacao:
        if x["data"]: aportes_dia[x["data"]] += x["valor"]
    for x in transf_stone:
        if x["data"]: transfer_recebidas_dia[x["data"]] += x["valor"]
    for x in resgates_aplicacao:
        if x["data"]: resgates_dia[x["data"]] += x["valor"]

    tot_resgates = sum(x["valor"] for x in resgates_aplicacao)

    dias_ord = sorted(set(list(aportes_dia.keys()) + list(transfer_recebidas_dia.keys())
                          + list(resgates_dia.keys())))

    # O resgate pode sair MAIOR que o principal, e foi o que aconteceu em 10/10:
    # voltaram R$ 49.591,42 contra R$ 49.510,06 varridos. A diferença não é erro de
    # conta — é o rendimento, que fica invisível dentro da Reserva e só aparece
    # quando o dinheiro volta. A versão anterior fazia saldo = varreduras - resgates
    # e teria mostrado uma reserva de -R$ 81,36 no painel.
    #
    # Modelo certo: o resgate saca do principal até zerá-lo; o que passa disso é
    # RENDIMENTO REALIZADO — medido, não estimado. É a única leitura de rendimento
    # que existe, porque não há extrato da Reserva.
    historico = []
    principal = 0.0
    rendimento_realizado = 0.0
    janelas_medidas = []   # (R$ x dias da janela, rendimento líquido que saiu nela)
    por_dia = {}           # só os dias com movimento, para o histórico do painel
    if dias_ord:
        soma_rs_dias_janela = 0.0
        d = dias_ord[0]
        while d <= hoje:
            s = aportes_dia.get(d, 0)
            g = resgates_dia.get(d, 0)
            principal += s
            rend_do_dia = 0.0
            if g > 0:
                # Fecha a janela com os saldos de fim de dia ANTERIORES a este resgate:
                # é o R$ x dias que de fato rendeu o que está voltando agora.
                do_principal = min(g, principal)
                principal -= do_principal
                rend_do_dia = g - do_principal          # excedente = rendimento que saiu
                rendimento_realizado += rend_do_dia
                if soma_rs_dias_janela > 0 and rend_do_dia > 0:
                    janelas_medidas.append((soma_rs_dias_janela, rend_do_dia))
                soma_rs_dias_janela = 0.0
            else:
                soma_rs_dias_janela += principal        # saldo de fim de dia
            if s or g or transfer_recebidas_dia.get(d, 0):
                por_dia[d] = {
                    "data": d.isoformat(),
                    "aporte": _r(s),
                    "resgate": _r(g),
                    "rendimento_realizado": _r(rend_do_dia),
                    "transf_recebida": _r(transfer_recebidas_dia.get(d, 0)),
                    "saldo_aplicado_acum": _r(principal),
                }
            d += timedelta(days=1)
    historico = [por_dia[k] for k in sorted(por_dia)]
    saldo_reserva = principal

    # TAXA MEDIDA. A premissa anterior era CDI ~14,5% a.a. (1,13%/mês) e a sangria de
    # 10/10 mostrou que ela errava por ~4x: estimava R$ 339,87 de rendimento onde
    # entraram R$ 81,36. Parte da diferença é imposto — IOF morde o rendimento de
    # aplicação resgatada antes de 30 dias (aqui o dinheiro tinha 17 dias médios) e
    # o IR é 22,5% abaixo de 180 dias. Pelo modelo, IOF + IR levariam os R$ 339,87
    # para ~R$ 151, ainda o dobro do que entrou: o resto não dá para separar, porque
    # o extrato traz um número só, sem decomposição.
    # Então a projeção passa a usar a taxa LÍQUIDA medida — o que de fato chega na
    # empresa — e cai para o CDI apenas enquanto não houver nenhuma medição.
    CDI_DIA_PCT_FALLBACK = 1.13 / 30
    if janelas_medidas:
        tot_rs_dias = sum(w for w, _ in janelas_medidas)
        tot_rend = sum(r for _, r in janelas_medidas)
        taxa_dia_pct = (tot_rend / tot_rs_dias * 100) if tot_rs_dias > 0 else 0.0
        taxa_origem = "medida nas sangrias do próprio extrato"
    else:
        taxa_dia_pct = CDI_DIA_PCT_FALLBACK
        taxa_origem = "estimada por CDI ~14,5% a.a. — nenhuma sangria para medir ainda"

    # Rendimento ainda dentro da Reserva, sobre o saldo que sobrou depois do último
    # resgate (o anterior já saiu e está contado em rendimento_realizado).
    ultimo_resgate_d = max((d for d, v in resgates_dia.items() if v > 0), default=None)
    saldo_dia_acum = 0.0
    soma_saldo_dias_atual = 0.0
    rendimento_periodo_r = 0.0
    rendimento_atual_r = 0.0
    if dias_ord:
        d = dias_ord[0]
        while d <= hoje:
            saldo_dia_acum += aportes_dia.get(d, 0) - resgates_dia.get(d, 0)
            if saldo_dia_acum < 0: saldo_dia_acum = 0.0
            rendimento_periodo_r += saldo_dia_acum * taxa_dia_pct / 100
            if ultimo_resgate_d is None or d > ultimo_resgate_d:
                soma_saldo_dias_atual += saldo_dia_acum
                rendimento_atual_r += saldo_dia_acum * taxa_dia_pct / 100
            d += timedelta(days=1)

    # "dias médios" = quantos dias o saldo ATUAL equivale a ter ficado aplicado
    dias_medio_aporte = soma_saldo_dias_atual / saldo_reserva if saldo_reserva > 0 else 0
    rendimento_estimado_r = rendimento_atual_r
    rendimento_estimado_pct = (rendimento_atual_r / saldo_reserva * 100) if saldo_reserva > 0 else 0

    aplicacao_reserva = {
        "saldo_aplicado": _r(saldo_reserva),
        "total_aportes_periodo": _r(tot_saidas),
        "total_resgates_periodo": _r(tot_resgates),
        "resgates_n": len(resgates_aplicacao),
        "ultimo_resgate": max((x["data"] for x in resgates_aplicacao if x["data"]), default=None),
        "transf_recebidas_periodo": _r(tot_retornos),
        "dias_medio_aporte": round(dias_medio_aporte, 1),
        "rendimento_estimado_pct": round(rendimento_estimado_pct, 2),
        "rendimento_estimado_r": _r(rendimento_estimado_r),
        "rendimento_periodo_r": _r(rendimento_periodo_r),
        "saldo_com_rendimento_estimado": _r(saldo_reserva + rendimento_estimado_r),
        # MEDIDO, não estimado: o que o resgate trouxe acima do principal varrido.
        # Única leitura real de rendimento que existe, já líquida de IOF e IR.
        "rendimento_realizado": _r(rendimento_realizado),
        "taxa_medida_mes_pct": round(taxa_dia_pct * 30, 3),
        "taxa_origem": taxa_origem,
        "sangrias_medidas": len(janelas_medidas),
        # Projeção dos próximos 30 dias sobre o saldo de HOJE, pela taxa acima.
        "rendimento_30d_est": _r(saldo_reserva * taxa_dia_pct * 30 / 100),
        # O saldo oficial da Reserva segue ilegível no dia a dia: o extrato que chega
        # é o da CONTA. A diferença é que agora, a cada sangria, o rendimento aparece
        # de uma vez — é o único momento em que a Reserva se revela.
        "saldo_oficial_disponivel": False,
        "historico_dias": len(historico),
        "ultimos_movs": historico[-10:],
        "obs": ("Saldo = varreduras menos resgates, onde o resgate saca do principal e o "
                "excedente é rendimento que saiu. 'Realizado' é medido no extrato; a "
                "projeção usa a taxa líquida medida nas sangrias, não a premissa de CDI "
                "— a sangria de 10/10 mostrou que o CDI cheio errava por ~4x."),
    }
    if aplicacao_reserva["ultimo_resgate"]:
        aplicacao_reserva["ultimo_resgate"] = aplicacao_reserva["ultimo_resgate"].isoformat()

    recebiveis_lista = [{"data": r["data"].isoformat() if r["data"] else None, "valor": _r(r["valor"])}
                       for r in sorted(cartao_stone_all, key=lambda x: x["data"] or date.min)]

    # ==== ANÁLISE DE ANTECIPAÇÃO (sobre o que ainda NÃO foi liberado) ====
    # A versão anterior somava as vendas do MÊS CORRENTE inteiro. Isso dava um número
    # que não fechava com o "aguardando liberação" por dois motivos ao mesmo tempo:
    #   1. incluía o débito do mês, que cai em D+1 e a essa altura já caiu — não dá
    #      para antecipar dinheiro que já está na conta;
    #   2. excluía o crédito 1x do mês ANTERIOR, que cai em D+30 e é justamente o
    #      grosso da fila de liberação.
    # Agora cada venda tem uma data prevista de liberação (D+1 débito · D+30 crédito)
    # e só entra na conta o que ainda não venceu. O custo da antecipação é proporcional
    # aos dias que faltam para cada venda, não 1,66% cheio para todo mundo.
    PRAZO_DIAS = {"debito": 1, "credito1x": 30}

    def _pendentes(vendas, prazo):
        out = []
        for x in vendas:
            if not x.get("data"): continue
            libera = x["data"] + timedelta(days=prazo)
            if libera > hoje:
                out.append({**x, "libera": libera, "dias_restantes": (libera - hoje).days})
        return out

    def _bloco_antec(vendas, mdr, prazo):
        bruto = sum(x["valor"] for x in vendas)
        liq_espera = bruto * (1 - mdr)
        # custo pro-rata: taxa mensal / 30 × dias que faltam, venda a venda
        custo = sum(x["valor"] * (1 - mdr) * TAXA_ANTECIPACAO_MENSAL / 30 * x["dias_restantes"]
                    for x in vendas)
        dias_med = (sum(x["valor"] * x["dias_restantes"] for x in vendas) / bruto) if bruto else 0
        return {
            "bruto": _r(bruto), "n": len(vendas),
            "mdr_pct": mdr * 100,
            "liq_espera": _r(liq_espera),
            "liq_antecipar": _r(liq_espera - custo),
            "custo_antecipacao": _r(custo),
            # prazo contratual da modalidade (D+N). NÃO mexer no significado: o ciclo
            # de caixa do painel lê este campo como o D+N da liquidação.
            "dias_medio_recebimento": prazo,
            # dias que ainda faltam, ponderados por valor — é o que precifica a antecipação
            "dias_medio_restante": round(dias_med, 1),
            "prazo_dias": prazo,
        }

    debito_pend = _pendentes(debito_trinks_all, PRAZO_DIAS["debito"])
    credito_pend = _pendentes(credito_trinks_all, PRAZO_DIAS["credito1x"])
    b_deb = _bloco_antec(debito_pend, TAXA_MDR["debito"], PRAZO_DIAS["debito"])
    b_cre = _bloco_antec(credito_pend, TAXA_MDR["credito1x"], PRAZO_DIAS["credito1x"])

    tot_liq_espera_calc = b_deb["liq_espera"] + b_cre["liq_espera"]
    tot_custo = b_deb["custo_antecipacao"] + b_cre["custo_antecipacao"]

    # NORMALIZAÇÃO: o extrato Stone (a_receber_total) é a fonte oficial do que
    # vai efetivamente cair. O tot_liq_espera_calc parte de estimativa (MDR
    # fixo × vendas Trinks) e diverge (venda antiga fora da janela, MDR
    # negociado diferente, timing de captura). Escalamos débito e crédito
    # proporcionalmente pra somar = a_receber_extrato, mantendo o breakdown
    # útil (% crédito × débito, dias médios) mas fechando 1:1 com o dinheiro
    # real que a Stone garante liberar.
    if tot_liq_espera_calc > 0 and a_receber_total > 0:
        scale = a_receber_total / tot_liq_espera_calc
        for bloco in (b_deb, b_cre):
            bloco["bruto"] = _r(bloco["bruto"] * scale)
            bloco["liq_espera"] = _r(bloco["liq_espera"] * scale)
            bloco["liq_antecipar"] = _r(bloco["liq_antecipar"] * scale)
            bloco["custo_antecipacao"] = _r(bloco["custo_antecipacao"] * scale)
        tot_custo = tot_custo * scale
    tot_liq_espera = a_receber_total if a_receber_total > 0 else tot_liq_espera_calc

    # Fila de liberação por semana — quando cada lote cai, se não antecipar.
    # Escala tb pelo mesmo fator (soma bate com extrato Stone).
    fila = defaultdict(float)
    for x in debito_pend + credito_pend:
        fila[x["libera"].isoformat()] += x["valor"]
    _scale_cron = (a_receber_total / sum(fila.values())) if (a_receber_total > 0 and sum(fila.values()) > 0) else 1
    cronograma = [{"data": d, "bruto": _r(v * _scale_cron)} for d, v in sorted(fila.items())]

    if agenda is not None:
        b_deb, b_cre = (_bloco_agenda([a for a in agenda if a["tipo"] == t], condicoes.get(t) or {}, hoje, TAXA_MDR[m], PRAZO_DIAS[m])
                        for t, m in (("debito", "debito"), ("credito", "credito1x")))
        tot_custo = b_deb["custo_antecipacao"] + b_cre["custo_antecipacao"]
        tot_liq_espera = a_receber_total
        por_dia = defaultdict(float)
        for a in agenda:
            por_dia[a["data"]] += a["liq"]
        cronograma = [{"data": d, "liq": _r(v)} for d, v in sorted(por_dia.items())]

    tot_bruto = _r(b_deb["bruto"] + b_cre["bruto"])
    tot_custo_r = _r(tot_custo)
    antecipacao = {
        "debito": b_deb,
        "credito": b_cre,
        "total": {
            "bruto": tot_bruto,
            "liq_espera": _r(tot_liq_espera),
            "liq_antecipar": _r(tot_liq_espera - tot_custo_r),
            "custo_antecipacao": tot_custo_r,
            "custo_pct": round(tot_custo_r / max(tot_liq_espera, 1) * 100, 2),
        },
        # Confronto com o "aguardando liberação" do card de reconciliação. Os dois
        # números medem a mesma fila por caminhos diferentes: este parte das vendas
        # do Trinks ainda não vencidas; o outro parte do extrato Stone (vendido menos
        # creditado). Uma diferença pequena é normal (MDR médio × MDR por modalidade,
        # venda registrada fora do horário do extrato); uma diferença grande é sinal
        # de recebível atrasado e merece conferência no app da Stone.
        "confronto_a_receber": {
            "a_receber_extrato": _r(a_receber_total),
            "pendente_vendas": _r(tot_liq_espera),
            "diferenca": _r(tot_liq_espera - a_receber_total),
        },
        "agenda_real": agenda is not None,
        "cronograma_liberacao": cronograma,
        "taxa_antecipacao_mensal_pct": TAXA_ANTECIPACAO_MENSAL * 100,
        "obs": ("Valor líquido e data de cada parcela, lidos da conexão com a Stone." if agenda is not None else
                "ESTIMATIVA, sem a conexão com a Stone. Só vendas ainda não liberadas (débito D+1 · crédito 1x D+30). Taxas Stone "
                "oficiais SIIBELLO (Débito 1,46% · Crédito 1x 2,08% · Antecipação Automática "
                "1,66% a.m., cobrada pro-rata pelos dias que faltam). Todas as vendas são 1x."),
    }

    # ==== 7. GAP TEMPORAL Trinks × Stone (vendas apos ultimo lancamento CSV) ====
    # Trinks é ao vivo · CSV Stone é snapshot manual. Vendas Trinks feitas APÓS a última
    # movimentação do CSV Stone naturalmente NÃO aparecem na reconciliação.
    from datetime import datetime as _dt
    # ultima_dt_stone ja foi calculada la em cima, junto com ini/fim.

    # Cartao confirmado pela conexao com a Stone nao e "sem conferencia". Pix segue no extrato.
    confirmadas, conexao = set(), None
    arq_cartao = csv_path.with_name("stone_cartao.json")
    if arq_cartao.exists():
        import json as _jc
        try:
            confirmadas, conexao = conferir_cartao(
                [t for t in transacoes_trinks if t.get("meio") in CARTAO_MEIOS],
                _jc.loads(arq_cartao.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError) as e:
            confirmadas, conexao = set(), {"erro": 1}
            print(f"[stone] ERRO na conexao de cartao ({arq_cartao.name}), cartao fica sem conferencia: {e}")

    em_aberto = None
    arq_ab = csv_path.with_name("stone_em_aberto.json")
    if arq_ab.exists():
        try:
            em_aberto = ler_em_aberto(arq_ab)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            em_aberto = {"erro": 1}
            print(f"[stone] ERRO na lista Em aberto ({arq_ab.name}), a aba avisa que ela esta indisponivel: {e}")
    else:
        print(f"[stone] AVISO: sem {arq_ab.name} em {arq_ab.parent.name}/ (cofre fechado?); a aba fica sem a lista Em aberto")

    # Lista unica "o que pede explicacao" + "em aberto", com possiveis pares (scripts/stone_pendencias.py).
    try:
        from stone_pendencias import montar, resumo
        manual = (em_aberto or {}).get("itens", [])
        rk = nao_conciliado["riscos"]
        linhas_pend = montar(rk["itens"], manual, (em_aberto or {}).get("baixas", []))
        vivos = {r["id"] for r in linhas_pend}  # baixado sai tambem do total e da frase do card
        rk["itens"] = [i for k, i in enumerate(rk["itens"]) if f"p{k}" in vivos]
        rk.update(_totais_riscos(rk["itens"], rk["recebido_xp_n"], rk["recebido_xp_v"], bool(rk["xp_cobre_ate"])))
        _tirar_resolvidos(nao_conciliado, por_periodo, orf_s_all, orf_t_pendentes)
        pendencias = {"itens": linhas_pend, **resumo(linhas_pend),
                      "conferido_em": (em_aberto or {}).get("conferido_em"), "base": (em_aberto or {}).get("base", ""),
                      "manual_erro": bool(em_aberto and em_aberto.get("erro")),
                      "manual_ausente": em_aberto is None}
    except Exception as e:  # qualquer falha aqui nao pode derrubar a conciliacao inteira
        pendencias = {"erro": 1}
        print(f"[stone] ERRO na lista unica de pendencias, a aba avisa que ela esta indisponivel: {e!r}")

    vendas_apos = []
    if ultima_dt_stone:
        limite = ultima_dt_stone
        for t in transacoes_trinks:
            if not t.get("data") or not t.get("meio"): continue
            if t["meio"] not in (*CARTAO_MEIOS, *PIX_MEIOS): continue
            if id(t) in confirmadas: continue
            # usa datetime completo se disponível, senão fim do dia
            t_dt = t.get("data_hora") or _dt.combine(t["data"], _dt.max.time())
            if t_dt > limite:
                vendas_apos.append({
                    "data": t_dt.isoformat(timespec="minutes") if hasattr(t_dt, 'isoformat') else t["data"].isoformat(),
                    "valor": _r(t["valor"]),
                    "meio": t["meio"],
                    "cliente": t.get("cliente", ""),
                    "pagamento": "Pix" if t["meio"] in PIX_MEIOS else "Cartão",
                    "profissional": t.get("profissional") or "NÃO VEJO",
                })

    gap_trinks_stone = {
        "ultima_data_stone": ultima_dt_stone.isoformat() if ultima_dt_stone else None,
        "vendas_trinks_apos_n": len(vendas_apos),
        "vendas_trinks_apos_v": _r(sum(x["valor"] for x in vendas_apos)),
        "vendas_apos_lista": vendas_apos[:50],
        "cartao_conexao": conexao,
        "em_aberto": em_aberto,
        "pendencias": pendencias,
        "horas_desatualizado": round((_agora_brt_naive() - ultima_dt_stone).total_seconds() / 3600, 1) if ultima_dt_stone else 0,
    }

    return {
        "periodo_ini": ini.isoformat() if ini else None,
        "periodo_fim": fim.isoformat() if fim else None,
        "total_lancamentos": len(recs),
        # taxa cobrada pelo Stone sobre volume PIX (custo médio efetivo)
        "pix_tarifa_pct": round(tot_pix_tarifa / max(tot_pix_bruto, 1) * 100, 3),
        # alias de compat — some quando o front for atualizado
        "taxa_pix_pct": round(tot_pix_tarifa / max(tot_pix_bruto, 1) * 100, 3),
        "nao_conciliado": nao_conciliado,
        "por_periodo": por_periodo,
        "fluxo_caixa": fluxo,
        "recebiveis_cartao": recebiveis_lista,
        "antecipacao_analise": antecipacao,
        "aplicacao_reserva": aplicacao_reserva,
        "gap_trinks_stone": gap_trinks_stone,
    }
