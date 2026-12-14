#!/usr/bin/env python
"""Gera a pagina Lift (lift.html + lift-app.js) e os dois cofres cifrados.

  python scripts/lift_gerar.py            -> usa .cofre/chaves.env
Precisa em .cofre/chaves.env (nunca no git, nunca no chat):
  FAST_LIFT_SENHA   senha do time (abre a pagina)
  FAST_LIFT_DONO    senha do dono (abre o painel do dono: ?dono)
  FAST_LIFT_SYNC_TOKEN, FAST_LIFT_SYNC_URL  (endereco /exec da planilha)
O que vai ao GitHub: so lift.html, lift-app.js, lift-shim.js e data/lift_*.json.enc (cifrados).
"""
import base64, json, os, re, sys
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

def main():
    e = env()
    falta = [k for k in ("FAST_LIFT_SENHA","FAST_LIFT_DONO","FAST_LIFT_SYNC_TOKEN","FAST_LIFT_SYNC_URL") if not e.get(k)]
    if falta:
        print("FALTA em .cofre/chaves.env:", ", ".join(falta)); return 1
    # os .enc ficam em repositorio publico: senha curta cairia por tentativa e erro
    if min(len(e["FAST_LIFT_SENHA"]), len(e["FAST_LIFT_DONO"])) < 16 or e["FAST_LIFT_SENHA"] == e["FAST_LIFT_DONO"]:
        print("As duas senhas precisam ter 16 caracteres ou mais e ser diferentes."); return 1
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
    boot = (REPO / "scripts" / "lift_boot.js").read_text(encoding="utf-8")
    html = html.replace("__BOOT__", "<script>" + boot + "</script>").replace("<title>", "<title>", 1)
    html = html.replace("<head>", '<head>\n<meta name="robots" content="noindex,nofollow">', 1)
    (REPO / "lift.html").write_text(html, encoding="utf-8")
    cfg = {"url": e["FAST_LIFT_SYNC_URL"], "token": e["FAST_LIFT_SYNC_TOKEN"], "profissionais": [{"nome": n, "apelido": a, "unidade": un} for a, n, un in PROF]}
    (REPO / "data" / "lift_acesso.json.enc").write_bytes(cifrar(json.dumps(cfg, ensure_ascii=False).encode(), e["FAST_LIFT_SENHA"]))
    (REPO / "data" / "lift_dono.json.enc").write_bytes(cifrar(json.dumps({"dono": True, "token": e["FAST_LIFT_DONO"]}).encode(), e["FAST_LIFT_DONO"]))
    print("ok: lift.html, lift-app.js, lift-shim.js, data/lift_acesso.json.enc, data/lift_dono.json.enc")
    return 0

if __name__ == "__main__":
    sys.exit(main())
