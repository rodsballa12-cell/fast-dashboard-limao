#!/usr/bin/env python3
"""Escritório da FAST Limão: quem do squad trabalhou e o que o Conselho pediu.

Por que existe (16/12/2026): o Rodrigo viu um "escritório de agentes" no
Instagram e perguntou o que faltava ao squad. A análise do squad já era
melhor; faltavam duas coisas, e este script alimenta as duas:

1. **Painel dos cargos** — para cada um dos sete cargos, nos últimos 7 dias:
   se a ata saiu, a que horas, de onde (PC ou nuvem), a cor da SITUAÇÃO e a
   primeira manchete dos FATOS. A ata de 08/12 não existe e ninguém viu.
2. **Fila de decisões** — dos 41 pedidos do Conselho em dezembro até 15/12,
   só 17 tinham resposta registrada; o mesmo recado voltava noite após noite.
   Aqui cada pedido vem com o status, quantas noites já apareceu, para quem é
   o recado e o texto pronto para copiar.

O destino é a aba **Escritório** do painel Ritmo Fast (Artifact privado do
Rodrigo, decisão dele em 17/12/2026: "plugar no Ritmo Fast como uma aba"). Os
dados ficam no banco privado do Ritmo Fast, nas coleções `escritorio_painel`,
`escritorio_decisoes` e `escritorio_respostas`; nunca no código do painel,
que também vai para o GitHub Pages (público), onde a aba fica escondida. O
Rodrigo responde sim/não na aba, no celular; a resposta fica em
`escritorio_respostas/<id>`. Quem tem a ferramenta de Artifact lê essas
respostas e roda `aplicar`, que registra no arquivo da decisão com a mesma
regra do `responder_conselho.py`.

**Nada aqui envia mensagem a ninguém.** O recado fica pronto para o Rodrigo
copiar e mandar (regra do CLAUDE.md: mensagem só com aprovação dele).

**Nada aqui é gravado no git.** O repositório é público e os recados citam
nomes de clientes e da equipe: a saída vai para /tmp (ou o caminho que você
passar), e de lá só para o banco do Artifact privado.

Uso:
  python scripts/escritorio.py exportar                 # grava /tmp/escritorio.json
  python scripts/escritorio.py exportar saida.json
  python scripts/escritorio.py aplicar respostas.json   # [{"id":..., "resposta":"sim"|"não", "nota":...}]
  python scripts/escritorio.py aplicar respostas.json --simular
  python scripts/escritorio.py lote /tmp/escritorio.json /tmp/escritorio_lote   # um arquivo por documento

Painel: Ritmo Fast, https://claude.ai/artifact/3hfZcJU65a4VfNy8VYjmWD (id 15dfcafd-894b-4c77-85ec-ba6e6c1c868e), aba Escritório.
Roteiro de quem atualiza: docs/rotinas/escritorio.md.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ATAS = RAIZ / "docs" / "atas"
DECISOES = RAIZ / "docs" / "decisoes"
BRT = timezone(timedelta(hours=-3))

sys.path.insert(0, str(Path(__file__).resolve().parent))
from responder_conselho import registrar, titulo_curto  # noqa: E402
from decisoes_abertas import PRAZO_RESPOSTA_DIAS  # noqa: E402

CARGOS = [
    ("memoria", "Memória", "a gente já tentou isso?"),
    ("marketing", "Marketing", "o dinheiro virou cliente?"),
    ("financeiro", "Financeiro", "sobrou quanto?"),
    ("relacionamento", "Relacionamento", "o cliente volta?"),
    ("pessoas", "Pessoas", "a equipe dá conta?"),
    ("operacao-diaria", "Operação", "a casa está cheia?"),
    ("conselho", "Conselho", "o que só aparece no cruzamento?"),
]
DIAS_PAINEL = 7
DIAS_FILA = 14

# Para quem vai o recado. A ordem importa: o primeiro que casar ganha.
DESTINOS = [
    ("recepcao_spa", "Recepção do Spa", r"recep[cç][aã]o do spa"),
    ("recepcao_escova", "Recepção da Escova", r"recep[cç][aã]o da escova"),
    ("carollina", "Carollina", r"carollina"),
    ("agencia", "Agência (Beleza Boost)", r"ag[eê]ncia|beleza boost"),
    ("lucas", "Lucas", r"\blucas\b"),
    ("stone", "Stone", r"\bstone\b.*mensagem|mensagem.*\bstone\b|manda hoje [àa] stone"),
    ("sessao_pc", "Sessão do PC", r"sess[aã]o do pc"),
]
VOCE = ("voce", "Você")

VAZIAS = {"a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "em", "no", "na",
          "nos", "nas", "um", "uma", "para", "por", "com", "que", "se", "ao", "aos",
          "hoje", "voce", "sim", "nao", "simnao", "ate", "antes", "depois", "mais",
          "ja", "sem", "seu", "sua", "pronto", "pronta", "manda", "mensagem", "recado"}


def hoje_brt() -> date:
    return datetime.now(BRT).date()


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def _limpo(t: str, n: int = 200) -> str:
    t = re.sub(r"\*\*|__|`|\[\[[^\]]*\]\]", "", t)
    t = re.sub(r"\s+", " ", t).strip(" -•*")
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


# ---------------------------------------------------------------- cargos

def _frontmatter(texto: str) -> dict:
    m = re.match(r"---\n(.*?)\n---", texto, re.S)
    if not m:
        return {}
    return dict(re.findall(r"^(\w+):\s*(.*)$", m.group(1), re.M))


def _cor(texto: str) -> str:
    m = re.search(r"SITUA[CÇ][AÃ]O\**\s*([🟢🟡🔴])", texto)
    if m:
        return m.group(1)
    for linha in texto.splitlines():
        if "SITUAÇÃO DA MESA" in linha:
            continue
    m = re.search(r"(🟢|🟡|🔴)", texto)
    return m.group(1) if m else ""


def _manchete(cargo: str, texto: str) -> str:
    corpo = texto.split("---", 2)[-1]
    if cargo == "conselho":
        m = re.search(r"\*\*→\s*(.+?)\*\*", corpo)
        if m:
            return _limpo(m.group(1))
        m = re.search(r"DECIS[ÕO]ES[^\n]*\n+\s*1\.\s*(.+)", corpo)
        return _limpo(m.group(1)) if m else ""
    if cargo == "operacao-diaria":
        m = re.search(r"EXIGE AÇÃO HOJE[^\n]*\n\s*•\s*(.+)", corpo)
        if m:
            return _limpo(m.group(1))
    m = re.search(r"FATOS\**\s*\n+\s*(?:-|\d+\.)\s*(.+)", corpo)
    if m:
        frase = m.group(1)
        b = re.match(r"\*\*(.+?)\*\*", frase)
        return _limpo(b.group(1) if b else frase)
    m = re.search(r"SITUA[CÇ][AÃ]O\**\s*[🟢🟡🔴][^\n]*?\.\s*(.+)", corpo)
    return _limpo(m.group(1)) if m else ""


CABECALHO = re.compile(r"^\**([A-ZÁÂÃÉÊÍÓÔÕÚÇ][A-ZÁÂÃÉÊÍÓÔÕÚÇ ]{3,})\**(?:\s|$)")


def acao_pronta(texto: str) -> str:
    """O bloco AÇÃO PRONTA da ata: o recado que o cargo deixou escrito.

    Vai até o próximo cabeçalho em maiúsculas (AJUSTE NA FICHA, NÃO VEJO...)
    ou até uma linha "---". Volta vazio quando a ata não tem o bloco."""
    linhas = texto.splitlines()
    for i, l in enumerate(linhas):
        if re.match(r"^\**A[CÇ][AÃ]O PRONTA", l.strip()):
            bloco = [l.strip()]
            for l2 in linhas[i + 1:]:
                s = l2.strip()
                if s == "---" or (CABECALHO.match(s) and not s.startswith(("- ", "> "))):
                    break
                bloco.append(l2.rstrip())
            return "\n".join(bloco).strip()
    return ""


def painel_cargos(ate: date | None = None) -> dict:
    datas_atas = sorted({f.name[:10] for f in ATAS.glob("20??-??-??-*.md")})
    if not datas_atas:
        return {"dias": [], "cargos": []}
    fim = ate or date.fromisoformat(datas_atas[-1])
    # O dia que a rodada da madrugada fecha é ontem: se hoje ainda não tem
    # ata, a janela termina em ontem e o dia de hoje não aparece como falha.
    ontem = hoje_brt() - timedelta(days=1)
    if fim < ontem:
        fim = ontem
    dias = [(fim - timedelta(days=i)).isoformat() for i in range(DIAS_PAINEL - 1, -1, -1)]
    saida = []
    for slug, nome, pergunta in CARGOS:
        linha = []
        for d in dias:
            f = ATAS / f"{d}-{slug}.md"
            if not f.exists():
                linha.append({"dia": d, "saiu": False})
                continue
            t = f.read_text(encoding="utf-8", errors="replace")
            fm = _frontmatter(t)
            origem = fm.get("gerado_por", "")
            onde = "nuvem" if "nuvem" in origem.lower() or "action" in origem.lower() else "PC"
            linha.append({"dia": d, "saiu": True, "hora": fm.get("hora", ""),
                          "onde": onde, "cor": _cor(t), "manchete": _manchete(slug, t)})
        ultima = next((x for x in reversed(linha) if x["saiu"]), None)
        recado = ""
        if ultima:
            recado = acao_pronta((ATAS / f"{ultima['dia']}-{slug}.md").read_text(
                encoding="utf-8", errors="replace"))
        saidas = sum(1 for x in linha if x["saiu"])
        saida.append({"id": slug, "nome": nome, "pergunta": pergunta,
                      "dias": linha, "saidas": saidas, "total": len(dias),
                      "acao_pronta": recado})
    return {"dias": dias, "cargos": saida}


# --------------------------------------------------------------- decisões

def _secao(texto: str, nome: str) -> str:
    m = re.search(rf"^## {nome}\s*\n(.*?)(?=\n## |\Z)", texto, re.S | re.M)
    return m.group(1).strip() if m else ""


def _status(texto: str, data: date, hoje: date) -> tuple[str, str]:
    m = re.search(r"\*\*(APROVADA|RECUSADA|EXECUTADA|SUPERADA)\*\*[^\n]*?em (\d{2}/\d{2}/\d{4})", texto)
    if m:
        return m.group(1).lower(), m.group(2)
    m = re.search(r"\*\*respondida:\*\*\s*(sim|não|nao)\s*em\s*(\d{2}/\d{2})", texto)
    if m:
        return ("aprovada" if m.group(1) == "sim" else "recusada"), m.group(2)
    if (hoje - data).days > PRAZO_RESPOSTA_DIAS:
        return "expirada", ""
    return "pendente", ""


def _destino(pergunta: str, executor: str) -> tuple[str, str]:
    alvo = _sem_acento(pergunta.lower())
    for gid, nome, rx in DESTINOS:
        if re.search(_sem_acento(rx), alvo):
            return gid, nome
    ex = _sem_acento(executor.lower())
    for gid, nome, rx in DESTINOS:
        if re.search(_sem_acento(rx), ex):
            return gid, nome
    return VOCE


def _recado(original: str) -> str:
    m = re.search(r"\*\*Texto:\*\*\s*\*?[\"“](.+?)[\"”]\*?(?=\s*-\s*\*\*|\s*$)", original, re.S)
    if not m:
        m = re.search(r"\*\*Texto:\*\*\s*(.+?)(?=\s-\s\*\*[A-ZÁÉÍÓÚ]|\Z)", original, re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip(' *"') if m else ""


def _campo(original: str, nome: str) -> str:
    m = re.search(rf"\*\*{nome}:\*\*\s*(.+?)(?=\s-\s\*\*[A-ZÁÉÍÓÚ]|\Z)", original, re.S)
    return _limpo(m.group(1), 400) if m else ""


def _palavras(t: str) -> set[str]:
    t = _sem_acento(t.lower())
    t = re.sub(r"r\$\s*[\d.,]+|\d+[\d/.,]*", " ", t)
    return {w for w in re.findall(r"[a-z]{3,}", t) if w not in VAZIAS}


def fila_decisoes(hoje: date | None = None) -> list[dict]:
    hoje = hoje or hoje_brt()
    inicio = hoje - timedelta(days=DIAS_FILA)
    todas = []
    for f in sorted(DECISOES.glob("20??-??-??-conselho-*.md")):
        try:
            d = date.fromisoformat(f.name[:10])
        except ValueError:
            continue
        if d < inicio:
            continue
        t = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"Decisão #(\d+)", t[:300])
        original = _secao(t, "Texto original do briefing").lstrip("> ")
        pergunta = titulo_curto(t)
        executor = _secao(t, "Executor")
        if executor.lower().startswith("a definir"):
            executor = _campo(original, "Executa") or executor
        status, quando = _status(t, d, hoje)
        texto_ata, ata_de = "", ""
        m_ata = re.search(r"ata d[aoe] (Mem[óo]ria|Marketing|Financeiro|Relacionamento|Pessoas|Opera[çc][ãa]o)",
                          original, re.I)
        if m_ata:
            nome_ata = _sem_acento(m_ata.group(1).lower())
            for slug, nome, _ in CARGOS:
                if _sem_acento(nome.lower()) == nome_ata:
                    ata_de = nome
                    arq = ATAS / f"{d.isoformat()}-{slug}.md"
                    if arq.exists():
                        texto_ata = acao_pronta(arq.read_text(encoding="utf-8", errors="replace"))
        gid, gnome = _destino(pergunta, executor)
        todas.append({
            "id": f.stem, "data": d.isoformat(), "numero": int(m.group(1)) if m else 0,
            "pergunta": _limpo(pergunta, 300), "em_jogo": _limpo(_secao(t, "Em jogo"), 400),
            "se_nada": _campo(original, "Se nada for feito"), "regua": _campo(original, "Régua"),
            "executor": _limpo(executor, 200), "destino": gid, "destino_nome": gnome,
            "recado": _recado(original), "texto_na_ata_de": ata_de, "texto_ata": texto_ata,
            "status": status, "respondida_em": quando,
            "_palavras": _palavras(pergunta),
        })
    # Quantas noites o mesmo pedido apareceu (parecido o bastante no texto).
    for a in todas:
        noites = {a["data"]}
        for b in todas:
            if b is a or not a["_palavras"] or not b["_palavras"]:
                continue
            inter = len(a["_palavras"] & b["_palavras"])
            uniao = len(a["_palavras"] | b["_palavras"])
            if uniao and inter / uniao >= 0.5:
                noites.add(b["data"])
        a["noites"] = len(noites)
        a["primeira_vez"] = min(noites)
    for a in todas:
        del a["_palavras"]
    ordem = {"pendente": 0, "expirada": 1, "aprovada": 2, "executada": 3, "recusada": 4, "superada": 5}
    todas.sort(key=lambda x: (ordem.get(x["status"], 9), x["data"]), reverse=False)
    todas.sort(key=lambda x: (ordem.get(x["status"], 9), -int(x["data"].replace("-", "")), x["numero"]))
    return todas


def exportar(caminho: str) -> dict:
    painel = painel_cargos()
    fila = fila_decisoes()
    resumo = {s: sum(1 for x in fila if x["status"] == s) for s in
              ("pendente", "expirada", "aprovada", "recusada", "executada", "superada")}
    dados = {
        "gerado_em": datetime.now(BRT).strftime("%Y-%m-%dT%H:%M:%S-03:00"),
        "janela_fila_dias": DIAS_FILA, "prazo_resposta_dias": PRAZO_RESPOSTA_DIAS,
        "painel": painel, "decisoes": fila, "resumo_decisoes": resumo,
    }
    Path(caminho).write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return dados


ENTRADA = Path.home() / "OneDrive/Documentos/Obsidian Vault/Cerebro_Claude/02-PROJETOS/Franquia_FAST_Limao/78_OpenSquad/saidas/conteudo-fast-limao/ENTRADA_DO_RODRIGO.md"


def _para_memoria(r: dict, rid: str, resp: str, nota: str, simular: bool) -> None:
    """Resposta dele na aba vira linha na ENTRADA_DO_RODRIGO.md (memória do squad, no vault).
    Só no PC: se o arquivo não existe (nuvem), avisa e segue. Não repete a mesma decisão+resposta."""
    pergunta = _limpo(str(r.get("pergunta") or rid), 160)
    marca = f"aba Escritório · {rid} · {resp}"
    if not ENTRADA.exists():
        print("   (memória do squad fora do alcance aqui: registre a linha no PC)")
        return
    if marca in ENTRADA.read_text(encoding="utf-8"):
        return
    linha = (f'\n- REGISTRADO · {hoje_brt():%Y-%m-%d} · "{resp}" (à pergunta "{pergunta}")'
             f'{" · nota: " + nota if nota else ""} · fonte: {marca} · '
             f'afeta: diretor-marketing, gabriela-gerencia, vera-veredito · registrado por escritorio.py aplicar\n')
    if not simular:
        with ENTRADA.open("a", encoding="utf-8") as f:
            f.write(linha)


def aplicar(caminho: str, simular: bool) -> int:
    respostas = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if isinstance(respostas, dict):
        respostas = [dict(v, id=k) if isinstance(v, dict) else {"id": k, "resposta": v}
                     for k, v in respostas.items()]
    erro = 0
    for r in respostas:
        rid = re.sub(r"[^\w.-]", "", str(r.get("id", "")))
        f = DECISOES / f"{rid}.md"
        if not rid or not f.exists():
            print(f"   não achei a decisão {rid!r}")
            erro = 1
            continue
        resp = _sem_acento(str(r.get("resposta", "")).lower())
        if resp == "adiar":
            print(f"   adiada por ele, segue em aberto: {rid}")
            _para_memoria(r, rid, "adiar", str(r.get("nota") or "").strip()[:300], simular)
            continue
        if resp not in ("sim", "nao"):
            print(f"   resposta estranha para {rid}: {r.get('resposta')!r}, não mexi")
            erro = 1
            continue
        nota = str(r.get("nota") or "").strip()[:300]
        quando = ""
        try:
            em = datetime.fromisoformat(str(r.get("em", "")).replace("Z", "+00:00"))
            quando = " em " + em.astimezone(BRT).strftime("%d/%m às %H:%M")
        except ValueError:
            pass
        nota = (nota + " " if nota else "") + f"(respondida na aba Escritório{quando})"
        print(registrar(f, resp == "sim", nota, simular))
        _para_memoria(r, rid, resp, str(r.get("nota") or "").strip()[:300], simular)
    return erro


def lote(caminho: str, pasta: str) -> int:
    """Corta o JSON do exportar em um arquivo por documento do banco da página.

    Grava <pasta>/painel-geral.json, <pasta>/dec-<id>.json e <pasta>/lote.json,
    a lista {"path", "file_path"} que a sessão com a ferramenta do banco usa.
    Documento que já existe no banco precisa da versão (ifVersion): a sessão lê
    as versões antes e completa. Fica fora do repositório (tem nome de cliente)."""
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    dest = Path(pasta).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    painel = dict(dados["painel"], gerado_em=dados["gerado_em"],
                  resumo_decisoes=dados["resumo_decisoes"])
    (dest / "painel-geral.json").write_text(json.dumps(painel, ensure_ascii=False), encoding="utf-8")
    itens = [{"path": "escritorio_painel/geral", "file_path": str(dest / "painel-geral.json")}]
    for d in dados["decisoes"]:
        arq = dest / f"dec-{d['id']}.json"
        arq.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        itens.append({"path": f"escritorio_decisoes/{d['id']}", "file_path": str(arq)})
    (dest / "lote.json").write_text(json.dumps(itens, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"   {len(itens)} documentos em {dest} (lista em lote.json)")
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("exportar", "aplicar", "lote"):
        print(__doc__)
        return 1
    if argv[0] == "exportar":
        destino = argv[1] if len(argv) > 1 else "/tmp/escritorio.json"
        dados = exportar(destino)
        p = dados["painel"]
        print(f"Escritório gravado em {destino}")
        for c in p["cargos"]:
            print(f"   {c['nome']:<15} {c['saidas']}/{c['total']} atas nos últimos {len(p['dias'])} dias")
        print(f"   Decisões dos últimos {DIAS_FILA} dias: {dados['resumo_decisoes']}")
        return 0
    if argv[0] == "lote":
        if len(argv) < 3:
            print("Uso: escritorio.py lote <export.json> <pasta>")
            return 1
        return lote(argv[1], argv[2])
    if len(argv) < 2:
        print("Falta o arquivo de respostas.")
        return 1
    return aplicar(argv[1], "--simular" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
