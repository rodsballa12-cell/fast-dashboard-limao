"""Despacho ao squad conteudo-fast-limao (Rodrigo, 22/12/2026: cada agente na sua area).

Uso:
  python scripts/marketing/despachar_squad.py <agente> <pedido.txt|"texto">   -> imprime o prompt do subagente e grava a linha no registro
  python scripts/marketing/despachar_squad.py --concluir <agente> <arquivo_entregue> [APROVADO|REPROVADO|ENTREGUE]
  python scripts/marketing/despachar_squad.py --conferir <arquivo_da_peca>     -> exit 0 so se houver criador + Vera APROVADO

O prompt manda o subagente ler a ficha oficial (agents/<nome>-*.agent.md) e as regras do vault.
Quem chama (Claude) cola o prompt no Agent. Nada aqui publica, agenda ou envia.
"""
import sys, glob, os, datetime, json

AGENTES = r"C:/Users/rods_/dev/opensquad/squads/conteudo-fast-limao/agents/"
REGRAS = (r"C:/Users/rods_/OneDrive/Documentos/Obsidian Vault/Cerebro_Claude/02-PROJETOS/"
          r"Franquia_FAST_Limao/78_OpenSquad/saidas/conteudo-fast-limao/Regras/")
LOG = r"C:/Users/rods_/OneDrive/Franquia - FAST/Claude/Marketing/Squad/_despachos.jsonl"


def ficha(nome):
    # ficha atual = <nome>-*.agent.md, sem os backups "_v-anterior"
    achados = [p for p in glob.glob(AGENTES + nome.lower() + "-*.agent.md") if "anterior" not in p.lower()]
    if len(achados) != 1:
        sys.exit(f"ERRO: ficha de '{nome}' nao achada ou ambigua: {achados}")
    return achados[0].replace("\\", "/")


def registra(reg):
    reg["quando"] = datetime.datetime.now().isoformat(timespec="seconds")
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(reg, ensure_ascii=False) + "\n")


def ler():
    if not os.path.exists(LOG):
        return []
    return [json.loads(l) for l in open(LOG, encoding="utf-8") if l.strip()]


def main(a):
    if a and a[0] == "--concluir":
        _, ag, arq = a[:3]; res = a[3] if len(a) > 3 else "ENTREGUE"
        registra({"tipo": "conclusao", "agente": ag.lower(), "arquivo": arq.replace("\\", "/"), "resultado": res})
        print("registrado:", ag, res, arq); return 0
    if a and a[0] == "--conferir":
        arq = a[1].replace("\\", "/"); h = [r for r in ler() if r.get("tipo") == "conclusao" and r.get("arquivo") == arq]
        criador = [r for r in h if r["agente"] != "vera" and r["resultado"] == "ENTREGUE"]
        vera = [r for r in h if r["agente"] == "vera" and r["resultado"] == "APROVADO"]
        # a Vera vale so se veio depois da ultima entrega (peca mudou -> revisar de novo)
        ok = bool(criador and vera and vera[-1]["quando"] >= criador[-1]["quando"])
        print("criador:", sorted({r["agente"] for r in criador}) or "NENHUM", "| vera aprovada depois:", "SIM" if ok else "NAO")
        return 0 if ok else 1
    if len(a) < 2:
        sys.exit(__doc__)
    ag = a[0]; pedido = open(a[1], encoding="utf-8").read() if os.path.isfile(a[1]) else a[1]
    f = ficha(ag)
    registra({"tipo": "despacho", "agente": ag.lower(), "pedido": pedido[:300]})
    print(f"""Voce e {ag.capitalize()}, do squad conteudo-fast-limao da FAST Escova e Spa Limao. Faca SOMENTE o seu papel; nao faca o de outros agentes, nao publique, nao agende, nao envie mensagem.
Leia antes, nesta ordem: 1) sua ficha: {f} (inclusive os blocos de atualizacao no fim; valem sobre o texto de cima); 2) {REGRAS}LEIA_ANTES_DE_AGIR.md e o que ele manda ler; 3) {REGRAS}REGRAS_FIXAS_ler_antes_de_produzir.md (inclusive a excecao da REGRA 0 de 22/12/2026).
O que nao conseguir ler ou verificar, escreva NAO VEJO; nunca invente.
PEDIDO (5 linhas: o que, para quando, fonte, onde gravar, o que nao fazer):
{pedido}
Entregue: caminho do arquivo gravado + 3 linhas de resumo + NAO VEJO. Texto longo vai no arquivo, nao na mensagem.""")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
