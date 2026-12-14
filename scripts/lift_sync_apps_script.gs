/**
 * @OnlyCurrentDoc  (a autorizacao do Google vale so para esta planilha)
 * Banco da pagina Lift (cadastro, fila e fechamento) - FAST Limao.
 * Use uma PLANILHA NOVA do Google, so sua (ela guarda nome e WhatsApp de clientes).
 * Nao reaproveite a planilha da recepcao: sao dados e chaves separados.
 *
 * 1) No PC: python scripts/lift_gerar.py --chaves  (gera .cofre/lift_para_colar.gs)
 * 2) Na planilha: Extensoes > Apps Script. Apague tudo e cole aquele arquivo. Salvar.
 *    Ele traz so o SHA-256 das chaves sorteadas, nunca as chaves.
 * 3) Implantar > Nova implantacao > Tipo: App da Web
 *      Executar como: Eu   |   Quem tem acesso: Qualquer pessoa
 * 4) Autorize quando pedir. Copie o endereco que termina em /exec e entregue ao Claude.
 * Toda chamada confere o token; sem ele nada e lido nem gravado.
 */
var ABA = 'dados';
var HASH_TIME = '__HASH_TIME__', HASH_DONO = '__HASH_DONO__';

function aba_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(ABA);
  if (!sh) {
    sh = ss.insertSheet(ABA);
    sh.appendRow(['caminho', 'json', 'atualizado']);
    sh.setFrozenRows(1);
  }
  return sh;
}
function saida_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function hash_(t) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, String(t), Utilities.Charset.UTF_8).map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join('');
}
// Senha curta da equipe: conferida aqui (nao em arquivo publico) e travada apos 15 erros em 10 min.
// shortcut: contagem sem trava de concorrencia e unica para todos; quem ja entrou nao e afetado.
function entrar_(senha) {
  var cache = CacheService.getScriptCache(), erros = Number(cache.get('erros') || 0);
  if (erros >= 15) return { ok: false, erro: 'espere' };
  var e = JSON.parse(PropertiesService.getScriptProperties().getProperty('ENTRADA') || 'null');
  if (e && hash_(String(senha).trim().toLowerCase()) === e.hash) return { ok: true, cfg: e.cfg };
  cache.put('erros', String(erros + 1), 600);
  return { ok: false, erro: 'senha' };
}
function papel_(t) {
  if (!t) return '';
  var h = hash_(t);
  return h === HASH_DONO ? 'dono' : h === HASH_TIME ? 'time' : '';
}
// O time le a fila, a lista de profissionais e so os cadastros do proprio aparelho; o resto e do dono.
var LER_TIME = /^(fila\/|config\/|atendimentos\/d[a-z0-9]{6,}\/)/;
var GRAVAR_TIME = /^(fila\/[a-z0-9]+|atendimentos\/d[a-z0-9]{6,}(\/itens\/[a-z0-9]+)?)$/;

function doGet(e) {
  var p = e.parameter || {}, papel = papel_(p.token), pre = String(p.prefixo || '');
  if (!papel) return saida_({ ok: false, erro: 'token' });
  if (papel !== 'dono' && !LER_TIME.test(pre)) return saida_({ ok: false, erro: 'permissao' });
  var vals = aba_().getDataRange().getValues(), docs = [];
  for (var i = 1; i < vals.length; i++) {
    if (!vals[i][0] || String(vals[i][0]).indexOf(pre) !== 0) continue;
    docs.push({ path: vals[i][0], data: JSON.parse(vals[i][1] || '{}') });
  }
  return saida_({ ok: true, docs: docs });
}

function doPost(e) {
  var body;
  try { body = JSON.parse(e.postData.contents); } catch (err) { return saida_({ ok: false, erro: 'json' }); }
  if (body.entrar !== undefined) return saida_(entrar_(body.entrar));
  var papel = papel_(body.token);
  if (!papel) return saida_({ ok: false, erro: 'token' });
  if (body.definir) {
    if (papel !== 'dono') return saida_({ ok: false, erro: 'permissao' });
    PropertiesService.getScriptProperties().setProperty('ENTRADA', JSON.stringify({ hash: hash_(body.definir.senha), cfg: body.definir.cfg }));
    return saida_({ ok: true });
  }
  if (papel !== 'dono' && e.postData.contents.length > 4000) return saida_({ ok: false, erro: 'tamanho' });
  if (papel !== 'dono' && !(body.ops || []).every(function (op) { return op.op !== 'delete' && GRAVAR_TIME.test(op.path); })) return saida_({ ok: false, erro: 'permissao' });
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sh = aba_(), vals = sh.getDataRange().getValues(), linha = {};
    for (var i = 1; i < vals.length; i++) linha[vals[i][0]] = i + 1;
    var apagar = [];
    (body.ops || []).forEach(function (op) {
      var agora = new Date().toISOString(), n = linha[op.path];
      if (op.op === 'delete') { if (n) apagar.push(n); return; }
      var atual = n ? JSON.parse(sh.getRange(n, 2).getValue() || '{}') : null;
      if (op.op === 'update' && !atual) return;
      var novo = (op.op === 'update') ? Object.assign(atual, op.data) : op.data;
      var row = [op.path, JSON.stringify(novo), agora];
      if (n) sh.getRange(n, 1, 1, 3).setValues([row]);
      else { sh.appendRow(row); linha[op.path] = sh.getLastRow(); }
    });
    apagar.sort(function (a, b) { return b - a; }).forEach(function (n) { sh.deleteRow(n); });
  } finally { lock.releaseLock(); }
  return saida_({ ok: true });
}
