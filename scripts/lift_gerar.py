#!/usr/bin/env python
"""Gera a pagina Lift (lift.html + lift-app.js) e o cofre cifrado do dono.

  python scripts/lift_gerar.py --chaves   -> sorteia as chaves que estiverem vazias e gera .cofre/lift_para_colar.gs
  python scripts/lift_gerar.py --senha X  -> troca a senha da equipe na hora, direto na planilha (nao precisa de push)
  python scripts/lift_gerar.py            -> usa .cofre/chaves.env
Precisa em .cofre/chaves.env (nunca no git, nunca no chat):
  FAST_LIFT_SENHA   senha da equipe (conferida pela planilha, com bloqueio por erros); abre tudo, inclusive a lista de clientes
  FAST_LIFT_DONO    senha do dono (abre o painel do dono: ?dono)
  FAST_LIFT_SYNC_TOKEN, FAST_LIFT_SYNC_TOKEN_DONO, FAST_LIFT_SYNC_URL  (endereco /exec da planilha)
O que vai ao GitHub: so lift.html, lift-app.js, lift-shim.js e data/lift_*.json.enc (cifrados).
"""
import base64, hashlib, json, os, re, secrets, sys, urllib.request
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from cofre import cifrar  # noqa

def env():
    e = dict(os.environ)
    f = REPO / ".cofre" / "chaves.env"
    if f.exists():
        for l in f.read_text(encoding="utf-8-sig").splitlines():
            m = re.match(r"\s*([A-Z0-9_]+)=(.*)", l)
            if m and m.group(2).strip():
                e.setdefault(m.group(1), m.group(2).strip())
    return e

PROF = [("Charles","Charles Roger Alves","Escova"),("João Felipe","João Felipe Ferraz Cavalheiro","Escova"),("Katyane","Katyane Augusta Muniz","Escova"),("Mattheus","Matheus Almeida","Escova"),("Beatriz","Beatriz Ferreira Francisco","Escova"),("Fabiana","Fabiana De Souza","Spa"),("Gisele","Gisele Ismene Teixeira","Spa"),("Ligia","Ligia Maria Caviccchioli","Spa"),("Marcella","Marcella Lacerda Pereto","Spa"),("Monique","Monique Carvalho Da Silva","Spa"),("Sarah","Sarah Barbosa Carmelita","Spa")]

def frase(n):
    """Senha facil de digitar no celular: n silabas sorteadas, em grupos de 2 (6 bits por silaba)."""
    s = ["".join((secrets.choice("bcdfgjkmnprtvz"), secrets.choice("aeiou"))) for _ in range(n)]
    return "-".join(s[i] + s[i + 1] for i in range(0, n, 2))

def chaves():
    """Preenche so o que esta vazio; nunca troca valor existente nem mostra valor na tela."""
    f = REPO / ".cofre" / "chaves.env"
    t = f.read_bytes().decode("utf-8")
    novos = {"FAST_LIFT_DONO": frase(10),
             "FAST_LIFT_SYNC_TOKEN": secrets.token_hex(16), "FAST_LIFT_SYNC_TOKEN_DONO": secrets.token_hex(16)}
    for k, v in novos.items():
        if re.search(rf"(?m)^\ufeff?{k}=[^\r\n]*\S", t):
            print(k, "ja existia, mantida"); continue
        t, n = re.subn(rf"(?m)^(\ufeff?{k}=)[ \t]*(?=\r?$)", lambda m: m.group(1) + v, t, count=1)
        if not n:
            t = t.rstrip("\r\n") + f"\r\n{k}={v}\r\n"
        print(k, "sorteada")
    f.write_bytes(t.encode("utf-8"))
    e = env()
    g = (REPO / "scripts" / "lift_sync_apps_script.gs").read_text(encoding="utf-8")
    for marca, k in (("__HASH_TIME__", "FAST_LIFT_SYNC_TOKEN"), ("__HASH_DONO__", "FAST_LIFT_SYNC_TOKEN_DONO")):
        g = g.replace(marca, hashlib.sha256(e[k].encode()).hexdigest())
    (REPO / ".cofre" / "lift_para_colar.gs").write_text(g, encoding="utf-8")
    print("ok: .cofre/lift_para_colar.gs")
    return 0

def cfg_time(e):
    return {"url": e["FAST_LIFT_SYNC_URL"], "token": e["FAST_LIFT_SYNC_TOKEN"], "profissionais": [{"nome": n, "apelido": a, "unidade": un} for a, n, un in PROF]}

def senha_equipe(nova):
    nova = nova.strip().lower()
    if len(nova) < 8:
        print("A senha da equipe precisa de 8 caracteres ou mais."); return 1
    e = env()
    # Rodrigo, 21/12/2026: um acesso so; a senha da equipe ve e edita tudo, como o dono
    corpo = {"token": e["FAST_LIFT_SYNC_TOKEN_DONO"], "definir": {"senha": nova, "cfg": {**cfg_time(e), "dono": True, "token": e["FAST_LIFT_SYNC_TOKEN_DONO"]}}}
    req = urllib.request.Request(e["FAST_LIFT_SYNC_URL"], json.dumps(corpo).encode(), {"Content-Type": "text/plain;charset=utf-8"})
    r = json.load(urllib.request.urlopen(req, timeout=60))
    if not r.get("ok"):
        print("A planilha recusou:", r.get("erro")); return 1
    f = REPO / ".cofre" / "chaves.env"
    t, n = re.subn(r"(?m)^(\ufeff?FAST_LIFT_SENHA=)[^\r\n]*", lambda m: m.group(1) + nova, f.read_bytes().decode("utf-8"), count=1)
    if not n:
        t = t.rstrip("\r\n") + f"\r\nFAST_LIFT_SENHA={nova}\r\n"
    f.write_bytes(t.encode("utf-8"))
    print("ok: senha da equipe trocada"); return 0

def main():
    if "--senha" in sys.argv:
        return senha_equipe(sys.argv[sys.argv.index("--senha") + 1])
    if "--chaves" in sys.argv:
        return chaves()
    e = env()
    falta = [k for k in ("FAST_LIFT_DONO","FAST_LIFT_SYNC_TOKEN","FAST_LIFT_SYNC_TOKEN_DONO","FAST_LIFT_SYNC_URL") if not e.get(k)]
    if falta:
        print("FALTA em .cofre/chaves.env:", ", ".join(falta)); return 1
    # o .enc fica em repositorio publico: senha curta cairia por tentativa e erro
    if len(e["FAST_LIFT_DONO"]) < 16:
        print("A senha do dono precisa ter 16 caracteres ou mais."); return 1
    marca = REPO / "docs" / "marketing" / "marca"
    u = lambda f: "data:image/png;base64," + base64.b64encode((marca / f).read_bytes()).decode()
    t = (REPO / "scripts" / "lift_tpl.html").read_text(encoding="utf-8")
    t = t.replace("__ESC__", u("fastescova-claro.png")).replace("__SPA__", u("fastspa-branco.png"))
    m = re.search(r"<script>([\s\S]*)</script>", t)
    js, html = m.group(1), t[:m.start()] + "__BOOT__" + t[m.end():]
    assert "if(CAN_EDIT)ok=true;" in js
    js = js.replace("if(CAN_EDIT)ok=true;", "if(CAN_EDIT||window.LIFT_OK)ok=true;")
    (REPO / "lift-app.js").write_text(js, encoding="utf-8")
    shim = (REPO / "scripts" / "lift_shim.js").read_text(encoding="utf-8")
    (REPO / "lift-shim.js").write_text(shim, encoding="utf-8")
    boot = (REPO / "scripts" / "lift_boot.js").read_text(encoding="utf-8").replace("__URL__", e["FAST_LIFT_SYNC_URL"])
    html = html.replace("__BOOT__", "<script>" + boot + "</script>").replace("<title>", "<title>", 1)
    html = html.replace("<head>", '<head>\n<meta name="robots" content="noindex,nofollow">', 1)
    (REPO / "lift.html").write_text(html, encoding="utf-8")
    (REPO / "eventos.html").write_text(html, encoding="utf-8")  # mesmo app; nome geral desde 21/12 (Lift e outros eventos)
    (REPO / "data" / "lift_dono.json.enc").write_bytes(cifrar(json.dumps({**cfg_time(e), "dono": True, "token": e["FAST_LIFT_SYNC_TOKEN_DONO"]}, ensure_ascii=False).encode(), e["FAST_LIFT_DONO"]))
    print("ok: lift.html, lift-app.js, lift-shim.js, data/lift_dono.json.enc")
    return 0

if __name__ == "__main__":
    sys.exit(main())
