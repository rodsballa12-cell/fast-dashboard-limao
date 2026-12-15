#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera o HTML do painel para publicar como Claude Artifact.

Por que existe: a CSP do Artifact bloqueia fetch externo, então todo JSON que o
index.html busca em runtime precisa ir embutido. O painel busca QUATRO arquivos
(dashboard_data, financeiro, midias_sociais, quota_status) — embutir só o
primeiro deixa as abas Financeiro e Mídias permanentemente vazias no Artifact,
sem erro visível, porque os loaders engolem a falha num catch.

E busca esses quatro PARA CADA UNIDADE: o seletor do topo (Escova · Spa ·
Consolidado) troca o caminho para data/spa/… e data/consolidado/…. Embutir só
a Escova fazia as outras duas vistas nunca carregarem no celular — o fetch ia
para a rede, a CSP recusava, a promessa era rejeitada (não um 404, então nem o
fallback para a Escova disparava) e a tela ficava com o que já estava
desenhado. Foi o que o Rodrigo viu em 19/09/2026 na aba Mídias.

Em vez de reescrever cada call site com regex (frágil: quebra quando o
index.html muda), instala um shim de fetch que serve os arquivos embutidos e
repassa o resto. O index.html não é modificado.

Uso:  python scripts/build_artifact.py [saida.html]
      (default: /tmp/artifact-updated.html)
"""
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = REPO / "data"
SAIDA_PADRAO = pathlib.Path("/tmp/artifact-updated.html")

# Arquivos que o index.html busca em runtime. `obrigatorio=False` = a ausência
# é um estado legítimo (quota_status.json só existe quando a cota estourou);
# o shim devolve 404 para esses, que é o que o loader do painel já trata.
ARQUIVOS = [
    # Escova — a unidade padrão, a única obrigatória.
    ("data/dashboard_data.json", True),
    ("data/financeiro.json", True),
    ("data/midias_sociais.json", True),
    ("data/quota_status.json", False),
    # Spa e Consolidado: o seletor de unidade busca estes caminhos. Não são
    # obrigatórios — antes de 25/09 o Spa pode legitimamente não ter arquivo,
    # e aí o shim devolve 404, que é o único caso em que o painel sabe cair
    # de volta para a Escova.
    ("data/spa/dashboard_data.json", False),
    ("data/spa/financeiro.json", False),
    ("data/spa/midias_sociais.json", False),
    ("data/consolidado/dashboard_data.json", False),
    ("data/consolidado/financeiro.json", False),
    ("data/consolidado/midias_sociais.json", False),
    # TAXA DE COMISSAO — fonte unica das tres unidades (18/10/2026).
    # O Rodrigo perguntou por que a comissao por profissional nao aparece. No
    # GitHub Pages ela aparece: taxa efetiva 37,8%, R$ 13.376 no mes, Regina
    # com R$ 1.576. No artefato, nao — e a culpa era deste arquivo faltar na
    # lista. Em 08/10 eu fiz o shim devolver 404 para qualquer `data/*.json`
    # desconhecido (antes a CSP rejeitava a promessa e a tela congelava
    # calada). Certo para o Spa e o quota_status; errado aqui, porque
    # `comissoes.json` nunca foi embutido: o card caia em "Aguardando
    # data/comissoes.json" e a coluna Comissao ficava vazia.
    #
    # Nao e por unidade: o painel busca `data/comissoes.json` para as tres
    # (o arquivo tem as categorias do Spa desde 07/10). O shim corta a query
    # string, entao o `?_=` de cache-busting do loader nao atrapalha.
    ("data/comissoes.json", False),
    # Notas fiscais das profissionais (Forms -> scripts/notas_forms.py, só no PC).
    # Opcional: sem ele a aba Comissões mostra só o lado Trinks e avisa.
    ("data/notas_profissionais.json", False),
    # Pix de comissão pagos (conciliacao_comissoes.py, só no PC): coluna "Pago".
    ("data/comissoes_pagas.json", False),
    # Posição nos rankings da franqueadora (ranking_franquia.py): aba Rankings.
    ("data/ranking_franquia.json", False),
    # Configuracao publica da loja (08/12/2026): sem ela o artefato nao tinha o
    # plano de comissao da recepcao, o link do Forms das notas nem o endereco do
    # Spa, e caia em valores de reserva.
    ("data/config.json", False),
]


def js_seguro(texto: str) -> str:
    """Escapa o que pode quebrar um literal dentro de <script> — ou a publicacao.

    O U+FFFD (o losango com interrogacao) entrou na lista em 17/10/2026. Um
    parecer curado trazia a frase "As 11 cancelacoes de uma profissional cujo
    nome vem corrompido (...)" com o caractere corrompido CITADO dentro do
    texto — uso legitimo, o parecer esta descrevendo o defeito. Mas o servico
    de Artifact recusa publicar um arquivo que contenha U+FFFD, presumindo
    que seja edicao perdida, e o painel inteiro ficou sem publicar por causa
    de uma frase.

    Escapar resolve os dois lados: os bytes do arquivo nao tem mais o
    caractere, e o JSON.parse do navegador devolve ele igual na tela.
    """
    return (
        texto.replace("</", "<\\/")
        .replace(" ", "\\u2028")
        .replace(" ", "\\u2029")
        .replace("�", "\\ufffd")
    )


def main() -> int:
    saida = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else SAIDA_PADRAO
    src = (REPO / "index.html").read_text(encoding="utf-8")

    embutidos: dict[str, object] = {}
    faltando: list[str] = []
    for rel, obrigatorio in ARQUIVOS:
        caminho = REPO / rel
        if not caminho.exists():
            # COFRE FECHADO != ARQUIVO INEXISTENTE. Desde 21/10/2026 o dado
            # sensivel so vive em texto puro depois de `cofre.py abrir`. Quem
            # publica sem abrir ve "ausente (ok — opcional)" e segue em frente;
            # o shim passa a devolver 404 para aquele caminho, e o Rodrigo leva
            # um "Erro ao carregar dados: HTTP 404" no celular toda vez que
            # troca de unidade. Foi o que aconteceu em 23/10/2026: o artefato
            # publicado em 22/10 nao tinha os arquivos do Spa.
            #
            # O .enc ao lado e a prova de que o arquivo EXISTE e so nao foi
            # aberto. Isso e erro, opcional ou nao.
            if (REPO / (rel + ".enc")).exists():
                faltando.append(f"{rel} (o .enc esta ali — o cofre esta FECHADO)")
                continue
            if obrigatorio:
                faltando.append(rel)
            else:
                embutidos[rel] = None
                print(f"[build] {rel}: ausente (ok — opcional)")
            continue
        embutidos[rel] = json.loads(caminho.read_text(encoding="utf-8"))
        print(f"[build] {rel}: {caminho.stat().st_size:,} bytes embutidos")

    if faltando:
        print("[build] ERRO: arquivos obrigatórios ausentes:")
        for f in faltando:
            print(f"           · {f}")
        if any("cofre" in f for f in faltando):
            print("[build] Rode  python scripts/cofre.py abrir  e tente de novo.")
        return 1

    # O seletor de unidade e uma promessa: toda aba que ele mostra tem de
    # abrir. Unidade sem dashboard embutido vira 404 na cara de quem clica,
    # e o shim nao tem como adivinhar. Avisar antes de publicar e barato;
    # descobrir pelo celular custou o dia 23/10/2026.
    sem_dados = [u for u, rel in (("Escova", "data/dashboard_data.json"),
                                  ("Spa", "data/spa/dashboard_data.json"),
                                  ("Consolidado", "data/consolidado/dashboard_data.json"))
                 if not embutidos.get(rel)]
    if sem_dados:
        print(f"[build] ERRO: o seletor mostra {', '.join(sem_dados)}, mas nao ha dado "
              f"embutido para {'essa unidade' if len(sem_dados) == 1 else 'essas unidades'}.")
        print("[build] Trocar de unidade no artefato daria HTTP 404. Nao publique assim.")
        return 1
    print(f"[build] as 3 unidades tem dashboard embutido — o seletor funciona.")

    title = re.search(r"<title>.*?</title>", src, re.S)
    style = re.search(r"<style>.*?</style>", src, re.S)
    body = re.search(r"<body>(.*)</body>", src, re.S)
    if not (title and style and body):
        print("[build] ERRO: não achei <title>/<style>/<body> no index.html")
        return 1
    corpo = body.group(1)

    # Desliga o auto-reload: num artifact estático ele só re-renderiza o mesmo
    # dado a cada 5 min. Casa qualquer setInterval que chame load() — a forma
    # exata já mudou uma vez (passou a recarregar financeiro e mídias junto), e
    # prender o build a um literal exato foi o que quebrou a versão anterior.
    corpo, n = re.subn(
        r"setInterval\(\s*\(\)\s*=>\s*\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}\s*,\s*5\s*\*\s*60\s*\*\s*1000\s*\);",
        "",
        corpo,
    )
    if n:
        print(f"[build] auto-reload de 5 min removido ({n}x)")
    else:
        print("[build] aviso: setInterval do auto-reload não encontrado — segue sem remover")

    dados_js = js_seguro(json.dumps(embutidos, ensure_ascii=False))
    shim = (
        "<script>\n"
        "// Dados embutidos: a CSP do Artifact bloqueia fetch externo.\n"
        f"window.__INLINE_DATA__ = {dados_js};\n"
        "(function(){\n"
        "  var orig = window.fetch ? window.fetch.bind(window) : null;\n"
        "  window.fetch = function(entrada, init){\n"
        "    var url = String(typeof entrada === 'string' ? entrada : (entrada && entrada.url) || '');\n"
        "    var chave = url.split('?')[0].replace(/^\\.?\\//, '');\n"
        "    if (Object.prototype.hasOwnProperty.call(window.__INLINE_DATA__, chave)) {\n"
        "      var valor = window.__INLINE_DATA__[chave];\n"
        "      if (valor === null) {\n"
        "        return Promise.resolve(new Response('', {status: 404, statusText: 'Not Found'}));\n"
        "      }\n"
        "      return Promise.resolve(new Response(JSON.stringify(valor), {\n"
        "        status: 200, headers: {'Content-Type': 'application/json'}\n"
        "      }));\n"
        "    }\n"
        # Qualquer outro data/*.json vira 404 em vez de ir para a rede. Dentro
        # do Artifact a rede está bloqueada pela CSP e a promessa REJEITA — o
        # painel só sabe tratar 404 (fallback para a Escova); uma rejeição cai
        # num catch mudo e a tela congela no que já estava.
        "    if (/^data\\/.*\\.json$/.test(chave)) {\n"
        "      return Promise.resolve(new Response('', {status: 404, statusText: 'Not Found'}));\n"
        "    }\n"
        "    if (!orig) return Promise.reject(new Error('fetch indisponível: ' + url));\n"
        "    return orig(entrada, init);\n"
        "  };\n"
        # Guardado à parte: extensões do navegador trocam window.fetch depois que
        # a página abre; o index.html busca sempre por window.fastFetchDados.
        "  window.fastFetchDados = window.fetch;\n"
        "})();\n"
        "</script>\n"
    )

    # O shim precisa existir antes de qualquer script do painel rodar.
    corpo = shim + corpo

    out = f"{title.group(0)}\n{style.group(0)}\n{corpo.strip()}"
    saida.write_text(out, encoding="utf-8")

    dash = embutidos["data/dashboard_data.json"]
    mid = embutidos["data/midias_sociais.json"]
    print(f"[build] OK · {saida} · {len(out):,} chars")
    print(f"  dashboard gerado_em: {dash.get('gerado_em')}")
    print(f"  midias    gerado_em: {mid.get('gerado_em')}")
    if embutidos.get("data/quota_status.json"):
        print("  ⚠️  cota Trinks marcada como esgotada — dashboard congelado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
