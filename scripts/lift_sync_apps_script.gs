/**
 * Banco da pagina Lift (cadastro, fila e fechamento) - FAST Limao.
 * Use uma PLANILHA NOVA do Google, so sua (ela guarda nome e WhatsApp de clientes).
 * Nao reaproveite a planilha da recepcao: sao dados e chaves separados.
 *
 * 1) Na planilha: Extensoes > Apps Script. Apague tudo e cole este codigo. Salvar.
 * 2) Configuracoes do projeto (engrenagem) > Propriedades do script > Adicionar:
 *      TOKEN = <o valor de FAST_LIFT_SYNC_TOKEN do arquivo .cofre/chaves.env>
 * 3) Implantar > Nova implantacao > Tipo: App da Web
 *      Executar como: Eu   |   Quem tem acesso: Qualquer pessoa
 * 4) Autorize quando pedir. Copie o endereco que termina em /exec e entregue ao Claude.
 * Toda chamada confere o token; sem ele nada e lido nem gravado.
 */
var ABA = 'dados';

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
function token_() { return PropertiesService.getScriptProperties().getProperty('TOKEN'); }

function doGet(e) {
  var p = e.parameter || {};
  if (!token_() || p.token !== token_()) return saida_({ ok: false, erro: 'token' });
  var pre = String(p.prefixo || ''), vals = aba_().getDataRange().getValues(), docs = [];
  for (var i = 1; i < vals.length; i++) {
    if (!vals[i][0] || String(vals[i][0]).indexOf(pre) !== 0) continue;
    docs.push({ path: vals[i][0], data: JSON.parse(vals[i][1] || '{}') });
  }
  return saida_({ ok: true, docs: docs });
}

function doPost(e) {
  var body;
  try { body = JSON.parse(e.postData.contents); } catch (err) { return saida_({ ok: false, erro: 'json' }); }
  if (!token_() || body.token !== token_()) return saida_({ ok: false, erro: 'token' });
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
