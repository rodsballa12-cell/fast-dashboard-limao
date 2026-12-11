"""Teste de valor do marketing (10/12/2026, Rodrigo): custo dos agentes x o que voltou, por semana.

Uso: python -X utf8 scripts/valor_marketing.py 2026-12-14 2026-12-20 [2026-12-07 2026-12-13]
Sem o 2º período, compara com o mesmo número de dias imediatamente antes. Só lê; não grava nada.
Fontes: ~/.claude/metrics/costs.jsonl (custo estimado pelo hook, cumulativo por sessão),
data/*/midias_sociais.json (posts, alcance, seguidores, conversas pagas) e
data/*/clientes_lista_cache.json (clientes novos no Trinks, pela data de cadastro).
Datas em horário de Brasília. Número que a fonte não cobre sai como NÃO VEJO.
"""
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
CUSTOS = Path.home() / ".claude" / "metrics" / "costs.jsonl"
LOJAS = {"Escova": RAIZ / "data", "Spa": RAIZ / "data" / "spa"}
BRT = ZoneInfo("America/Sao_Paulo")
# Tarefas agendadas do squad de marketing (lista do Mapa de Rotinas, 10/12/2026) e o cargo /marketing.
MARKETING = re.compile(
    r"^(marketing-|tendencias-|atendimento-dms|conferencia-publicacao|auditoria-|alerta-entrega|"
    r"datas-comerciais|mapa-|squad-|publicador-|valter-|trafego-pago|limpa-midia|marketing$)"
)
NV = "NÃO VEJO"


def dia_brt(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(BRT).date().isoformat()


def custo_marketing(ini, fim):
    """US$ das tarefas de marketing no período e quantas sessões ficaram sem tarefa identificada.

    O hook grava o custo ACUMULADO da sessão; cada linha soma ao dia dela só o que cresceu desde a anterior,
    então sessão que atravessa dias reparte o custo certo.
    """
    if not CUSTOS.exists():
        return None, {}, 0
    regs = []
    for linha in CUSTOS.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(linha)
            regs.append((r["timestamp"], r["session_id"], float(r["estimated_cost_usd"]), r.get("transcript_path", "")))
        except (ValueError, KeyError, TypeError):
            continue
    if not regs or dia_brt(min(regs)[0]) > ini:
        return None, {}, 0  # o hook só começou a gravar depois do início do período: NÃO VEJO, não zero
    anterior, caminho, por_sessao = {}, {}, defaultdict(float)
    for ts, sid, v, p in sorted(regs):
        inc = max(v - anterior.get(sid, 0.0), 0.0)
        anterior[sid] = max(v, anterior.get(sid, 0.0))
        caminho[sid] = p
        if ini <= dia_brt(ts) <= fim:
            por_sessao[sid] += inc
    por_tarefa, sem_tarefa = defaultdict(float), 0
    for sid, v in por_sessao.items():
        tarefa = tarefa_da_sessao(caminho[sid])
        if tarefa is None:
            sem_tarefa += 1
        elif MARKETING.match(tarefa):
            por_tarefa[tarefa] += v
    return (sum(por_tarefa.values()) if por_tarefa else None), dict(por_tarefa), sem_tarefa


def tarefa_da_sessao(p):
    """Tarefa agendada (ou cargo /comando) dona da sessão, pelas primeiras mensagens do usuário."""
    vistos = 0
    try:
        with open(p, encoding="utf-8") as f:
            for linha in f:
                try:
                    r = json.loads(linha)
                except ValueError:
                    continue
                if r.get("type") != "user":
                    continue
                c = json.dumps((r.get("message") or {}).get("content"), ensure_ascii=False)
                m = re.search(r'scheduled-task name=\\*"([\w-]+)', c) or re.search(r"<command-name>/([\w-]+)", c)
                if m:
                    return m.group(1)
                vistos += 1
                if vistos >= 3:
                    break
    except OSError:
        pass
    return None


def ler(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def soma_serie(serie, campo, ini, fim):
    """Soma o campo nos dias do período; None se a série não cobre o período inteiro."""
    dias = {s.get("data"): s.get(campo) for s in serie or []}
    d, d1, total = date.fromisoformat(ini), date.fromisoformat(fim), 0
    while d <= d1:
        v = dias.get(d.isoformat())
        if v is None:
            return None
        total += v
        d += timedelta(days=1)
    return total


def loja(pasta, ini, fim):
    m = ler(pasta / "midias_sociais.json") or {}
    ig = m.get("instagram") or {}
    hist = ig.get("posts_hist")
    posts = None
    if hist and ini >= min(p.get("data") or "9999" for p in hist):  # histórico não alcança o início: NÃO VEJO
        posts = sum(1 for p in hist if ini <= (p.get("data") or "") <= fim)
    cli = ler(pasta / "clientes_lista_cache.json")
    novos = None
    if cli and (cli.get("gerado_em") or "")[:10] > fim:  # cache do próprio dia final não cobre o dia inteiro
        novos = sum(1 for c in cli.get("payload") or [] if ini <= (c.get("dataCadastro") or "")[:10] <= fim)
    return {
        "posts no feed/reels": posts,
        "alcance orgânico": soma_serie(ig.get("serie_diaria_90d"), "reach", ini, fim),
        "novos seguidores": soma_serie(ig.get("serie_diaria_90d"), "novos_seguidores", ini, fim),
        "conversas pagas (Meta)": soma_serie((m.get("meta_ads") or {}).get("serie_diaria_90d"), "conversas_msg", ini, fim),
        "clientes novos no Trinks": novos,
    }


def periodo(ini, fim):
    custo, det, sem = custo_marketing(ini, fim)
    return {"custo": custo, "detalhe": det, "sem_tarefa": sem, "lojas": {n: loja(p, ini, fim) for n, p in LOJAS.items()}}


def fmt(v):
    return NV if v is None else f"{v:,.0f}".replace(",", ".")


def main(a):
    ini, fim = a[0], a[1]
    d0, d1 = date.fromisoformat(ini), date.fromisoformat(fim)
    if d0 > d1:
        sys.exit("início depois do fim")
    if len(a) == 4:
        ini0, fim0 = a[2], a[3]
    else:
        n = (d1 - d0).days + 1
        ini0, fim0 = (d0 - timedelta(days=n)).isoformat(), (d0 - timedelta(days=1)).isoformat()
    novo, velho = periodo(ini, fim), periodo(ini0, fim0)
    print(f"Teste de valor do marketing · {ini}→{fim} contra {ini0}→{fim0}")
    if fim >= datetime.now(BRT).date().isoformat():
        print("⚠️ O período inclui hoje: os números do dia ainda estão incompletos.")
    for rot, p in (("agora", novo), ("antes", velho)):
        c = p["custo"]
        print(f"Custo dos agentes de marketing ({rot}): " + (NV if c is None else f"US$ {c:.2f}")
              + (f" · {p['sem_tarefa']} sessões sem tarefa identificada (conversas ou custo não atribuído)" if p["sem_tarefa"] else ""))
    for nome in LOJAS:
        print(f"\n{nome}")
        for k, v in novo["lojas"][nome].items():
            print(f"  {k}: {fmt(v)} (antes {fmt(velho['lojas'][nome][k])})")
    conv = [novo["lojas"][n]["conversas pagas (Meta)"] for n in LOJAS]
    if novo["custo"] is not None and None not in conv and sum(conv):
        print(f"\nUS$ de agente por conversa: {novo['custo'] / sum(conv):.2f} (regra do teste: acima de 10 → propor cortar a criação pela metade)")
    else:
        print("\nUS$ de agente por conversa: " + NV)
    print("Limite: conversas pagas dependem da verba da agência, não só do squad; semana contra semana não prova causa.")
    print("\nCusto por tarefa (agora):")
    for t, v in sorted(novo["detalhe"].items(), key=lambda x: -x[1]):
        print(f"  {t}: US$ {v:.2f}")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 5):
        sys.exit(__doc__)
    main(sys.argv[1:])
