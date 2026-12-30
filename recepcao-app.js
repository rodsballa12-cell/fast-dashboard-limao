/* Tela "Hoje na recepção" (12/11/2026).
 * Substitui os cards de gestão por 4 blocos de ação + pacotes, com a mensagem
 * pronta de cada caso (textos da diretora comercial, 12/11/2026).
 * Nada é enviado sozinho: a recepção abre o WhatsApp com o texto preenchido
 * ou copia, e confere antes de enviar.
 * Dados: cofre-recepcao.js (eventos recepcao-dados e recepcao-pacotes).
 */
(function () {
  var DADOS = null, PACOTES = null;
  var LOJAS = {
    escova: { nome: 'Fast Escova Limão', ig: 'fastescova.limao', rotulo: 'Escova' },
    spa: { nome: 'Fast Spa Limão', ig: 'fastspa.limao', rotulo: 'Spa' }
  };
  // Brindes: só o que o documento da comercial já define para a Escova.
  // Spa e renovação começam vazios: a recepção preenche (e a frase some se vazio).
  var CFG_PADRAO = {
    escova: { nome: '', google: 'https://search.google.com/local/writereview?placeid=ChIJ0wkZd4z5zpQRO9VrCLQoAEE', brRen: '', brRenUnhas: 'um design de sobrancelhas', brRenCabelo: 'uma hidratação', brResg: 'uma Nutrição Capilar', brAniv2: 'uma Ozonioterapia ou uma Ledterapia, à sua escolha', brAmiga2: 'uma Hidratação' },
    spa: { nome: '', google: 'https://search.google.com/local/writereview?placeid=ChIJ2-w36075zpQREVX7xtpVpno', brRen: '', brRenUnhas: '', brRenCabelo: '', brResg: '', brAniv2: 'um adicional', brAmiga2: 'mais um adicional' }
  };

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function unidade() { try { return localStorage.getItem('unidade_ativa_recepcao') === 'spa' ? 'spa' : 'escova'; } catch (e) { return 'escova'; } }
  function hojeISO() { var d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function ontemISO() { var d = new Date(Date.now() - 86400000); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function dataBR(iso) { var p = String(iso || '').slice(0, 10).split('-'); return p.length === 3 ? p[2] + '/' + p[1] + '/' + p[0] : ''; }
  function ls(k, v) { try { if (v === undefined) return localStorage.getItem(k); if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {} return null; }
  function cfg(u) { var c = {}, base = CFG_PADRAO[u], salvo = {}; try { salvo = JSON.parse(ls('rp_cfg_' + u) || '{}'); } catch (e) {} Object.keys(base).forEach(function (k) { c[k] = (k in salvo) ? salvo[k] : base[k]; }); return c; }
  function salvarCfg(u, c) { ls('rp_cfg_' + u, JSON.stringify(c)); }
  function primeiro(n) { var t = String(n || '').trim().split(/\s+/)[0] || ''; return t.charAt(0).toUpperCase() + t.slice(1).toLowerCase(); }
  function tel(t) { var d = String(t || '').replace(/\D/g, ''); if (!d) return ''; if (d.length <= 11) d = '55' + d; return d; }
  // O numero nao aparece na tela: so o botao do WhatsApp o carrega. Aqui so o aviso de falta.
  function fone() { return ''; } // o botao ja avisa "sem telefone"
  function bonito(s) { return String(s || '').toLowerCase().replace(/(^|[\s(+\-])(\S)/g, function (m, a, b) { return a + b.toUpperCase(); }); }

  // ---------- mensagens (textos da diretora comercial) ----------
  // Tom de recepcionista no WhatsApp: simples, especifico, sem exagero. Quase sem emoji, sem preco.
  // Brinde so entra na frase se estiver preenchido em "Meus dados e brindes".
  function msgOi(u, nome) { return 'Oi, ' + primeiro(nome) + ', tudo bem?'; }
  function quandoAtendida(x) {
    if (!x || !x.dia) return 'ontem';
    return x.dia === ontemISO() ? 'ontem' : 'no dia ' + dataBR(x.dia).slice(0, 5);
  }
  function msgRenovar(u, c, p, total) {
    var n = primeiro(p.cliente), falta = total === 1 ? 'falta só 1 sessão' : 'faltam só ' + total + ' sessões';
    var unhas = /M[ÃA]OS|P[ÉE]S|UNHAS/i.test(p.pacote), br = (unhas ? c.brRenUnhas : c.brRenCabelo) || c.brRen;
    var presente = br ? ' Renovando agora, você ganha ' + br + ' na 1ª ' + (u === 'escova' ? (unhas ? 'visita' : 'escova') : 'sessão') + ' do pacote novo.' : '';
    return 'Oi, ' + n + ', tudo bem? Seu pacote de ' + bonito(p.pacote) + ' está no fim: ' + falta + '.' + presente +
      ' Se quiser, já deixo a renovação pronta para a sua próxima vinda.';
  }
  // Oferta de fim de ano (Rodrigo, 30/12/2026): some sozinha em 31/12 as 15h e volta a mensagem de renovacao.
  function anualAberto() { var h = hojeISO(); return h === '2026-12-30' || (h === '2026-12-31' && new Date().getHours() < 15); }
  function nomePacote(s) {
    return bonito(String(s).replace(/^PP - /i, '').replace(/^FAST (\d+) L$/i, '$1 escovas lisas').replace(/^SOS /i, '').replace(/^10 RENOVE-SE.*$/i, '10 Renove-se')).replace(/ Vip$/, ' VIP').replace(/-Se$/, '-se');
  }
  // 1a: desperta a curiosidade sem dizer o que e. 2a: so quando ela responder.
  function msgAnual1(p, total) {
    return 'Oi, ' + primeiro(p.cliente) + ', tudo bem? Passando para avisar que o seu pacote ' + nomePacote(p.pacote) + ' está acabando: ' + (total === 1 ? 'falta só 1 sessão' : 'faltam só ' + total + ' sessões') + '.' +
      '\n\nTemos novos pacotes que fazem muito sentido para você. Posso te mandar?';
  }
  function msgAnual2(u) {
    return (u === 'spa'
      ? 'O que mais combina com você é o Plano Anual do Fast Spa: você leva 12 terapias e paga só 10. As outras 2 são presente nosso. Sai a partir de R$ 1.490, em até 5x no cartão.'
      : 'O que mais combina com você é o Plano Anual da Fast Escova: 12 escovas lisas + 12 unhas (pé ou mão), e você ainda ganha 12 hidratações.\n\nComprando avulso, sairia por R$ 2.772. No plano fica R$ 1.499, em até 5x no cartão: um mega desconto de R$ 1.273.') +
      '\n\nVale só até quinta, 31/12, às 15h. Quer que eu garanta o seu?';
  }
  function msgResgate(u, c, cli) {
    var n = primeiro(cli.cliente), loja = u === 'spa' ? 'no Fast Spa' : 'na Fast';
    var mimo = c.brResg ? ' Se vier essa semana, ganha ' + c.brResg + '.' : '';
    return 'Oi, ' + n + ', tudo bem? Faz um tempinho que você não aparece ' + loja + '.' + mimo +
      (u === 'spa' ? ' Pode vir como está, sem hora marcada.' : ' Não precisa agendar, é só chegar.');
  }
  function msgAniv(u, c, a) {
    var n = primeiro(a.cliente);
    var abre = a.dias === 0 ? 'Oi, ' + n + ', parabéns pelo seu dia! 🎂' : 'Oi, ' + n + ', seu aniversário está chegando.';
    if (u === 'spa') {
      return abre + (c.brAniv2 ? ' De presente, na compra de um tratamento no Fast Spa você ganha ' + c.brAniv2 + '.' : ' Vem comemorar com a gente no Fast Spa.') +
        (c.brAmiga2 ? ' E se trouxer um acompanhante para a sala dupla, ganha ' + c.brAmiga2 + '.' : '') + ' Pode vir como está, sem hora marcada.';
    }
    return abre + (c.brAniv2 ? ' Na sua escova de aniversário você ganha ' + c.brAniv2 + '.' : ' Vem comemorar com a gente.') +
      (c.brAmiga2 ? ' Se trouxer uma amiga, você ganha também ' + c.brAmiga2 + '.' : '') + ' Sem hora marcada, é só chegar.';
  }
  function msgPos1(u, c, cli) {
    var L = LOJAS[u], art = u === 'spa' ? 'do' : 'da', quem = c.nome ? 'aqui é a ' + c.nome + ', ' + art + ' ' + L.nome : 'aqui é ' + art + ' ' + L.nome;
    return 'Oi, ' + primeiro(cli.cliente) + ', ' + quem + '. Obrigada por ter vindo ' + quandoAtendida(cli) + '. Gostou do atendimento? Se postar, marca a gente: @' + L.ig;
  }
  function msgPos2(u, c) {
    return 'Que bom que gostou! Se puder, avalia a gente no Google. Leva 30 segundos e ajuda muito: ' + c.google + ' Obrigada!';
  }
  // Retoque (documento "Gestão de clientes Fast Retoque", da diretora comercial)
  function msgRetoque(u, c, x) {
    return 'Oi, ' + primeiro(x.cliente) + ', tudo bem? Já deve estar na hora de retocar a raiz. O Fast Retoque leva 30 minutos. Se vier até amanhã, a hidratação é por nossa conta: é só mostrar esta mensagem na recepção.';
  }
  function msgRetoquePacote(u, c, x) {
    return 'Oi, ' + primeiro(x.cliente) + ', tudo bem? Como você faz o Fast Retoque com frequência, tenho uma proposta: no pacote com 4 retoques você ganha 2 hidratações de bônus. Quer que eu deixe reservado?';
  }

  // ---------- combos do documento "Combos para clientes de pacotes" ----------
  function combos(u, pacote) {
    if (u !== 'escova') return [];
    var p = String(pacote).toUpperCase();
    if (/M[ÃA]OS|P[ÉE]S|UNHAS/.test(p)) return [
      'Combo Olhar Prático: design de sobrancelhas, buço ou epilação facial na própria mesa da manicure (cerca de 15 min).',
      'Combo Plástica dos Pés: esfoliação profunda e hidratação enquanto a manicure faz as mãos.',
      'Combo Cutícula & Mãos Perfeitas: sérum de cutícula e hidratante de mãos; para cliente com pacote, o sérum sai por metade do valor no dia do uso.',
      'Turbine seu Pacote Hoje: ofereça Blindagem, Spa dos Pés ou Sobrancelha.'
    ];
    return [
      'Combo Tratamento: aplicar o tratamento durante o tempo de ação da ozonioterapia.',
      'Combo Detox & Brilho: esfoliação/peeling do couro com o efeito do ozônio.',
      'Combo Express Mãos & Buço: manicure rápida e buço enquanto faz a escova.'
    ];
  }

  // ---------- peças de tela ----------
  function copiar(txt, btn) {
    function ok() { var o = btn.textContent; btn.textContent = 'Copiado ✓'; setTimeout(function () { btn.textContent = o; }, 1600); }
    if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(txt).then(ok, fallback); } else fallback();
    function fallback() { var t = document.createElement('textarea'); t.value = txt; document.body.appendChild(t); t.select(); try { document.execCommand('copy'); ok(); } catch (e) {} t.remove(); }
  }
  // ---------- registro de mensagens enviadas (so neste aparelho) ----------
  var _envc = null;
  function envLer() { if (_envc) return _envc; try { _envc = JSON.parse(ls('rp_env') || '{}'); } catch (e) { _envc = {}; } return _envc; }
  function envGravar(o) {
    var corte = Date.now() - 60 * 86400000;
    Object.keys(o).forEach(function (k) { if (k.indexOf('parc|') !== 0 && k.indexOf('est|') !== 0 && o[k].tp !== 'vaga' && o[k].tp !== 'crm' && new Date(o[k].t).getTime() < corte) delete o[k]; });  // parceria nao vence
    ls('rp_env', JSON.stringify(o));
    _envc = null;
  }
  // ---- registro compartilhado (planilha do Google, opcional) ----
  // Se o cofre trouxer DADOS.sync {url, token}, o registro de enviadas e sincronizado entre os aparelhos.
  // Apagar vira um registro com x:1 (para a remocao tambem chegar aos outros aparelhos).
  var SYNC = null, syncTimer = null, syncFalhou = false;
  function syncPost(itens) {
    if (!SYNC || !itens.length) return Promise.resolve();
    return fetch(SYNC.url, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify({ token: SYNC.token, itens: itens }) })
      .then(function (r) { return r.json(); }).then(function (j) { syncFalhou = !(j && j.ok); }).catch(function () { syncFalhou = true; });
  }
  function syncPull() {
    if (!SYNC) return;
    fetch(SYNC.url + (SYNC.url.indexOf('?') >= 0 ? '&' : '?') + 'token=' + encodeURIComponent(SYNC.token) + '&_=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (!j || !j.ok) { syncFalhou = true; return; }
        syncFalhou = false;
        var local = envLer(), srv = j.registros || {}, mudou = false, enviar = [];
        function seg(r) { return Math.floor(new Date(r.t).getTime() / 1000); }
        Object.keys(srv).forEach(function (k) { if (!local[k] || seg(srv[k]) > seg(local[k])) { local[k] = srv[k]; mudou = true; } });
        Object.keys(local).forEach(function (k) { if (!srv[k] || seg(local[k]) > seg(srv[k])) enviar.push({ key: k, rec: local[k] }); });
        if (mudou) { envGravar(local); if (!document.querySelector('#recepcao-app .pc-ed[open]')) desenhar(); }  // nao apaga o que esta sendo digitado
        if (enviar.length) syncPost(enviar);
      }).catch(function () { syncFalhou = true; });
  }
  function syncIniciar(s) {
    if (!s || !s.url || !s.token || (SYNC && SYNC.url === s.url)) return;
    SYNC = s; syncPull();
    if (syncTimer) clearInterval(syncTimer);
    syncTimer = setInterval(syncPull, 45000);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) syncPull(); });
  }
  function envMarcar(k, rec) { var o = envLer(); o[k] = rec; envGravar(o); syncPost([{ key: k, rec: rec }]); }
  function quando(iso) { var d = new Date(iso); return String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }
  var TIPOS = { renovar: 'Renovação', anual: 'Oferta de fim de ano (1ª)', anual2: 'Plano Anual (2ª)', aniv: 'Aniversário', resg: 'Resgate', pos: 'Pós-venda (1ª)', pos2: 'Pós-venda (Google)', conv: 'Conversa resolvida', ret15: 'Lembrete de retoque', retatr: 'Retoque atrasado', retpkg: 'Pacote de retoque', consulta: 'Contato', vaga: 'Candidato à vaga' };
  var MSGS = []; // textos por índice (evita jogar texto longo em atributo)
  function botoes(chave, tipo, cliente, telefone, texto, rotulo) {
    var i = MSGS.push(texto) - 1, t = tel(telefone), u = unidade();
    var ek = esc(u + '|' + tipo + '|' + (chave || cliente)), en = esc(cliente);
    var wa = t ? '<a class="rp-b rp-wa" data-ek="' + ek + '" data-en="' + en + '" data-tp="' + tipo + '" target="_blank" rel="noopener" href="https://wa.me/' + t + '?text=' + encodeURIComponent(texto) + '">💬 ' + (rotulo || 'Abrir WhatsApp') + '</a>' : '<span class="rp-b rp-off" title="Sem telefone cadastrado">sem telefone</span>';
    var rec = envLer()[u + '|' + tipo + '|' + (chave || cliente)];
    if (rec && rec.x) rec = null;
    var sel = rec ? '<div class="rp-env">✅ ' + 'Mensagem enviada (' + (TIPOS[tipo] || 'contato') + ') em ' + quando(rec.t) + (rec.por ? ' por ' + esc(rec.por) : '') + ' · <a href="#" class="rp-und" data-ek="' + ek + '">desfazer</a></div>' : '';
    var mk = rec ? '' : '<button class="rp-b rp-ok" data-ek="' + ek + '" data-en="' + en + '" data-tp="' + tipo + '" title="Toque depois de mandar a mensagem">✅ Marcar como enviada</button>';
    return wa + mk + sel;
  }
  function feito(u, tipo, cliente) { return ls('rp_feito_' + hojeISO() + '_' + u + '_' + tipo + '_' + cliente) === '1'; }
  function hue(n) { var h = 0, s = String(n); for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) % 360; return h; }
  function iniciais(n) { var p = String(n).trim().split(/\s+/).filter(Boolean); return (((p[0] || '')[0] || '') + (p.length > 1 ? p[p.length - 1][0] : '')).toUpperCase(); }
  function linha(u, tipo, cliente, detalhe, acoes, extra, chave) {
    return '<div class="rp-l"><div class="rp-av" style="--h:' + hue(cliente) + '">' + esc(iniciais(cliente)) + '</div><div class="rp-t"><div class="rp-nm">' + esc(bonito(cliente)) + '</div>' +
      '<div class="rp-d">' + detalhe + '</div>' + (extra || '') + '</div><div class="rp-a">' + acoes + '</div></div>';
  }
  var ABERTO = {}; // lembra o que a recepcao expandiu
  var VISIVEIS = 5; // quantas ficam a vista em cada tema; o resto abre em "Ver todas"
  function bloco(id, titulo, sub, itens, vazio, vis) {
    if (vis == null) vis = VISIVEIS;
    var corpo = itens.length ? itens.slice(0, vis).join('') : '<div class="rp-vazio">' + vazio + '</div>';
    var resto = itens.length > vis ? '<details class="rp-mais" data-id="' + id + '"' + (ABERTO[id] ? ' open' : '') + '><summary>Ver todas (' + itens.length + ')</summary>' + itens.slice(vis).join('') + '</details>' : '';
    return '<section class="rp-s rp-t-' + id + '" id="rp-' + id + '"><div class="rp-sh"><h3>' + titulo + '</h3><span class="rp-n">' + itens.length + '</span></div><div class="rp-sub">' + sub + '</div><div class="rp-lst">' + corpo + '</div>' + resto + '</section>';
  }
  function pct(v) { return v == null ? '–' : String(v).replace('.', ',') + '%'; }
  function num(v) { return v == null ? '–' : Number(v).toLocaleString('pt-BR'); }
  var ICO = { 'Clientes na base': '👥', 'Ativas (30 dias)': '🟢', 'Novas (30 dias)': '✨', 'Sem vir há +60 dias': '😴', 'Em risco de sumir': '⚠️', 'Voltam à loja': '🔁', 'Recorrentes': '⭐', 'Vieram uma vez só': '☝️', 'Visitas por cliente': '📈', 'Telefone': '📞', 'Aniversário': '🎂', 'E-mail': '✉️', 'Como nos conheceu': '🧭', 'Hoje': '📲', 'Últimos 7 dias': '📅', 'Últimos 30 dias': '🗓️' };
  function tile(rot, val, dica, tom) {
    var m = /^([0-9]+(?:,[0-9]+)?)%$/.exec(String(val)), barra = m ? '<div class="rp-bar"><i style="width:' + Math.min(100, parseFloat(m[1].replace(',', '.'))) + '%"></i></div>' : '';
    return '<div class="rp-k' + (tom ? ' rp-k-' + tom : '') + '"><div class="rp-ki">' + (ICO[rot] || '•') + '</div><div class="rp-kv">' + val + '</div><div class="rp-kr">' + rot + '</div><div class="rp-kd">' + dica + '</div>' + barra + '</div>';
  }
  function kpis(a, L) {
    var s = a.clientes_snapshot, cad = (a.clientes_cadastro || {}).cobertura;
    if (!s) return '';
    function cob(v) { return v == null ? '' : (v >= 90 ? 'ok' : (v >= 60 ? 'at' : 'ruim')); }
    var g1 = tile('Clientes na base', num(s.total_base), 'cadastradas na loja') +
      tile('Ativas (30 dias)', num(s.ativos_30d), 'vieram no último mês') +
      tile('Novas (30 dias)', num(s.novos_30d), 'primeira visita recente') +
      tile('Sem vir há +60 dias', num(s.dormentes_60d), 'chamar de volta', s.dormentes_60d ? 'at' : '') +
      tile('Em risco de sumir', num(s.n_alerta_churn), 'lista de Resgate abaixo', s.n_alerta_churn ? 'at' : '');
    var g2 = tile('Voltam à loja', pct(s.pct_recorrentes), 'clientes com 2+ visitas', s.pct_recorrentes >= 60 ? 'ok' : 'at') +
      tile('Recorrentes', num(s.n_recorrentes), 'vieram 2 vezes ou mais') +
      tile('Vieram uma vez só', num(s.n_uma_vez), 'oportunidade de fidelizar', s.n_uma_vez ? 'at' : '') +
      tile('Visitas por cliente', s.freq_media_visitas == null ? '–' : String(s.freq_media_visitas).replace('.', ','), 'média no ano');
    var g3 = cad ? tile('Telefone', pct(cad.telefone), 'sem ele não há WhatsApp', cob(cad.telefone)) +
      tile('Aniversário', pct(cad.data_nasc), 'permite o parabéns', cob(cad.data_nasc)) +
      tile('E-mail', pct(cad.email), 'cadastrar na recepção', cob(cad.email)) +
      tile('Como nos conheceu', pct(cad.canal_aquisicao), 'ajuda a medir a divulgação', cob(cad.canal_aquisicao)) : '';
    var g4 = (L && (L.hoje != null || L['7d'] != null)) ? tile('Hoje', num(L.hoje), 'conversas iniciadas pelos anúncios') + tile('Últimos 7 dias', num(L['7d']), 'cada uma é uma cliente a retornar') + tile('Últimos 30 dias', num(L['30d']), 'responder e checar se veio') : '';
    return '<div class="rp-kg"><h3>👥 Clientes</h3><div class="rp-kw">' + g1 + '</div></div>' +
      '<div class="rp-kg"><h3>🔁 Recorrência</h3><div class="rp-kw">' + g2 + '</div></div>' +
      (g3 ? '<div class="rp-kg"><h3>✅ Qualidade do cadastro</h3><div class="rp-kw">' + g3 + '</div></div>' : '') +
      (g4 ? '<div class="rp-kg rp-kg-hero"><h3>📲 Leads dos anúncios (Meta)</h3><div class="rp-kw">' + g4 + '</div></div>' : '');
  }
  function inputCfg(k, rot, v, dica) { return '<label class="rp-f1"><span>' + rot + '</span><input data-cfg="' + k + '" value="' + esc(v) + '" placeholder="' + esc(dica || '') + '"></label>'; }

  // ================= PARCERIAS (01/12/2026) =================
  // Lista de lugares num raio de 5 km (academias, clubes, hospitais) para prospectar parcerias.
  // Base: data/parcerias_base.json (so nomes de lugares, sem contato). As anotacoes da recepcao
  // (etapa, decisor, telefone, proximo passo) ficam neste aparelho e, se o registro compartilhado
  // estiver ligado, sao enviadas a ele com a chave "parc|<id>". Nada e enviado a ninguem daqui.
  var VISTA = 'cli', PARC_BASE = null, PARC_ERRO = false, PF = { q: '', etapa: '', faixa: '', atras: false };
  var ETAPAS = ['Mapeado', 'Visitado', 'Em conversa', 'Proposta enviada', 'Piloto', 'Parceiro ativo', 'Pausado', 'Descartado'];
  var ETAPA_FIM = { 'Pausado': 1, 'Descartado': 1, 'Parceiro ativo': 1 };
  var CANAIS = ['Visita', 'WhatsApp', 'Ligação', 'E-mail', 'Evento', 'Indicação'];
  var RESULTADOS = ['Mensagem enviada', 'Sem resposta', 'Pediu retorno', 'Marcou conversa', 'Interessado', 'Sem interesse', 'Pediu proposta'];
  var PUBLICO = { A: 'Atletas · Spa', B: 'Mulheres que treinam · Escova e Spa', C: 'Equipes grandes · programa de bem-estar', D: 'Eventos e clubes' };
  function vistas() {
    return '<div class="rp-vistas"><button type="button" class="rp-vista' + (VISTA === 'cli' ? ' on' : '') + '" data-v="cli">📋 Hoje na recepção</button>' +
      '<button type="button" class="rp-vista' + (VISTA === 'parc' ? ' on' : '') + '" data-v="parc">🤝 Parcerias</button>' +
      '<button type="button" class="rp-vista' + (VISTA === 'vagas' ? ' on' : '') + '" data-v="vagas">👥 Vagas</button>' +
      '<button type="button" class="rp-vista' + (VISTA === 'est' ? ' on' : '') + '" data-v="est">📦 Estoque</button></div>';
  }
  function parcLer() { try { return JSON.parse(ls('rp_parc') || '{}'); } catch (e) { return {}; } }
  function parcMesclar() {
    var loc = parcLer(), env = envLer(), mudou = false;
    Object.keys(env).forEach(function (k) {
      if (k.indexOf('parc|') !== 0) return;
      var id = k.slice(5), r = env[k], d;
      try { d = JSON.parse(r.n); } catch (e) { return; }
      if (!d || typeof d !== 'object') return;
      if (!loc[id] || new Date(r.t) > new Date(loc[id].t || 0)) { d.t = r.t; loc[id] = d; mudou = true; }
    });
    if (mudou) ls('rp_parc', JSON.stringify(loc));
    return loc;
  }
  function parcSalvar(id, d, por) {
    var loc = parcLer();
    d.t = new Date().toISOString();
    loc[id] = d;
    ls('rp_parc', JSON.stringify(loc));
    syncPost([{ key: 'parc|' + id, rec: { t: d.t, n: JSON.stringify(d), tp: 'parc', por: por || '' } }]);
  }
  // Parcerias ja fechadas (memoria do projeto, 03/12/2026). Termo nao lido = NAO VEJO; nunca inventar.
  // Com "id" de p0xx o lugar ja esta na base; os demais entram so aqui.
  var ATIVOS = [
    { id: 'p005', lojas: 'Spa', combinado: 'Evento do Spa feito na academia. Termos da parceria: NÃO VEJO.' },
    { id: 'a-marcos', nome: 'Marcos Odontologia', tipo: 'odontologia', end: 'Av. Dep. Emílio Carlos, 251', tel: '(11) 99271-1072', ig: 'marcos_odontologia', lojas: 'Escova e Spa',
      combinado: 'Voucher dos dois lados, 1 por cliente, sem validade. Nossa cliente: 50% na 1ª visita na Marcos. Cliente da Marcos: 1 adicional na 1ª terapia (Spa) ou 1 tratamento sem custo depois do 1º (Escova).' },
    { id: 'a-galo', nome: 'Desafio ao Galo', tipo: 'campeonato de futevôlei', lojas: 'Escova e Spa', combinado: 'A Escova patrocina o campeonato; o Spa fez massagem nos atletas.' },
    { id: 'a-katia', nome: 'Katia Miranda Odonto', tipo: 'odontologia', lojas: 'Escova e Spa', combinado: 'Termos: NÃO VEJO.' },
    { id: 'a-yazigi', nome: 'Yázigi Limão', tipo: 'escola de idiomas', end: 'R. Roque de Morais, 180', ig: 'yazigi_limao', lojas: 'Escova e Spa', combinado: 'Termos: NÃO VEJO.' }
  ];
  var ATIVO = {}; ATIVOS.forEach(function (a) { ATIVO[a.id] = a; });
  function ultimoContato(d) { var l = (d.log || [])[(d.log || []).length - 1]; return d.ult || (l && l.d) || ''; }
  function diasAtras(n) { var d = new Date(Date.now() - n * 86400000); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function segundaISO() { var d = new Date(); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  // Primeiro contato: sem preco nem desconto (regra da aba). Comercial monta a proposta depois.
  function textoParc(b, c) {
    var loja = b.pub === 'A' ? LOJAS.spa.nome : LOJAS[unidade()].nome;
    var pub = { A: 'os alunos', B: 'os alunos', C: 'a equipe', D: 'os associados e atletas' }[b.pub] || 'o público';
    return 'Oi, tudo bem? Aqui é ' + (c.nome || '[seu nome]') + ', do ' + loja + '. Estamos montando parcerias com vizinhos do bairro e o ' + b.nome +
      ' tem tudo a ver com a gente: queremos oferecer um benefício para ' + pub + ' de vocês. Com quem posso falar sobre isso? Se preferir, passo aí para apresentar pessoalmente.';
  }
  function faixaKm(km) { return km <= 2.5 ? 1 : (km <= 4 ? 2 : 3); }
  function atrasado(d) { return !!(d.dprox && d.dprox < hojeISO() && !ETAPA_FIM[d.etapa || 'Mapeado']); }
  var PARC_SEM = null;
  function carregarBase() {
    if (PARC_BASE || window.__parcCarregando) return;
    window.__parcCarregando = true;
    fetch('data/parcerias_base.json?_=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (j) { PARC_BASE = j; PARC_ERRO = false; window.__parcCarregando = false; desenhar(); })
      .catch(function () { PARC_ERRO = true; window.__parcCarregando = false; desenhar(); });
    // Resumo gravado pela rotina de segunda (docs/rotinas/parcerias_semanal.md); se faltar, a aba segue sem ele.
    fetch('data/parcerias_semana.json?_=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (j) { PARC_SEM = j; desenhar(); } })
      .catch(function () {});
  }
  function opts(lista, atual, vazio) {
    return (vazio ? '<option value="">' + esc(vazio) + '</option>' : '') + lista.map(function (x) { return '<option' + (x === atual ? ' selected' : '') + '>' + esc(x) + '</option>'; }).join('');
  }
  function campoP(f, rot, v, tipo, dica) {
    return '<label class="rp-f1"><span>' + esc(rot) + '</span><input data-pf="' + f + '" type="' + (tipo || 'text') + '" value="' + esc(v || '') + '"' + (dica ? ' placeholder="' + esc(dica) + '"' : '') + '></label>';
  }
  function linhaParc(b, d, txtI) {
    var et = d.etapa || 'Mapeado', fx = faixaKm(b.km), atr = atrasado(d);
    var meta = esc(b.tipo) + (b.km != null ? ' · ' + String(b.km).replace('.', ',') + ' km · faixa ' + fx : '') + (b.end ? ' · ' + esc(b.end) : '');
    var A = ATIVO[b.id], uc = ultimoContato(d);
    if (A) meta += '<div class="rp-d"><strong>' + esc(A.lojas) + ':</strong> ' + esc(A.combinado) + '</div><div class="rp-d' + (!uc || uc < diasAtras(30) ? ' pc-atr' : '') + '">Último contato registrado: ' + (uc ? esc(dataBR(uc)) : 'nenhum') + (!uc || uc < diasAtras(30) ? ' · vale um alô' : '') + '</div>';
    var prox = d.prox || d.dprox ? '<div class="rp-d' + (atr ? ' pc-atr' : '') + '">' + (atr ? '⏰ <strong>atrasado</strong> · ' : 'Próximo: ') + esc(d.prox || 'definir passo') + (d.dprox ? ' · ' + esc(dataBR(d.dprox)) : '') + '</div>' : '';
    var quem = (d.decisor || d.fone) ? '<div class="rp-d">' + esc(d.decisor || '') + (d.cargo ? ' (' + esc(d.cargo) + ')' : '') + (d.fone ? ' · ' + esc(d.fone) : '') + '</div>' : '';
    var obs = (b.obs && !d.obs) ? '<div class="rp-d pc-nota">' + esc(b.obs) + '</div>' : '';
    // registro em um toque (o formulario completo continua em "Editar")
    var Q = A ? [['✅ Falei com eles', 'Contato de rotina']] : ETAPA_FIM[et] ? [] : [['📤 Mandei', 'Mensagem enviada'], ['📅 Marcou conversa', 'Marcou conversa'], ['📄 Pediu proposta', 'Pediu proposta'], ['❌ Sem interesse', 'Sem interesse']];
    var rap = Q.map(function (q) { return '<button type="button" class="rp-b rp-ok pc-q" data-id="' + esc(b.id) + '" data-r="' + esc(q[1]) + '">' + q[0] + '</button>'; }).join('');
    var log = (d.log || []).slice(-3).reverse().map(function (x) { return '<div class="rp-d">· ' + esc(dataBR(x.d)) + ' ' + esc(x.c || '') + (x.r ? ' → ' + esc(x.r) : '') + (x.n ? ': ' + esc(x.n) : '') + '</div>'; }).join('');
    var tel = String((d.fone || b.whatsapp || b.tel || '')).replace(/\D/g, '');
    var celular = (!d.fone && b.whatsapp) || (tel.length >= 11 && tel.charAt(tel.length - 9) === '9');
    var wa = celular ? '<a class="rp-b rp-ok" target="_blank" rel="noopener" href="https://wa.me/' + (tel.length <= 11 ? '55' + tel : tel) + '">Abrir WhatsApp</a>' : '';
    // contatos pesquisados em fontes publicas (so o que foi lido em pagina; vazio = NAO VEJO)
    var ig = String(b.ig || '').replace(/^@/, '').replace(/[^A-Za-z0-9._]/g, '');
    var site = /^https:\/\//.test(b.site || '') ? b.site : '';
    var cont = [];
    if (b.tel) cont.push('📞 ' + esc(b.tel));
    if (ig) cont.push('<a href="https://instagram.com/' + esc(ig) + '" target="_blank" rel="noopener">📷 @' + esc(ig) + '</a>');
    if (site) cont.push('<a href="' + esc(site) + '" target="_blank" rel="noopener">🌐 site</a>');
    if (b.whatsapp && b.whatsapp !== b.tel) cont.push('💬 ' + esc(b.whatsapp));
    if (b.email) cont.push('<a href="mailto:' + esc(b.email) + '">✉️ ' + esc(b.email) + '</a>');
    if (/^https:\/\//.test(b.facebook || '')) cont.push('<a href="' + esc(b.facebook) + '" target="_blank" rel="noopener">📘 Facebook</a>');
    if (/^https:\/\//.test(b.maps || '')) cont.push('<a href="' + esc(b.maps) + '" target="_blank" rel="noopener">📍 Maps</a>');
    var extra = (b.status && b.status !== 'ativo' ? '<div class="rp-d pc-atr">⚠️ Situação: ' + esc(b.status) + '</div>' : '') +
      (b.quem ? '<div class="rp-d"><strong>Procurar:</strong> ' + esc(b.quem) + '</div>' : '') +
      (b.canal ? '<div class="rp-d"><strong>Canal de parceria:</strong> ' + (/^https:\/\//.test(b.canal) ? '<a href="' + esc(b.canal) + '" target="_blank" rel="noopener">abrir</a>' : esc(b.canal)) + '</div>' : '') +
      (b.horario ? '<div class="rp-d">🕐 ' + esc(b.horario) + '</div>' : '');
    var pesq = extra + (b.pesq ? '<div class="rp-d">' + (cont.length ? cont.join(' · ') : 'Sem contato achado (NÃO VEJO)') + '</div>' +
      '<details class="pc-ed"><summary>Pesquisa e o que conferir</summary><div class="rp-d pc-nota">Pesquisado em ' + esc(dataBR(b.pesq)) + (b.fonte ? ' · fonte: ' + esc(b.fonte) : '') + (b.conf ? '<br><strong>Conferir:</strong> ' + esc(b.conf) : '') + '</div></details>' : (cont.length ? '<div class="rp-d">' + cont.join(' · ') + '</div>' : ''));
    var form = '<details class="pc-ed"><summary>Editar tudo (decisor, próximo passo, observação)</summary><div class="pc-form" data-id="' + esc(b.id) + '">' +
      '<label class="rp-f1"><span>Etapa</span><select data-pf="etapa">' + opts(ETAPAS, et) + '</select></label>' +
      campoP('resp', 'Quem da equipe cuida', d.resp) + campoP('decisor', 'Decisor (nome)', d.decisor) + campoP('cargo', 'Cargo', d.cargo) +
      campoP('fone', 'WhatsApp ou telefone', d.fone, 'tel') + campoP('pessoas', 'Pessoas (alunos ou funcionários). Só se alguém do lugar disse', d.pessoas) +
      campoP('prox', 'Próximo passo', d.prox, 'text', 'ex.: voltar com o cartão') + campoP('dprox', 'Data do próximo passo', d.dprox, 'date') +
      '<label class="rp-f1"><span>Observações</span><input data-pf="obs" value="' + esc(d.obs || '') + '"></label>' +
      '<div class="pc-reg"><strong>Registrar um contato agora</strong>' +
      '<label class="rp-f1"><span>Canal</span><select data-pf="canal">' + opts(CANAIS, '', 'Nenhum') + '</select></label>' +
      '<label class="rp-f1"><span>Resultado</span><select data-pf="res">' + opts(RESULTADOS, '', 'Escolha') + '</select></label>' +
      '<label class="rp-f1"><span>O que foi dito ou combinado</span><input data-pf="nota"></label></div>' +
      '<div class="rp-a"><button type="button" class="rp-b rp-wa pc-save">Salvar</button></div></div></details>';
    var cp = (txtI != null) ? '<button type="button" class="rp-b rp-wa pc-cp" data-i="' + txtI + '">Copiar texto</button>' : '';
    return '<div class="rp-l pc-l' + (atr ? ' pc-atr-l' : '') + '"><div class="rp-av" style="--h:' + hue(b.nome) + '">' + esc(iniciais(b.nome)) + '</div>' +
      '<div class="rp-t"><div class="rp-nm">' + esc(b.nome) + ' <span class="pc-et pc-et-' + ETAPAS.indexOf(et) + '">' + esc(et) + '</span></div>' +
      '<div class="rp-d">' + meta + '</div>' + pesq + quem + prox + obs + log + form + '</div><div class="rp-a">' + cp + wa + rap + '</div></div>';
  }
  function desenharParc(alvo) {
    var c = cfg(unidade());
    if (!PARC_BASE) {
      alvo.innerHTML = vistas() + '<div class="rp-top"><h2>🤝 Parcerias</h2></div><div class="rp-s"><div class="rp-vazio">' +
        (PARC_ERRO ? 'Não consegui abrir a lista de parcerias. Atualize a página.' : 'Carregando a lista…') + '</div></div>';
      carregarBase();
      return;
    }
    var salvo = parcMesclar(), q = (PF.q || '').trim().toLowerCase();
    var itens = PARC_BASE.concat(ATIVOS.filter(function (a) { return a.nome; })).map(function (b) {
      var d = salvo[b.id] || (ATIVO[b.id] ? { etapa: 'Parceiro ativo' } : {});
      return { b: b, d: d };
    });
    var tot = itens.length, ativos = 0, atrs = 0, parc = 0;
    itens.forEach(function (x) {
      var e = x.d.etapa || 'Mapeado';
      if (e === 'Em conversa' || e === 'Proposta enviada' || e === 'Piloto' || e === 'Visitado') ativos++;
      if (e === 'Parceiro ativo') parc++;
      if (atrasado(x.d)) atrs++;
    });
    var lista = itens.filter(function (x) {
      var e = x.d.etapa || 'Mapeado';
      if (q && (x.b.nome + ' ' + x.b.tipo + ' ' + (x.d.decisor || '')).toLowerCase().indexOf(q) < 0) return false;
      if (PF.etapa && e !== PF.etapa) return false;
      if (PF.faixa && String(faixaKm(x.b.km)) !== PF.faixa) return false;
      if (PF.atras && !atrasado(x.d)) return false;
      return true;
    });
    function peso(x) { var e = x.d.etapa || 'Mapeado'; return atrasado(x.d) ? 0 : (ETAPA_FIM[e] ? (e === 'Parceiro ativo' ? 2 : 4) : (e === 'Mapeado' ? 3 : 1)); }
    lista.sort(function (x, y) { return peso(x) - peso(y) || x.b.km - y.b.km; });
    var nota = SYNC ? 'Anotações compartilhadas entre os aparelhos (registro da recepção).' : 'As anotações ficam só neste aparelho até o registro compartilhado ser ligado.';
    var TXT = [];
    function secoesVivas() {
      var seg = segundaISO(), ct = 0, conv = 0, prop = 0;
      itens.forEach(function (x) { (x.d.log || []).forEach(function (l) { if (l.d >= seg) { ct++; if (l.r === 'Marcou conversa') conv++; if (l.r === 'Pediu proposta') prop++; } }); });
      var placar = '<div class="rp-s"><div class="rp-sh"><h3>📊 Placar da semana</h3><span class="rp-n">' + ct + '/5</span></div>' +
        '<div class="rp-sub">Desde segunda, ' + esc(dataBR(seg)) + '. Meta: 5 contatos por semana nas duas lojas. Responsável: Carollina, que confere o placar toda sexta. Conta cada toque nos botões de contato.</div>' +
        (PARC_SEM && (PARC_SEM.aprendizado || []).length ? '<div class="rp-sub"><strong>O que tem dado resposta</strong> (rotina de ' + esc(dataBR(PARC_SEM.data)) + '):' + PARC_SEM.aprendizado.slice(0, 3).map(function (t) { return '<br>· ' + esc(t); }).join('') + '</div>' : '') +
        '<div class="rp-kw" style="padding:0 16px 14px">' + tile1('contatos feitos', ct, ct >= 5 ? 'ok' : (ct ? 'at' : 'ruim')) + tile1('conversas marcadas', conv, conv ? 'ok' : '') + tile1('pediram proposta', prop, prop ? 'ok' : '') + '</div></div>';
      var ats = itens.filter(function (x) { return (x.d.etapa || 'Mapeado') === 'Parceiro ativo'; })
        .sort(function (x, y) { return (ultimoContato(x.d) || '0').localeCompare(ultimoContato(y.d) || '0'); });
      var secAt = '<div class="rp-s"><div class="rp-sh"><h3>🤝 Parceiros ativos</h3><span class="rp-n">' + ats.length + '</span></div>' +
        '<div class="rp-sub">O que já está combinado. Quem está há mais tempo sem contato vem primeiro. Falou com eles? Toque em "Falei com eles".</div>' +
        '<div class="rp-lst">' + ats.map(function (x) { return linhaParc(x.b, x.d); }).join('') + '</div></div>';
      var ordem = { A: 0, B: 1, C: 2, D: 3 };
      var cinco = itens.filter(function (x) { var e = x.d.etapa || 'Mapeado'; return (e === 'Mapeado' || e === 'Visitado') && !ATIVO[x.b.id] && (x.b.whatsapp || x.b.tel || x.d.fone) && !/fechado|não confirmado/.test(x.b.status || '') && !(x.d.log || []).length; })
        .sort(function (x, y) { return (ordem[x.b.pub] - ordem[y.b.pub]) || ((y.b.whatsapp ? 1 : 0) - (x.b.whatsapp ? 1 : 0)) || (x.b.km - y.b.km); }).slice(0, 5);
      var sec5 = '<div class="rp-s"><div class="rp-sh"><h3>🎯 5 desta semana</h3><span class="rp-n">' + cinco.length + '</span></div>' +
        '<div class="rp-sub">Os mais perto, com telefone e público que combina com a gente. Copie o texto, mande e toque no que aconteceu: o lugar sai daqui e entra o próximo. Nada de preço no primeiro contato; proposta é com o Comercial.</div>' +
        '<div class="rp-lst">' + (cinco.length ? cinco.map(function (x) { var i = TXT.push(textoParc(x.b, c)) - 1; return linhaParc(x.b, x.d, i); }).join('') : '<div class="rp-vazio">Nenhum lugar com telefone esperando o primeiro contato.</div>') + '</div></div>';
      return placar + secAt + sec5;
    }
    var tile1 = function (r, v, tom) { return '<div class="rp-k' + (tom ? ' rp-k-' + tom : '') + '"><div class="rp-kv">' + v + '</div><div class="rp-kr">' + r + '</div></div>'; };
    var html = vistas() + '<div class="rp-top"><h2>🤝 Parcerias · raio de 5 km</h2><div class="rp-meta">' + nota + ' Nenhuma mensagem sai daqui: é só o caderno da equipe.</div>' +
      '<div class="rp-kw">' + tile1('lugares mapeados', tot) + tile1('em andamento', ativos, ativos ? 'at' : '') + tile1('com data vencida', atrs, atrs ? 'ruim' : 'ok') + tile1('parceiros ativos', parc, parc ? 'ok' : '') + '</div>' +
      '<div class="pc-filtros"><input id="pc-busca" type="search" placeholder="Buscar lugar ou decisor…" value="' + esc(PF.q) + '">' +
      '<select id="pc-etapa"><option value="">Todas as etapas</option>' + opts(ETAPAS, PF.etapa) + '</select>' +
      '<select id="pc-faixa"><option value="">Todas as distâncias</option><option value="1"' + (PF.faixa === '1' ? ' selected' : '') + '>Faixa 1 · até 2,5 km</option><option value="2"' + (PF.faixa === '2' ? ' selected' : '') + '>Faixa 2 · 2,5 a 4 km</option><option value="3"' + (PF.faixa === '3' ? ' selected' : '') + '>Faixa 3 · 4 a 5 km</option></select>' +
      '<label class="pc-chk"><input type="checkbox" id="pc-atras"' + (PF.atras ? ' checked' : '') + '> só atrasados</label></div></div>' +
      secoesVivas() +
      '<details class="rp-s rp-t-env pc-todos"' + (PF.q || PF.etapa || PF.faixa || PF.atras ? ' open' : '') + '><summary class="rp-sh"><h3>Todos os lugares (toque para abrir)</h3><span class="rp-n">' + lista.length + '</span></summary>' +
      '<div class="rp-sub">Atrasados primeiro, depois quem está em andamento, depois os ainda não visitados. Rede ou franquia: perguntar se a unidade pode fechar parceria. Sem preço nem desconto no primeiro contato.</div>' +
      '<div class="rp-lst">' + (lista.length ? lista.map(function (x) { return linhaParc(x.b, x.d); }).join('') : '<div class="rp-vazio">Nenhum lugar com esse filtro.</div>') + '</div></details>' +
      '<div class="rp-meta" style="margin-top:10px">Lista de 01/12/2026 (OpenStreetMap): pode haver lugar fechado ou nome velho. Confirme antes de ir.</div>';
    alvo.innerHTML = html;
    var b = document.getElementById('pc-busca');
    b.addEventListener('input', function () { PF.q = b.value; var pos = b.selectionStart; desenhar(); var n = document.getElementById('pc-busca'); n.focus(); try { n.setSelectionRange(pos, pos); } catch (e) {} });
    document.getElementById('pc-etapa').addEventListener('change', function (ev) { PF.etapa = ev.target.value; desenhar(); });
    document.getElementById('pc-faixa').addEventListener('change', function (ev) { PF.faixa = ev.target.value; desenhar(); });
    document.getElementById('pc-atras').addEventListener('change', function (ev) { PF.atras = ev.target.checked; desenhar(); });
    alvo.querySelectorAll('.pc-q').forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (!c.nome) {
          var nm = (window.prompt('Seu nome (fica salvo neste aparelho e assina o que você marcar):') || '').trim();
          if (!nm) return;
          var sv = {}; try { sv = JSON.parse(ls('rp_cfg_' + unidade()) || '{}'); } catch (e) {}
          sv.nome = nm; ls('rp_cfg_' + unidade(), JSON.stringify(sv)); c.nome = nm;
        }
        var id = btn.getAttribute('data-id'), r = btn.getAttribute('data-r'), ant = parcLer()[id] || (ATIVO[id] ? { etapa: 'Parceiro ativo' } : {}), d = {};
        Object.keys(ant).forEach(function (k) { d[k] = ant[k]; });
        d.log = (d.log || []).concat([{ d: hojeISO(), c: 'WhatsApp', r: r, n: '', por: c.nome }]).slice(-15);
        d.ult = hojeISO();
        if (r === 'Mensagem enviada') { d.prox = 'Cobrar resposta'; d.dprox = diasAtras(-3); }
        if (r === 'Marcou conversa') { d.etapa = 'Em conversa'; d.prox = 'Conversa marcada: anotar data em Editar'; d.dprox = ''; }
        if (r === 'Pediu proposta') { d.etapa = 'Em conversa'; d.prox = 'Comercial monta a proposta'; d.dprox = diasAtras(-2); }
        if (r === 'Sem interesse') { d.etapa = 'Descartado'; d.prox = ''; d.dprox = ''; }
        parcSalvar(id, d, c.nome);
        desenhar();
      });
    });
    alvo.querySelectorAll('.pc-cp').forEach(function (btn) { btn.addEventListener('click', function () { copiar(TXT[+btn.getAttribute('data-i')], btn); }); });
    alvo.querySelectorAll('.pc-save').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var f = btn.closest('.pc-form'), id = f.getAttribute('data-id');
        function v(n) { var e = f.querySelector('[data-pf="' + n + '"]'); return e ? String(e.value || '').trim() : ''; }
        var ant = parcLer()[id] || {}, d = {};
        Object.keys(ant).forEach(function (k) { d[k] = ant[k]; });
        ['etapa', 'resp', 'decisor', 'cargo', 'fone', 'pessoas', 'prox', 'dprox', 'obs'].forEach(function (n) { d[n] = v(n); });
        if (v('canal') || v('nota') || v('res')) {
          d.log = (d.log || []).concat([{ d: hojeISO(), c: v('canal'), r: v('res'), n: v('nota'), por: c.nome || '' }]).slice(-15);
          d.ult = hojeISO();
        }
        parcSalvar(id, d, c.nome);
        desenhar();
      });
    });
  }

  // ---------- CRM das conversas ----------
  // Cada conversa aberta tem etapa, responsavel, proximo passo e prazo. Grava no mesmo registro
  // compartilhado das mensagens enviadas (chave loja|crm|id, JSON em n). Nada e enviado a cliente.
  var CRM_ETAPAS = ['Nova', 'Respondida', 'Convidada', 'Disse que vem', 'Veio', 'Perdida'];
  var CRM_FIM = { 'Veio': 1, 'Perdida': 1 };
  var CRM_ANTIGO = { resp: 'Respondida', conv: 'Convidada', agend: 'Disse que vem', sem: 'Perdida' }; // botoes da tela anterior
  var CRM_PESSOAL = /\d{4,5}[-\s]?\d{4}\b|\d{3}\.\d{3}\.\d{3}|[\w.+-]+@[\w-]+\.\w/;
  var CRM = {}; // conversas desenhadas, por chave
  // "14/12, 19h04" ou "26/11" -> etiqueta "há N dias" (vermelha a partir de 3).
  function idade(q) {
    var m = /^(\d{1,2})\/(\d{1,2})/.exec(q || ''), hoje = new Date();
    if (!m) return '';
    var d = new Date(hoje.getFullYear(), +m[2] - 1, +m[1]);
    if (d > hoje) d.setFullYear(d.getFullYear() - 1);
    var n = Math.floor((new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate()) - d) / 86400000);
    return ' <span class="rp-idade' + (n >= 3 ? ' rp-idade-v' : '') + '">' + (n <= 0 ? 'hoje' : n === 1 ? 'há 1 dia' : 'há ' + n + ' dias') + '</span>';
  }
  function crmLista(u, C, env) {
    var mapa = {};
    ((C && C[u]) || []).forEach(function (x) {
      var ant = env[u + '|conv|' + x.id];
      mapa[u + '|crm|' + x.id] = { nome: x.nome || 'Conversa sem nome', canal: x.canal, quando: x.quando, assunto: x.assunto, resposta: x.resposta,
        etapa: (ant && !ant.x && CRM_ANTIGO[ant.rs]) || 'Nova', dono: x.quem || 'Recepção', passo: x.fazer, prazo: '' };
    });
    Object.keys(env).forEach(function (k) {
      if (k.indexOf(u + '|crm|') !== 0 || env[k].x) return;
      var d; try { d = JSON.parse(env[k].n); } catch (e) { return; }
      if (!d || typeof d !== 'object') return;
      var b = mapa[k] || {};
      Object.keys(d).forEach(function (c) { if (!(mapa[k] && /^(nome|canal|quando|assunto)$/.test(c))) b[c] = d[c]; });  // a leitura do dia manda no que a cliente disse
      b.t = env[k].t; b.por = env[k].por;
      if (mapa[k] && CRM_FIM[b.etapa] && d.quando !== mapa[k].quando) b.etapa = 'Nova';  // voltou a escrever
      mapa[k] = b;
    });
    return mapa;
  }
  function crmSalvar(k, muda, por) {
    var d = {}, x = CRM[k] || {}, atual = envLer()[k];
    if (atual && !atual.x) try { var at = JSON.parse(atual.n); Object.keys(at).forEach(function (c) { x[c] = at[c]; }); } catch (e) {}  // o que outro aparelho ja gravou
    ['nome', 'canal', 'quando', 'assunto', 'etapa', 'dono', 'passo', 'prazo'].forEach(function (c) { d[c] = c in muda ? muda[c] : (x[c] || ''); });
    if (CRM_PESSOAL.test(d.nome + ' ' + d.assunto + ' ' + d.passo + ' ' + d.dono)) { window.alert('Não escreva telefone, CPF ou e-mail aqui.'); return false; }
    envMarcar(k, { t: new Date().toISOString(), n: JSON.stringify(d), tp: 'crm', por: por || '' });
    return true;
  }
  function crmCampos(x) {
    var op = CRM_ETAPAS.map(function (e) { return '<option' + (e === x.etapa ? ' selected' : '') + '>' + e + '</option>'; }).join('');
    return '<label class="rp-f1"><span>Etapa</span><select data-crm="etapa">' + op + '</select></label>' +
      '<label class="rp-f1"><span>Responsável</span><input data-crm="dono" maxlength="30" value="' + esc(x.dono) + '"></label>' +
      '<label class="rp-f1"><span>Próximo passo</span><input data-crm="passo" maxlength="300" value="' + esc(x.passo) + '"></label>' +
      '<label class="rp-f1"><span>Prazo</span><input data-crm="prazo" type="date" value="' + esc(x.prazo || hojeISO()) + '"></label>';
  }
  function crmLer(f) {
    var d = {};
    f.querySelectorAll('[data-crm]').forEach(function (e) { d[e.getAttribute('data-crm')] = String(e.value || '').trim(); });
    return d;
  }
  function blocoConversas(u) {
    var C = window.fastRecepcaoConversas, hoje = hojeISO(), abertos = [], fechados = [], atrasados = 0;
    CRM = crmLista(u, C, envLer());
    Object.keys(CRM).map(function (k) { var x = CRM[k]; x.k = k; x.atr = !CRM_FIM[x.etapa] && !!x.prazo && x.prazo < hoje; return x; })
      .sort(function (a, b) { return (b.atr - a.atr) || String(a.prazo || hoje).localeCompare(String(b.prazo || hoje)); })
      .forEach(function (x) {
        var fim = CRM_FIM[x.etapa], resp = '';
        if (x.resposta && !fim) resp = '<button type="button" class="rp-b rp-cp" data-i="' + (MSGS.push(x.resposta) - 1) + '">📄 Copiar resposta</button>';
        var passos = fim ? [['Nova', '↩️ Reabrir']] : [['Respondida', '💬 Respondi'], ['Convidada', '📅 Convidei'], ['Disse que vem', '✅ Disse que vem'], ['Veio', '🏁 Veio'], ['Perdida', '🔕 Perdida']];
        var acao = resp + passos.filter(function (p) { return p[0] !== x.etapa; }).map(function (p) { return '<button type="button" class="rp-b rp-ok-crm" data-k="' + esc(x.k) + '" data-e="' + p[0] + '">' + p[1] + '</button>'; }).join('');
        var html = '<div class="rp-l rp-sav rp-crm rp-e' + CRM_ETAPAS.indexOf(x.etapa) + (x.atr ? ' pc-atr-l' : '') + '"><div class="rp-t"><div class="rp-nm">' + esc(x.nome) + ' <span class="pc-et">' + esc(x.etapa) + '</span>' + idade(x.quando) + '</div>' +
          '<div class="rp-d">' + esc([x.canal, x.quando, x.assunto].filter(Boolean).join(' · ')) + '</div>' +
          (fim ? '' : '<div class="rp-d"><strong>Próximo passo:</strong> ' + esc(x.passo || 'definir') + '</div>' +
            '<div class="rp-d' + (x.atr ? ' pc-atr' : '') + '">Responsável: <strong>' + esc(x.dono || 'ninguém') + '</strong> · prazo: <strong>' + esc(x.prazo ? dataBR(x.prazo) : 'hoje') + '</strong>' + (x.atr ? ' · atrasada' : '') + '</div>') +
          (resp ? '<div class="rp-d"><em>' + esc(x.resposta) + '</em></div>' : '') +
          (x.por ? '<div class="rp-d">Marcado por ' + esc(x.por) + ' em ' + quando(x.t) + '</div>' : '') +
          (fim ? '' : '<details class="pc-ed"><summary>Mudar responsável, passo ou prazo</summary><div class="pc-form" data-k="' + esc(x.k) + '">' + crmCampos(x) + '<button type="button" class="rp-b rp-ok-crm crm-save">Salvar</button></div></details>') +
          '</div><div class="rp-a">' + acao + '</div></div>';
        if (x.atr) atrasados++;
        (fim ? fechados : abertos).push(html);
      });
    var lido = C && new Date(C.lido_ate), velho = lido && Date.now() - lido.getTime() > 36 * 3600000;
    var sub = (!C ? '⚠️ A leitura das conversas está indisponível. ' : (velho ? '⚠️ <strong>Lista atrasada.</strong> ' : '') + 'Conversas lidas até ' + quando(C.lido_ate) + '. ') +
      'Toda conversa aberta precisa de responsável, próximo passo e prazo. Nada é enviado sozinho.' +
      (atrasados ? ' <strong class="pc-atr">Atrasadas: ' + atrasados + '.</strong>' : '') +
      (C && C.fora && C.fora[u] ? ' <strong>Mais ' + C.fora[u] + ' conversa(s) ficaram fora desta lista</strong>: registre abaixo ou confira no aplicativo.' : '') +
      (SYNC ? '' : ' Fica só neste aparelho.');
    var nova = '<details class="pc-ed" style="padding:0 16px 14px"><summary>➕ Registrar conversa nova</summary><div class="pc-form" data-k="">' +
      '<label class="rp-f1"><span>Primeiro nome</span><input data-crm="nome" maxlength="20"></label>' +
      '<label class="rp-f1"><span>Canal</span><select data-crm="canal"><option>WhatsApp</option><option>Instagram</option><option>Facebook</option><option>Balcão</option></select></label>' +
      '<label class="rp-f1"><span>O que ela quer</span><input data-crm="assunto" maxlength="200"></label>' +
      crmCampos({ etapa: 'Nova', dono: 'Recepção', passo: '', prazo: '' }) + '<button type="button" class="rp-b rp-ok-crm crm-save">Salvar</button></div></details>';
    var pl = C && C.placar && C.placar[u] ? '<div class="rp-d" style="padding:6px 16px 12px"><strong>Placar</strong> (' + esc(C.placar.semana || '') + '): ' + esc(C.placar[u]) + '</div>' : '';
    var enc = fechados.length ? '<details class="rp-mais" data-id="crmfim"' + (ABERTO.crmfim ? ' open' : '') + '><summary>Encerradas (' + fechados.length + ')</summary>' + fechados.join('') + '</details>' : '';
    return bloco('conversas', '💬 CRM · conversas abertas', sub, abertos, 'Nenhuma conversa aberta.', 10)
      .replace(/<span class="rp-n">\d+<\/span>/, '<span class="rp-n">' + abertos.length + '</span>').replace(/<\/section>$/, function () { return enc + nova + pl + '</section>'; });
  }
  function crmLigar(alvo, assinar) {
    alvo.querySelectorAll('.rp-ok-crm').forEach(function (el) {
      el.addEventListener('click', function () {
        var por = assinar(); if (!por) return;
        var k = el.getAttribute('data-k'), muda;
        if (el.classList.contains('crm-save')) {
          var f = el.closest('.pc-form'); muda = crmLer(f); k = f.getAttribute('data-k');
          if (k) f.querySelectorAll('[data-crm]').forEach(function (e) {  // so o que a pessoa mudou
            var o = e.options ? [].filter.call(e.options, function (op) { return op.defaultSelected; })[0] : null;
            if (e.value === (e.options ? (o || e.options[0]).value : e.defaultValue)) delete muda[e.getAttribute('data-crm')];
          });
          if (!k) {
            if (!muda.nome) { window.alert('Escreva o primeiro nome.'); return; }
            var d = new Date();
            muda.quando = String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0');
            k = unidade() + '|crm|m' + d.getTime();
          }
        } else muda = { etapa: el.getAttribute('data-e'), prazo: CRM[k] && CRM[k].prazo > hojeISO() ? CRM[k].prazo : hojeISO() };
        if (crmSalvar(k, muda, por)) { if (document.activeElement) document.activeElement.blur(); setTimeout(desenhar, 150); }
      });
    });
  }

  // ---------- candidatos as vagas (scripts/recepcao_vagas.py, lista privada do OneDrive) ----------
  // O botao so abre o WhatsApp com o texto pronto; quem manda e a recepcao. "Enviada" usa o registro compartilhado.
  function msgVaga(u, x) {
    var nm = /^N[ÃA]O VEJO/i.test(x.nome || '') ? '' : primeiro(x.nome);
    var vaga = (!x.vaga || /^N[ÃA]O VEJO/i.test(x.vaga)) ? 'trabalhar com a gente' : 'a vaga de ' + x.vaga.toLowerCase();
    return 'Oi' + (nm ? ', ' + nm : '') + ', tudo bem? Aqui é da ' + LOJAS[u].nome + '. Você falou com a gente sobre ' + vaga +
      '. Ainda tem interesse? Podemos marcar uma conversa aqui na loja?';
  }
  // Registro do que a recepcao fez com cada candidato (mesmo registro compartilhado das conversas; chave loja|vaga|id).
  var RES_VAGA = [['cham', '💬 Chamei'], ['entr', '📅 Entrevista marcada'], ['sem', '🔕 Sem retorno'], ['nao', '❌ Não seguir']];
  function desenharVagas(alvo) {
    var C = window.fastRecepcaoVagas, u = unidade();
    MSGS = []; _envc = null;
    var topo = vistas() + '<div class="rp-top"><h2>👥 Candidatos às vagas · ' + LOJAS[u].nome + '</h2></div>';
    if (!C) { alvo.innerHTML = topo + '<div class="rp-s"><div class="rp-vazio">A lista de candidatos ainda não carregou (ou não existe). Atualize a página.</div></div>'; return; }
    var grupos = {}, ordem = [], fim = [], tratados = [], env = envLer();
    (C[u] || []).forEach(function (x) {
      var semNome = /^N[ÃA]O VEJO/i.test(x.nome || '');
      var nome = semNome ? 'Sem nome salvo' : x.nome;
      var k = u + '|vaga|' + (x.id || x.tel || x.nome), rec = env[k], ok = rec && !rec.x;
      var det = esc(x.canal || '') + ' · 1º contato ' + (x.primeiro ? esc(dataBR(x.primeiro)) : 'NÃO VEJO') + ' · <strong>' + esc(x.status) + '</strong>' +
        (x.tel ? '' : ' · telefone NÃO VEJO');
      var extra = x.exp ? '<div class="rp-d"><em>' + esc(x.exp) + '</em></div>' : '';
      var t = tel(x.tel);
      var wa = t ? '<a class="rp-b rp-wa" target="_blank" rel="noopener" href="https://wa.me/' + t + '?text=' + encodeURIComponent(msgVaga(u, x)) + '">💬 Chamar no WhatsApp</a>' : '<span class="rp-b rp-off">sem telefone</span>';
      var acao = ok
        ? '<div class="rp-env">✅ ' + esc((RES_VAGA.filter(function (r) { return r[0] === rec.rs; })[0] || [0, 'Feito'])[1]) + ' em ' + quando(rec.t) + (rec.por ? ' por ' + esc(rec.por) : '') + ' · <a href="#" class="rp-und" data-ek="' + esc(k) + '">desfazer</a></div>'
        : wa + RES_VAGA.map(function (r) { return '<button type="button" class="rp-b rp-ok" data-ek="' + esc(k) + '" data-en="' + esc(nome) + '" data-tp="vaga" data-rs="' + r[0] + '">' + r[1] + '</button>'; }).join('');
      var html = linha(u, 'vaga', nome, det, acao, extra);
      if (ok) { tratados.push({ t: rec.t, h: html }); return; }
      if (x.status === 'contratada' || x.status === 'desistiu') { fim.push(html); return; }
      var v = x.vaga || 'NÃO VEJO';
      if (!grupos[v]) { grupos[v] = []; ordem.push(v); }
      grupos[v].push(html);
    });
    ordem.sort(function (a, b) { return (/^N[ÃA]O VEJO/.test(a) - /^N[ÃA]O VEJO/.test(b)) || grupos[b].length - grupos[a].length; });
    var velho = Date.now() - new Date(C.lido_ate).getTime() > 7 * 86400000;
    var sub = (velho ? '⚠️ <strong>Lista com mais de 7 dias.</strong> ' : '') + 'Conversas lidas até ' + quando(C.lido_ate) +
      '. Mais qualificados e mais recentes primeiro. Confira a conversa antes de chamar: pode já ter sido resolvida. Nada é enviado sozinho.' + (SYNC ? '' : ' O "enviada" fica só neste aparelho.');
    var secoes = ordem.map(function (v, i) {
      return bloco('vaga' + i, /^N[ÃA]O VEJO/.test(v) ? 'Vaga não informada' : esc(v), i ? '' : sub, grupos[v], '');
    }).join('');
    tratados.sort(function (a, b) { return new Date(b.t) - new Date(a.t); });
    secoes += (tratados.length ? bloco('vagatrat', '✅ Já tratados', 'O que a recepção marcou, mais recente primeiro.' + (SYNC ? ' Compartilhado entre os aparelhos.' : ' Fica só neste aparelho.'), tratados.map(function (r) { return r.h; }), '') : '') +
      (fim.length ? bloco('vagafim', 'Contratadas e desistências', 'Só para consulta.', fim, '', 0) : '');
    alvo.innerHTML = topo + (secoes || '<div class="rp-s"><div class="rp-vazio">Nenhum candidato nesta loja.</div></div>');
    ligarAcoes(alvo, u);
  }

  // ---------- estoque: contagem quinzenal (pedido do Rodrigo, 22/12/2026) ----------
  // Quantidades iniciais = lista mandada pelo Rodrigo em 22/12. "min" é o mínimo sugerido na criação
  // (não veio da loja): o item entra em "Comprar" quando a contagem fica nele ou abaixo. Ajuste aqui.
  function esm(g, id, nome, q) { return { g: g, id: id, nome: nome, un: 'vidro', ini: q, min: 1 }; }
  var ESTOQUE = {
    escova: [  // tudo contado em 22/12/2026 na Escova (cabelo, maquiagem e unha)
      { g: 'Acessórios para cabelo', id: 'cab-liga', nome: 'Liguinha preta', un: 'saco', ini: 3, min: 1 },
      { g: 'Acessórios para cabelo', id: 'cab-grampo', nome: 'Grampo (pacote com 50)', un: 'pacote', ini: 2, min: 1 },
      { g: 'Cílios e acessórios', id: 'mq-cilios', nome: 'Cílios postiços 6D', un: 'par', ini: 28, min: 6 },
      { g: 'Cílios e acessórios', id: 'mq-escovinha', nome: 'Escovinha para cílios', un: 'unidade', ini: 50, min: 10 },
      { g: 'Cílios e acessórios', id: 'mq-pincel', nome: 'Pincel de lip gloss', un: 'unidade', ini: 50, min: 10 },
      { g: 'Descartáveis', id: 'mq-cotonete', nome: 'Cotonete', un: 'unidade', ini: 50, min: 10 },
      { g: 'Descartáveis', id: 'mq-mascara', nome: 'Máscara cirúrgica', un: 'unidade', ini: 100, min: 20 },
      { g: 'Descartáveis', id: 'mq-algodao', nome: 'Algodão (pacote de 100 g)', un: 'pacote', ini: 2, min: 1 },
      { g: 'Produtos de maquiagem', id: 'mq-rimel', nome: 'Rímel', un: 'unidade', ini: 1, min: 1 },
      { g: 'Produtos de maquiagem', id: 'mq-johnson', nome: "Johnson's Baby (200 ml)", un: 'frasco', ini: 1, min: 1 },
      esm('Esmaltes Impala', 'imp-lerose', 'Le Rose', 3), esm('Esmaltes Impala', 'imp-cauda', 'Cauda de Sereia', 1),
      esm('Esmaltes Impala', 'imp-sublime', 'Sublime', 1), esm('Esmaltes Impala', 'imp-vinho', 'Vinho', 2),
      esm('Esmaltes Risqué', 'ris-duna', 'Duna', 1), esm('Esmaltes Risqué', 'ris-melissa', 'Melissa', 1),
      esm('Esmaltes Risqué', 'ris-cristal', 'Cristal', 1), esm('Esmaltes Risqué', 'ris-milpurp', 'As Mil Purpurinas', 2),
      esm('Esmaltes Risqué', 'ris-rebu', 'Rebu', 4),
      esm('Esmaltes Anita', 'ani-recomeco', 'Feliz Recomeço', 1), esm('Esmaltes Anita', 'ani-cpf', 'Registrar um CPF', 1),
      esm('Esmaltes Anita', 'ani-despedida', 'Despedida de Solteira', 1), esm('Esmaltes Anita', 'ani-arrisco', 'Arrisco Mesmo', 1),
      esm('Esmaltes Dailus', 'dai-tacas', 'Taças de Cristal', 2),
      { g: 'Materiais e acessórios', id: 'mat-lixa', nome: 'Lixa (pacote com 100)', un: 'pacote', ini: 3, min: 1 },
      { g: 'Materiais e acessórios', id: 'mat-palito', nome: 'Palito', un: 'unidade', ini: 500, min: 100 },
      { g: 'Materiais e acessórios', id: 'mat-alicate', nome: 'Alicate (pacote com 200)', un: 'pacote', ini: 1, min: 1 },
      { g: 'Materiais e acessórios', id: 'mat-polir', nome: 'Bloco de polir', un: 'unidade', ini: 12, min: 3 },
      { g: 'Materiais e acessórios', id: 'mat-lixape', nome: 'Lixa refil para pé', un: 'unidade', ini: 50, min: 10 },
      { g: 'Materiais e acessórios', id: 'mat-escovinha', nome: 'Escovinha para limpar alicate', un: 'unidade', ini: 1, min: 1 },
      { g: 'Materiais e acessórios', id: 'mat-chinelo', nome: 'Chinelo descartável', un: 'par', ini: 24, min: 6 }
    ],
    spa: []
  };
  // Organiza por tipo de produto (pedido do Rodrigo, 22/12); esmalte leva a marca no nome.
  var EST_TIPOS = ['Cabelo', 'Maquiagem', 'Unhas · esmaltes', 'Unhas · materiais', 'Descartáveis'];
  Object.keys(ESTOQUE).forEach(function (u) {
    ESTOQUE[u].forEach(function (it) {
      var pre = it.id.split('-')[0];
      if (/^Esmaltes /.test(it.g)) { it.nome = it.nome + ' (' + it.g.replace('Esmaltes ', '') + ')'; it.g = 'Unhas · esmaltes'; }
      else if (pre === 'cab') it.g = 'Cabelo';
      else if (/^mq-(cotonete|mascara|algodao)$/.test(it.id)) it.g = 'Descartáveis';
      else if (pre === 'mq') it.g = 'Maquiagem';
      else if (pre === 'mat') it.g = 'Unhas · materiais';
    });
    ESTOQUE[u].sort(function (a, b) { return EST_TIPOS.indexOf(a.g) - EST_TIPOS.indexOf(b.g); });  // sort estável: mantém a ordem da lista dentro do tipo
  });
  var EST_INI = '2026-12-22';
  function estContagens(u) {
    var itens = ESTOQUE[u] || [], porData = {}, env = envLer();
    if (itens.length) { var q0 = {}; itens.forEach(function (i) { q0[i.id] = i.ini; }); porData[EST_INI] = { d: EST_INI, por: 'lista inicial', q: q0, t: '' }; }
    Object.keys(env).forEach(function (k) {
      if (k.indexOf('est|' + u + '|') !== 0 || env[k].x) return;
      var d = k.split('|')[2], o;
      try { o = JSON.parse(env[k].n); } catch (e) { return; }
      // mesma data (ex.: contagem no dia da lista inicial): soma por cima, item em branco mantém o valor
      if (o && o.q) porData[d] = { d: d, por: env[k].por || '', q: Object.assign({}, porData[d] ? porData[d].q : {}, o.q), t: env[k].t };
    });
    return Object.keys(porData).sort().map(function (d) { return porData[d]; });
  }
  function proxContagem(iso) {  // contagens nos dias 1 e 16
    var p = iso.split('-').map(Number);
    if (p[2] < 16) return p[0] + '-' + String(p[1]).padStart(2, '0') + '-16';
    var m = p[1] === 12 ? 1 : p[1] + 1, a = p[1] === 12 ? p[0] + 1 : p[0];
    return a + '-' + String(m).padStart(2, '0') + '-01';
  }
  function estAnalise(it, cs) {
    var ult = null, gasto = 0, dias = 0, ant = null;
    cs.forEach(function (c) {
      if (!(it.id in c.q)) return;
      if (ant) {
        var dd = (new Date(c.d) - new Date(ant.d)) / 86400000;
        // subida = compra no meio; sem saber quanto entrou, o intervalo não entra na média
        if (dd > 0 && c.q[it.id] <= ant.q[it.id]) { gasto += ant.q[it.id] - c.q[it.id]; dias += dd; }
      }
      ant = c; ult = c;
    });
    var q = ult ? ult.q[it.id] : null, quinz = dias ? gasto / dias * 15 : 0, motivo = '';
    if (q === null) motivo = '';
    else if (q <= 0) motivo = 'acabou';
    else if (q <= it.min) motivo = q === 1 && it.min === 1 ? 'última unidade' : 'no mínimo (' + it.min + ')';
    else if (quinz > 0 && q - quinz <= it.min) motivo = 'acaba antes da próxima contagem (gasta ~' + Math.round(quinz) + ' por quinzena)';
    return { q: q, quinz: quinz, motivo: motivo };
  }
  function desenharEstoque(alvo) {
    var u = unidade(), L = LOJAS[u], c = cfg(u), itens = ESTOQUE[u] || [];
    var topo = vistas() + '<div class="rp-top"><h2>📦 Estoque · ' + L.nome + '</h2><div class="rp-meta">Contagem nos dias 1 e 16. Cada contagem fica guardada' + (SYNC ? ' e aparece em todos os aparelhos.' : ' só neste aparelho até o registro compartilhado ser ligado.') + ' Nada é comprado daqui.</div></div>';
    if (!itens.length) { alvo.innerHTML = topo + '<div class="rp-s"><div class="rp-vazio">Ainda não há itens cadastrados nesta loja. Mande a lista que ela entra aqui.</div></div>'; return; }
    var cs = estContagens(u), ult = cs[cs.length - 1], prox = proxContagem(ult.d), hoje = hojeISO(), vence = hoje >= prox;
    var an = {}; itens.forEach(function (it) { an[it.id] = estAnalise(it, cs); });
    var compra = itens.filter(function (it) { return an[it.id].motivo; });
    var secCompra = '<div class="rp-s"><div class="rp-sh"><h3>🛒 Comprar</h3><span class="rp-n">' + compra.length + '</span></div>' +
      '<div class="rp-sub">Pela última contagem (' + esc(dataBR(ult.d)) + '), separado por tipo de produto. O gasto por quinzena só aparece a partir da 2ª contagem.</div>' +
      '<div class="rp-lst">' + (compra.length ? compra.map(function (it, i) {
        var qq = an[it.id].q, un = qq === 1 ? it.un : ({ par: 'pares' }[it.un] || it.un + 's');
        return (i && compra[i - 1].g === it.g ? '' : '<div class="est-tipo">' + esc(it.g) + '</div>') + '<div class="rp-l est-l"><div class="rp-t"><div class="rp-nm">' + esc(it.nome) + '</div><div class="rp-d"><strong>' + esc(an[it.id].motivo) + '</strong></div></div><div class="est-q' + (qq <= 0 ? ' est-0' : '') + '">' + qq + ' ' + esc(un) + '</div></div>';
      }).join('') : '<div class="rp-vazio">Nada abaixo do mínimo.</div>') + '</div></div>';
    var grupos = [];
    itens.forEach(function (it) { if (grupos.indexOf(it.g) < 0) grupos.push(it.g); });
    var form = grupos.map(function (g) {
      return '<div class="est-tipo">' + esc(g) + '</div><div class="est-grid">' + itens.filter(function (it) { return it.g === g; }).map(function (it) {
        return '<label class="rp-f1"><span>' + esc(it.nome) + ' <small>(' + esc(it.un) + ', antes ' + (an[it.id].q === null ? '—' : an[it.id].q) + ')</small></span><input type="number" min="0" step="1" inputmode="numeric" data-est="' + esc(it.id) + '"></label>';
      }).join('') + '</div>';
    }).join('');
    var secForm = '<details class="rp-s"' + (vence ? ' open' : '') + '><summary class="rp-sh"><h3>✍️ Nova contagem' + (vence ? ' · está na hora' : '') + '</h3><span class="rp-n">' + esc(dataBR(prox)) + '</span></summary>' +
      '<div class="rp-sub">Próxima contagem: ' + esc(dataBR(prox)) + '. Conte o que está na prateleira e no armário. Item que não deu para contar, deixe em branco. Contar de novo no mesmo dia substitui a contagem do dia.</div>' +
      '<div style="padding:0 16px 14px">' + form + '<button type="button" class="rp-vista on" id="est-salvar" style="margin-top:12px">Salvar contagem de ' + esc(dataBR(hoje)) + '</button></div></details>';
    var cols = cs.slice(-6).reverse();
    var th = '<th style="text-align:left;padding:4px 6px">Item</th>' + cols.map(function (c) { return '<th style="padding:4px 6px">' + esc(dataBR(c.d).slice(0, 5)) + '</th>'; }).join('');
    var linhas = itens.map(function (it, i) {
      return (i && itens[i - 1].g === it.g ? '' : '<tr><td colspan="' + (cols.length + 1) + '" class="est-tipo" style="padding:10px 6px 4px">' + esc(it.g) + '</td></tr>') + '<tr><td style="padding:4px 6px">' + esc(it.nome) + '</td>' + cols.map(function (c) { var v = c.q[it.id]; return '<td style="padding:4px 6px;text-align:center' + (v != null && v <= it.min ? ';color:#b42318;font-weight:600' : '') + '">' + (v == null ? '—' : v) + '</td>'; }).join('') + '</tr>';
    }).join('');
    var quem = cols.map(function (c) { return esc(dataBR(c.d)) + ': ' + esc(c.por || 'NÃO VEJO'); }).join(' · ');
    var secHist = '<details class="rp-s"><summary class="rp-sh"><h3>📜 Histórico das contagens</h3><span class="rp-n">' + cs.length + '</span></summary>' +
      '<div class="rp-sub">Últimas 6, da mais nova para a mais antiga. Vermelho: no mínimo ou abaixo. Quem contou: ' + quem + '.</div>' +
      '<div style="overflow-x:auto;padding:0 16px 14px"><table style="border-collapse:collapse;font-size:13px;width:100%"><thead><tr>' + th + '</tr></thead><tbody>' + linhas + '</tbody></table></div></details>';
    alvo.innerHTML = topo + secCompra + secForm + secHist;
    var bt = alvo.querySelector('#est-salvar');
    if (bt) bt.addEventListener('click', function () {
      var q = {}, n = 0, ruim = false;
      alvo.querySelectorAll('[data-est]').forEach(function (inp) {
        var v = inp.value.trim(); if (v === '') return;
        var x = Number(v); if (!(x >= 0) || Math.floor(x) !== x) { ruim = true; return; }
        q[inp.getAttribute('data-est')] = x; n++;
      });
      if (ruim) { alert('Use só números inteiros, sem vírgula.'); return; }
      if (!n) { alert('Preencha pelo menos um item.'); return; }
      var por = c.nome || prompt('Seu nome, para o histórico:') || '';
      if (!por.trim()) return;
      envMarcar('est|' + u + '|' + hojeISO(), { t: new Date().toISOString(), n: JSON.stringify({ q: q }), tp: 'est', por: por.trim() });
      desenhar(); window.scrollTo(0, 0);
    });
  }

  // Cliques de registro/desfazer/copiar/"Ver todas": usados pela aba principal e pela de Vagas.
  function ligarAcoes(alvo, u) {
    var c = cfg(u);
    alvo.querySelectorAll('details.rp-mais').forEach(function (el) { el.addEventListener('toggle', function () { ABERTO[el.getAttribute('data-id')] = el.open; }); });
    function assinar() {
      if (!c.nome) {  // sem nome ninguem sabe quem fez; pede uma vez e guarda neste aparelho
        var nm = (window.prompt('Seu nome (fica salvo neste aparelho e assina o que você marcar):') || '').trim();
        if (!nm) return '';
        var sv = {}; try { sv = JSON.parse(ls('rp_cfg_' + u) || '{}'); } catch (e) {}
        sv.nome = nm; ls('rp_cfg_' + u, JSON.stringify(sv)); c.nome = nm;
      }
      return c.nome;
    }
    crmLigar(alvo, assinar);
    function registrar(el) {
      if (!assinar()) return;
      var rec = { t: new Date().toISOString(), n: el.getAttribute('data-en'), tp: el.getAttribute('data-tp'), por: c.nome };
      if (el.getAttribute('data-rs')) rec.rs = el.getAttribute('data-rs');
      envMarcar(el.getAttribute('data-ek'), rec); setTimeout(desenhar, 150);
    }
    alvo.querySelectorAll('.rp-ok').forEach(function (el) { el.addEventListener('click', function () { registrar(el); }); });
    alvo.querySelectorAll('.rp-cp[data-i]').forEach(function (el) { el.addEventListener('click', function () { copiar(MSGS[+el.getAttribute('data-i')], el); }); });
    alvo.querySelectorAll('.rp-und').forEach(function (el) { el.addEventListener('click', function (ev) { ev.preventDefault(); var k = el.getAttribute('data-ek'), r0 = envLer()[k] || {}; envMarcar(k, { t: new Date().toISOString(), n: r0.n || '', tp: r0.tp || '', x: 1 }); desenhar(); }); });
  }

  function desenhar() {
    var raiz = document.getElementById('tab-clientes');
    if (!raiz || !DADOS) return;
    var alvo = document.getElementById('recepcao-app');
    if (!alvo) { alvo = document.createElement('div'); alvo.id = 'recepcao-app'; raiz.insertBefore(alvo, raiz.firstChild); }
    if (VISTA === 'parc') { desenharParc(alvo); return; }
    if (VISTA === 'vagas') { desenharVagas(alvo); return; }
    if (VISTA === 'est') { desenharEstoque(alvo); return; }
    var u = unidade(), L = LOJAS[u], c = cfg(u), D = DADOS[u] || {}, a = (D.abas || {}).anual || {};
    var qEl = document.getElementById('rp-busca'), q = qEl ? qEl.value : '', qn = q.trim().toLowerCase();
    function pass(n) { return !qn || String(n).toLowerCase().indexOf(qn) >= 0; }
    MSGS = [];
    _envc = null;

    // pacotes
    var pacs = ((PACOTES && PACOTES[u]) || []).map(function (p) {
      return { cliente: p.cliente, pacote: p.pacote, itens: p.itens, telefone: p.telefone || '', total: p.itens.reduce(function (s, it) { return s + it.restante; }, 0) };
    }).filter(function (p) { return pass(p.cliente); });
    pacs.sort(function (x, y) { var px = x.total <= 1 ? 0 : (x.total === 2 ? 1 : 2), py = y.total <= 1 ? 0 : (y.total === 2 ? 1 : 2); return px - py || x.cliente.localeCompare(y.cliente, 'pt-BR'); });
    function linhaPacote(p, comMsg) {
      var itens = p.itens.map(function (it) { return '<strong>' + it.restante + '</strong> × ' + esc(bonito(it.servico)); }).join(' · ');
      var det = esc(bonito(p.pacote)) + ' — falta ' + itens + '' + fone(p.telefone);
      var cb = combos(u, p.pacote);
      var extra = (comMsg && cb.length) ? '<details class="rp-cb"><summary>Combos para oferecer hoje</summary><ul>' + cb.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul></details>' : '';
      var temAnual = pacs.some(function (o) { return o.cliente === p.cliente && /PLANO ANUAL/i.test(o.pacote); });
      var ac = comMsg && anualAberto() && !temAnual ? botoes('', 'anual', p.cliente, p.telefone, msgAnual1(p, p.total), '1ª mensagem') + botoes('', 'anual2', p.cliente, p.telefone, msgAnual2(u), '2ª: Plano Anual, se ela responder') : comMsg ? botoes(p.cliente + '|' + p.pacote, 'renovar', p.cliente, p.telefone, msgRenovar(u, c, p, p.total), 'Mensagem de renovação') : '';
      return linha(u, 'renovar', p.cliente, det, ac, extra, p.cliente + '|' + p.pacote);
    }
    var renovar = pacs.filter(function (p) { return p.total <= 2; }).map(function (p) { return linhaPacote(p, true); });
    var emUso = pacs.filter(function (p) { return p.total > 2; }).map(function (p) { return linhaPacote(p, false); });

    // aniversariantes (hoje até +3 dias)
    var aniv = ((D.aniv30 && D.aniv30.length ? D.aniv30 : a.aniversariantes) || []).filter(function (x) { return x.dias <= 30 && pass(x.cliente); }).map(function (x) {
      return linha(u, 'aniv', x.cliente, (x.dias === 0 ? '<strong>HOJE</strong>' : (x.dias === 1 ? 'amanhã' : 'em ' + x.dias + ' dias')) + ' · ' + esc(x.data_aniv) + (x.n_visitas != null ? ' · ' + x.n_visitas + ' visita(s)' : '') + fone(x.telefone), botoes('', 'aniv', x.cliente, x.telefone, msgAniv(u, c, x), 'Parabéns no WhatsApp'));
    });
    // resgate (+30 dias)
    var resg = ((D.resgate && D.resgate.length ? D.resgate : (a.churn_early || {}).top) || []).filter(function (x) { return x.dias_sem_vir >= 30 && pass(x.cliente); }).map(function (x) {
      return linha(u, 'resg', x.cliente, 'sem vir há <strong>' + x.dias_sem_vir + ' dias</strong> · ' + x.n_visitas + ' visita(s) · última em ' + dataBR(x.ultima_visita) + (x.ultimos_servicos && x.ultimos_servicos.length ? ' · fez: ' + esc(x.ultimos_servicos.slice(0, 2).join(', ')) : '') + '' + fone(x.telefone), botoes('', 'resg', x.cliente, x.telefone, msgResgate(u, c, x), 'Chamar de volta'));
    });
    // pós-venda (clientes de ontem)
    var pos = (D.ontem || []).filter(function (x) { return pass(x.cliente); }).map(function (x) {
      var b1 = botoes('', 'pos', x.cliente, x.telefone, msgPos1(u, c, x), '1ª mensagem');
      var b2 = c.google ? botoes('', 'pos2', x.cliente, x.telefone, msgPos2(u, c), '2ª: avaliação Google') : '<span class="rp-b rp-off" title="Cole o link em Meus dados e brindes">2ª: falta o link do Google desta loja (⚙️ Meus dados)</span>';
      return linha(u, 'pos', x.cliente, 'atendida ' + (x.dia ? (x.dia === ontemISO() ? 'ontem' : 'em ' + dataBR(x.dia).slice(0, 5)) : 'ontem') + fone(x.telefone) + ' · envie a 2ª só se a resposta da 1ª for positiva', b1 + b2);
    });

    // consulta de qualquer cliente da base (a partir de 3 letras)
    var consulta = [];
    if (qn.length >= 3) {
      consulta = (D.base || []).filter(function (x) { return x.n.toLowerCase().indexOf(qn) >= 0; }).slice(0, 15).map(function (x) {
        var pk = ((PACOTES && PACOTES[u]) || []).filter(function (p) { return p.cliente.split(/\s+/).join(' ').toLowerCase() === x.n.toLowerCase(); });
        var pt = pk.length ? pk.map(function (p) { return esc(bonito(p.pacote)) + ': ' + p.itens.map(function (it) { return '<strong>' + it.restante + '</strong> × ' + esc(bonito(it.servico)); }).join(', '); }).join(' | ') : 'sem pacote com saldo';
        var det = pt + (x.a ? ' · aniversário ' + esc(x.a) : '') + fone(x.t);
        return linha(u, 'consulta', x.n, det, botoes('', 'consulta', x.n, x.t, msgOi(u, x.n), 'Abrir WhatsApp'));
      });
    }
    // lista completa da base (ordem alfabetica), com saldo de pacote e aniversario
    var pmap = {};
    ((PACOTES && PACOTES[u]) || []).forEach(function (p) { var k = p.cliente.split(/\s+/).join(' ').toLowerCase(); (pmap[k] = pmap[k] || []).push(p); });
    var todos = (D.base || []).filter(function (x) { return pass(x.n); }).map(function (x) {
      var pk = pmap[x.n.toLowerCase()] || [];
      var pt = pk.length ? pk.map(function (p) { return esc(bonito(p.pacote)) + ': ' + p.itens.map(function (it) { return '<strong>' + it.restante + '</strong> × ' + esc(bonito(it.servico)); }).join(', '); }).join(' | ') : '';
      var det = [pt, x.a ? 'aniversário ' + esc(x.a) : ''].filter(Boolean).join(' · ') || '&nbsp;';
      return linha(u, 'consulta', x.n, det, botoes('', 'consulta', x.n, x.t, msgOi(u, x.n), 'WhatsApp'));
    });

    // Fast Retoque (so Escova): uma lista, uma linha por cliente, na ordem do que vence primeiro
    var R = D.retoque || {}, ret = [];
    if (u === 'escova') {
      var noPacote = {}, jaListada = {};
      (R.pacote || []).forEach(function (x) { noPacote[x.cliente] = 1; });
      var btPacote = function (x) { return botoes('', 'retpkg', x.cliente, x.telefone, msgRetoquePacote(u, c, x), 'Oferecer pacote'); };
      var chamar = function (tipo, situacao) {
        return function (x) {
          if (!pass(x.cliente)) return;
          jaListada[x.cliente] = 1;
          ret.push(linha(u, tipo, x.cliente, '<strong>' + situacao + '</strong> · último há ' + x.dias + ' dias · ' + x.n + ' retoque(s)' + (noPacote[x.cliente] ? ' · cabe pacote' : ''),
            botoes('', tipo, x.cliente, x.telefone, msgRetoque(u, c, x), 'Chamar para retoque') + (noPacote[x.cliente] ? btPacote(x) : '')));
        };
      };
      (R.lembrar || []).forEach(chamar('ret15', 'Hora de lembrar'));
      (R.atrasadas || []).forEach(chamar('retatr', 'Atrasada'));
      (R.pacote || []).forEach(function (x) {
        if (pass(x.cliente) && !jaListada[x.cliente]) ret.push(linha(u, 'retpkg', x.cliente, '<strong>Oferecer pacote</strong> · último há ' + x.dias + ' dias · ' + x.n + ' retoques avulsos', btPacote(x)));
      });
      (R.nunca || []).forEach(function (x) {
        if (pass(x.cliente)) ret.push(linha(u, 'retnunca', x.cliente, '<strong>Nunca fez</strong> · veio ' + x.dias_escova + ' vezes fazer escova · última há ' + x.dias + ' dias', '<span class="rp-b rp-off">oferecer na cadeira</span>',
          '<details class="rp-cb"><summary>O que falar</summary>"Notei que sua raiz já está pedindo um carinho! Aqui a gente resolve em 30 minutos, enquanto você toma um café. Como você já está na cadeira para a escova, podemos fazer agora?"</details>'));
      });
    }

    // historico de envios (60 dias), mais recentes primeiro
    var env = envLer(), hist = Object.keys(env).filter(function (k) { return k.indexOf(u + '|') === 0 && env[k].tp !== 'conv' && env[k].tp !== 'crm' && env[k].tp !== 'vaga' && !env[k].x && pass(env[k].n); }).map(function (k) { return { k: k, r: env[k] }; });
    hist.sort(function (x, y) { return new Date(y.r.t) - new Date(x.r.t); });
    var enviadas = hist.map(function (h) {
      return '<div class="rp-l"><div class="rp-t"><strong>' + esc(bonito(h.r.n)) + '</strong><div class="rp-d">' + esc(TIPOS[h.r.tp] || 'Mensagem') + ' · enviada em ' + quando(h.r.t) + '</div></div><div class="rp-a"><a href="#" class="rp-b rp-cp rp-und" data-ek="' + esc(h.k) + '">desfazer</a></div></div>';
    });

    var datadado = dataBR(D.gerado_em) + ' ' + String(D.gerado_em || '').slice(11, 16);
    var bt = document.getElementById('brand-title'), bs = document.getElementById('brand-sub');
    if (bt) bt.innerHTML = 'Atendimento <span style="color:var(--accent-ink)">Fast</span>';
    if (bs) bs.textContent = 'Recepção · ' + L.nome;
    var cab = vistas() + '<div class="rp-top"><h2>📋 Hoje na recepção · ' + L.nome + '</h2>' +
      '<div class="rp-meta">Dados dos clientes de ' + esc(datadado) + ' · pacotes: posição do Trinks em ' + (PACOTES ? dataBR(PACOTES.posicao) : '<strong>indisponível</strong>') + '</div>' +
      kpis(a, D.leads) +
      '<div class="rp-busca-w"><input id="rp-busca" type="search" placeholder="Cliente chegou? Digite o nome…" value="' + esc(q) + '"></div>' +
      '<details class="rp-cfg"><summary>⚙️ Meus dados e brindes (ficam só neste aparelho)</summary>' +
      inputCfg('nome', 'Seu nome (assina o pós-venda)', c.nome, 'ex.: Ana') +
      inputCfg('google', 'Link de avaliação do Google (já vem preenchido)', c.google, 'cole o link') +
      inputCfg('brRenUnhas', 'Brinde da renovação: pacote de unhas', c.brRenUnhas, 'vazio = sem brinde') +
      inputCfg('brRenCabelo', 'Brinde da renovação: pacote de escova/cabelo', c.brRenCabelo, 'vazio = sem brinde') +
      inputCfg('brRen', 'Brinde da renovação: outros pacotes', c.brRen, 'vazio = sem brinde') +
      inputCfg('brResg', 'Brinde do resgate (sumidas)', c.brResg, 'vazio = sem brinde') +
      inputCfg('brAniv2', 'Brinde de aniversário', c.brAniv2, 'vazio = sem brinde') +
      inputCfg('brAmiga2', u === 'escova' ? 'Extra se trouxer uma amiga (aniversário)' : 'Extra com acompanhante na sala dupla (aniversário)', c.brAmiga2, 'vazio = sem') +
      '</details></div>';

    var secoes = blocoConversas(u) +
      (qn.length >= 3 ? bloco('consulta', '🔎 Consulta de cliente', 'Qualquer cliente da base, mesmo sem pacote ou aniversário.', consulta, 'Ninguém com esse nome na base.') : '') +
      bloco('renovar', '🔴 Pacote acabando', anualAberto() ? 'Só até 31/12, às 15h. Mande a 1ª; quando ela responder, mande a 2ª na hora. Se ela já recebeu a oferta ou espera resposta, responda a conversa em vez de repetir.' : 'Faltam 1 ou 2 sessões. Quem tem 1 aparece primeiro: ofereça a renovação.', renovar, qn ? 'Nenhum encontrado.' : 'Nenhum no momento.') +
      bloco('aniv', '🎂 Aniversariantes (próximos 30 dias)', 'Mande o parabéns com o presente.', aniv, qn ? 'Nenhum encontrado.' : 'Ninguém faz aniversário nos próximos 30 dias.') +
      bloco('pos', '⭐ Pós-venda (atendidas nos últimos 3 dias)', 'Agradeça e peça a opinião. A 2ª mensagem (Google) só se responderem de forma positiva.', pos, qn ? 'Nenhum encontrado.' : 'Sem clientes de ontem nos dados.') +
      bloco('resg', '💛 Resgate (sumidas há mais de 30 dias)', 'Mensagem de saudade com o mimo de retorno.', resg, qn ? 'Nenhum encontrado.' : 'Nenhuma cliente em risco.') +
      (u === 'escova' ? bloco('retoque', '💇 Fast Retoque', 'Primeiro quem está na hora (voucher de hidratação até 25 dias), depois atrasadas, pacote (4 retoques + 2 hidratações) e quem nunca fez.', ret, qn ? 'Nenhum encontrado.' : 'Ninguém para chamar hoje.') : '') +
      bloco('env', '✅ Mensagens enviadas (60 dias)', (SYNC ? 'Compartilhado entre todos os aparelhos e as duas lojas.' : 'Clientes marcadas como enviadas neste aparelho, e quando. Vale só aqui.'), enviadas, 'Nenhuma mensagem registrada ainda.') +
      bloco('uso', '🎁 Outros pacotes em uso', 'Mais de 2 sessões restantes.', emUso, qn ? 'Nenhum encontrado.' : 'Nenhum.') +
      bloco('todos', '📇 Todas as clientes', 'A base inteira em ordem alfabética. Toque em "Ver todas" para abrir; a busca do topo também filtra aqui.', todos, 'Nenhuma cliente encontrada.', 0);

    alvo.innerHTML = cab + secoes;
    var b = document.getElementById('rp-busca');
    b.addEventListener('input', function () { var pos = b.selectionStart; desenhar(); var n = document.getElementById('rp-busca'); n.focus(); try { n.setSelectionRange(pos, pos); } catch (e) {} });
    ligarAcoes(alvo, u);
    modernizar(alvo);
    alvo.querySelectorAll('.rp-ck').forEach(function (el) { el.addEventListener('change', function () { ls('rp_feito_' + hojeISO() + '_' + el.getAttribute('data-k'), el.checked ? '1' : null); el.closest('.rp-l').classList.toggle('rp-f', el.checked); }); });
    alvo.querySelectorAll('[data-cfg]').forEach(function (el) { el.addEventListener('change', function () { var cc = cfg(u); cc[el.getAttribute('data-cfg')] = el.value.trim(); salvarCfg(u, cc); desenhar(); }); });
  }

  // ---------- visual: tira emoji da interface, monta o resumo do topo e encolhe bloco vazio ----------
  function modernizar(alvo) {
    var emoji = /[\p{Extended_Pictographic}️‍]+\s*/gu;
    alvo.querySelectorAll('h2, h3, summary, button, a.rp-b').forEach(function (el) {
      el.childNodes.forEach(function (n) { if (n.nodeType === 3) n.nodeValue = n.nodeValue.replace(emoji, ''); });
    });
    var blocos = [].filter.call(alvo.querySelectorAll('.rp-s'), function (s) { return s.querySelector('.rp-sh h3') && s.querySelector('.rp-n'); });
    blocos.forEach(function (s) { if (s.querySelector('.rp-n').textContent.trim() === '0' && !s.querySelector('.rp-l, details')) s.classList.add('rp-zero'); });
    if (blocos.length < 3) return;
    var nav = document.createElement('nav'); nav.className = 'rp-resumo'; nav.setAttribute('aria-label', 'Resumo do dia');
    blocos.forEach(function (s) {
      var n = s.querySelector('.rp-n').textContent.trim(); if (n === '0') return;
      var b = document.createElement('button'); b.type = 'button';
      b.className = 'rp-res ' + [].filter.call(s.classList, function (c) { return c.indexOf('rp-t-') === 0; }).join(' ');
      b.innerHTML = '<b>' + esc(n) + '</b><span>' + esc(s.querySelector('.rp-sh h3').textContent.replace(/\s*\(.*\)$/, '')) + '</span>';
      b.addEventListener('click', function () { s.scrollIntoView({ behavior: 'smooth', block: 'start' }); });
      nav.appendChild(b);
    });
    if (nav.childNodes.length > 1) blocos[0].parentNode.insertBefore(nav, blocos[0]);
  }

  var css = document.createElement('style');
  css.textContent = `
#tab-clientes > :not(#recepcao-app){display:none!important}
#recepcao-app{font-size:15px;--rad:16px;--sombra:0 1px 2px rgba(16,24,40,.06),0 4px 14px rgba(16,24,40,.06);max-width:1100px;margin:0 auto}
.rp-top{margin-bottom:6px}
.rp-top h2{margin:0;font-size:24px;font-weight:800;letter-spacing:-.02em;line-height:1.15}
.rp-meta{display:inline-block;margin:8px 0 14px;padding:5px 12px;border-radius:999px;background:var(--surface-2);color:var(--ink-3);font-size:12px}
/* busca fixa */
.rp-busca-w{position:sticky;top:0;z-index:20;margin:0 -4px 16px;padding:8px 4px;background:linear-gradient(var(--bg) 70%,transparent)}
#rp-busca{width:100%;box-sizing:border-box;padding:14px 18px 14px 46px;font-size:16px;border:1px solid var(--border);border-radius:999px;background:var(--surface) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23999' stroke-width='2.2' stroke-linecap='round'%3E%3Ccircle cx='11' cy='11' r='7'/%3E%3Cpath d='M21 21l-4.3-4.3'/%3E%3C/svg%3E") no-repeat 16px center;color:var(--ink);box-shadow:var(--sombra);outline:none;transition:border-color .15s,box-shadow .15s}
#rp-busca:focus{border-color:var(--accent-ink);box-shadow:0 0 0 4px color-mix(in srgb,var(--accent-ink) 18%,transparent)}
/* KPIs */
.rp-kg{margin:0 0 18px}
.rp-kg h3{margin:0 0 8px;font-size:11.5px;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--ink-3)}
.rp-kw{display:grid;grid-template-columns:repeat(auto-fill,minmax(158px,1fr));gap:10px}
.rp-k{position:relative;background:var(--surface);border:1px solid var(--border);border-radius:var(--rad);padding:14px 14px 13px;box-shadow:var(--sombra);overflow:hidden;--kc:var(--ink-3)}
.rp-k::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--kc);opacity:.85}
.rp-k-ok{--kc:#1e9e4a}.rp-k-at{--kc:#e0a100}.rp-k-ruim{--kc:#d64545}
.rp-ki{display:flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:10px;font-size:16px;background:color-mix(in srgb,var(--kc) 14%,var(--surface-2));margin-bottom:8px}
.rp-kv{font-size:28px;font-weight:800;line-height:1;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.rp-kr{font-size:13px;font-weight:700;margin-top:6px}
.rp-kd{font-size:11.5px;color:var(--ink-3);margin-top:2px;line-height:1.3}
.rp-bar{height:6px;border-radius:999px;background:var(--surface-2);margin-top:9px;overflow:hidden}
.rp-bar i{display:block;height:100%;border-radius:999px;background:var(--kc);opacity:.9}
.rp-kg-hero .rp-k{background:linear-gradient(135deg,color-mix(in srgb,var(--accent-ink) 10%,var(--surface)),var(--surface));--kc:var(--accent-ink)}
/* configuracoes */
.rp-cfg{background:var(--surface);border:1px dashed var(--border);border-radius:var(--rad);padding:10px 14px;margin:0 0 18px}
.rp-cfg summary{cursor:pointer;font-weight:600;color:var(--ink-2);font-size:14px}
.rp-f1{display:block;margin-top:10px}.rp-f1 span{display:block;font-size:12.5px;color:var(--ink-3);margin-bottom:4px}
.rp-f1 input{width:100%;box-sizing:border-box;padding:10px 12px;font-size:15px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)}
/* blocos de contato */
.rp-s{--tc:#6b7280;background:var(--surface);border:1px solid var(--border);border-radius:var(--rad);margin:0 0 16px;box-shadow:var(--sombra);overflow:hidden}
.rp-t-renovar{--tc:#e5484d}.rp-t-aniv{--tc:#e93d82}.rp-t-pos{--tc:#7c5cfa}.rp-t-resg{--tc:#f76808}
.rp-t-retoque{--tc:#8e4ec6}.rp-t-consulta{--tc:#0090ff}.rp-t-env{--tc:#30a46c}.rp-t-conversas{--tc:#128c7e}
.rp-sh{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:14px 16px 4px;border-top:4px solid var(--tc);background:linear-gradient(color-mix(in srgb,var(--tc) 9%,var(--surface)),var(--surface))}
.rp-sh h3{margin:0;font-size:16.5px;font-weight:800;letter-spacing:-.01em}
.rp-n{min-width:28px;text-align:center;padding:3px 10px;border-radius:999px;background:var(--tc);color:#fff;font-size:12.5px;font-weight:800}
.rp-sub{color:var(--ink-3);font-size:12.8px;line-height:1.4;padding:0 16px 10px}
.rp-lst{padding:0 6px 6px}
.rp-vazio{color:var(--ink-3);padding:14px 12px 16px;font-size:14px}
/* linha de cliente */
.rp-l.est-l{grid-template-columns:1fr auto}
.est-q{font-weight:700;font-size:13px;white-space:nowrap;padding:4px 10px;border-radius:999px;background:color-mix(in srgb,#f5a524 18%,transparent);color:var(--ink)}
.est-q.est-0{background:color-mix(in srgb,#e5484d 20%,transparent)}
.est-tipo{font-weight:700;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-3);margin:14px 0 2px;padding:0 10px}
.est-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:0 14px}
.rp-l{display:grid;grid-template-columns:44px 1fr auto;gap:12px;align-items:center;padding:11px 10px;border-radius:12px;transition:background .12s}
.rp-l+.rp-l{border-top:1px solid color-mix(in srgb,var(--border) 70%,transparent)}
.rp-l:hover{background:var(--surface-2)}
.rp-av{width:44px;height:44px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:15px;background:hsl(var(--h) 65% 55% / .2);color:var(--ink);letter-spacing:.02em}
.rp-t{min-width:0}
.rp-nm{font-weight:700;font-size:15.5px;line-height:1.25;overflow:hidden;text-overflow:ellipsis}
.rp-d{color:var(--ink-2);font-size:13px;line-height:1.4;margin-top:2px}.rp-d strong{color:var(--ink)}
.rp-a{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;align-items:center}
.rp-b{display:inline-flex;align-items:center;gap:6px;padding:9px 15px;border-radius:999px;font-size:13.5px;font-weight:700;text-decoration:none;border:1px solid transparent;cursor:pointer;white-space:nowrap;line-height:1.1;transition:transform .08s,filter .12s}
.rp-b:active{transform:scale(.97)}
.rp-wa{background:#1fa855;color:#fff;box-shadow:0 2px 8px rgba(31,168,85,.3)}.rp-wa:hover{filter:brightness(1.06)}
.rp-ok,.rp-ok-crm{background:transparent;color:var(--ink-2);border-color:var(--border)}.rp-ok:hover,.rp-ok-crm:hover{background:var(--surface-2)}
.rp-off{background:var(--surface-2);color:var(--ink-3);cursor:default;font-weight:600;white-space:normal}
.rp-env{flex-basis:100%;white-space:normal;line-height:1.35;text-align:right;font-size:12px;font-weight:700;color:#1e8a45;background:color-mix(in srgb,#1e8a45 12%,transparent);padding:4px 10px;border-radius:999px;align-self:center}
.rp-env a{color:var(--ink-3);font-weight:500}
.rp-l:has(.rp-env){opacity:.72}
.rp-l.rp-sav{grid-template-columns:1fr auto}
.pc-todos>summary{cursor:pointer;list-style:none}.pc-todos>summary::-webkit-details-marker{display:none}
.rp-idade{display:inline-block;margin-left:6px;padding:1px 8px;border-radius:999px;background:var(--surface-2);font-size:12px;font-weight:700;color:var(--ink-2)}.rp-idade-v{background:#fde2e1;color:#b42318}
.rp-sf{color:#b7791f}
.rp-cb{margin:6px 0 0;font-size:13px}.rp-cb summary{cursor:pointer;color:var(--accent-ink);font-weight:700}.rp-cb ul{margin:6px 0;padding-left:18px;color:var(--ink-2)}
/* ver todas */
.rp-mais{margin:4px 6px 8px}
.rp-mais summary{cursor:pointer;list-style:none;text-align:center;padding:10px;border-radius:12px;background:var(--surface-2);color:var(--ink-2);font-weight:700;font-size:13.5px}
.rp-mais summary::-webkit-details-marker{display:none}.rp-mais summary:hover{background:color-mix(in srgb,var(--tc) 12%,var(--surface-2))}
.rp-mais[open] summary{margin-bottom:6px}
.rp-mais[open] summary::after{content:" · recolher"}
@media(max-width:640px){
 #recepcao-app{font-size:14.5px}.rp-top h2{font-size:21px}
 .rp-kw{grid-template-columns:repeat(2,1fr)}.rp-kv{font-size:25px}
 .rp-l{grid-template-columns:40px 1fr;row-gap:8px}.rp-av{width:40px;height:40px;font-size:14px}
 .rp-a{grid-column:1 / -1;justify-content:flex-start;padding-left:52px}.rp-env{text-align:left}
 .rp-b{padding:10px 16px}
 .rp-l.rp-sav{grid-template-columns:1fr}.rp-sav .rp-a{padding-left:0}
}
`;
  css.textContent += `
.rp-vistas{display:flex;gap:6px;margin:0 0 14px;padding:4px;border-radius:999px;background:var(--surface-2);width:fit-content;max-width:100%;flex-wrap:wrap}
.rp-vista{border:0;background:transparent;color:var(--ink-2);padding:9px 16px;border-radius:999px;font-size:14px;font-weight:700;cursor:pointer;font-family:inherit}
.rp-vista.on{background:var(--surface);color:var(--ink);box-shadow:var(--sombra)}
.pc-filtros{display:grid;grid-template-columns:2fr 1fr 1fr auto;gap:8px;margin:14px 0 4px;align-items:center}
.pc-filtros input[type=search],.pc-filtros select{width:100%;box-sizing:border-box;padding:11px 12px;font-size:15px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink);font-family:inherit}
.pc-chk{font-size:13.5px;color:var(--ink-2);white-space:nowrap}
.pc-et{display:inline-block;margin-left:6px;padding:2px 9px;border-radius:999px;font-size:11.5px;font-weight:700;background:var(--surface-2);color:var(--ink-2);vertical-align:middle}
.pc-et-2,.pc-et-3,.pc-et-4{background:#F5E27A;color:#3a3000}.pc-et-5{background:#bfe8cc;color:#0f4a25}.pc-et-6,.pc-et-7{background:var(--surface-2);color:var(--ink-3)}
.pc-atr{color:#b3261e}.pc-atr-l{background:color-mix(in srgb,#b3261e 7%,transparent)}.pc-nota{font-style:italic}
.pc-ed{margin-top:8px}.pc-ed summary{cursor:pointer;color:var(--accent-ink);font-weight:700;font-size:13px}
.pc-form{display:grid;gap:2px;margin-top:8px;max-width:520px}.pc-form select,.pc-form input{width:100%;box-sizing:border-box;padding:10px 12px;font-size:15px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink);font-family:inherit}
.pc-reg{margin-top:10px;padding:10px 12px;border:1px dashed var(--border);border-radius:12px}
@media(max-width:640px){.pc-filtros{grid-template-columns:1fr}.pc-l .rp-a{padding-left:52px}}
`;
  // visual novo (29/12): sobrepoe o anterior
  css.textContent += `
#recepcao-app{max-width:1040px;--rad:20px;--sombra:0 1px 2px rgba(10,10,12,.05),0 10px 30px -18px rgba(10,10,12,.25)}
#recepcao-app .rp-vistas{width:100%;box-sizing:border-box;display:grid;grid-template-columns:repeat(4,1fr);background:#0a0a0c;border:1px solid var(--border);border-radius:16px;padding:5px;gap:4px}
#recepcao-app .rp-vista{color:#c8c8d0;border-radius:12px;padding:12px 4px}
#recepcao-app .rp-vista.on{background:var(--accent);color:#0a0a0c;box-shadow:none}
.rp-top h2{font-size:30px;font-weight:900;letter-spacing:-.035em}
.rp-meta{background:none;padding:0;margin:4px 0 14px}
#rp-busca{border-radius:16px;border-color:transparent}
.rp-cfg{border:0;background:transparent;padding:0 4px}
.rp-resumo{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:0 0 22px}
.rp-res{--tc:#6b7280;text-align:left;border:0;border-radius:16px;padding:14px;cursor:pointer;font-family:inherit;color:var(--ink);background:var(--surface);box-shadow:var(--sombra);transition:transform .12s}
.rp-res:hover{transform:translateY(-2px)}
.rp-res b{display:block;font-size:32px;font-weight:900;line-height:1;letter-spacing:-.03em;color:var(--tc)}
.rp-res span{display:block;margin-top:6px;font-size:12.5px;font-weight:700;line-height:1.25;color:var(--ink-2)}
.rp-s{border:0;margin-bottom:20px;scroll-margin-top:76px}
.rp-sh{border-top:0;background:none;padding:18px 20px 4px;justify-content:flex-start}
.rp-sh::before{content:"";width:10px;height:10px;border-radius:3px;background:var(--tc);flex:none}
.rp-sh h3{font-size:18px;flex:1}
.rp-n{background:color-mix(in srgb,var(--tc) 14%,transparent);color:var(--ink)}
.rp-sub{padding:0 20px 12px}
.rp-lst{padding:0 10px 10px}
.rp-zero{box-shadow:none;background:transparent;border:1px solid var(--border);border-radius:14px;margin-bottom:8px}
.rp-zero .rp-sub,.rp-zero .rp-lst,.rp-zero .rp-vazio{display:none}
.rp-zero .rp-sh{padding:12px 16px}.rp-zero .rp-sh h3{font-size:14px;color:var(--ink-3);font-weight:700}
.rp-b{border-radius:12px}
.rp-mais summary{background:none;border:1px solid var(--border)}
#recepcao-app .rp-t-conversas .rp-lst{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:12px;align-items:start}
#recepcao-app .rp-l.rp-crm{--ec:#8e8e99;display:flex;flex-direction:column;align-items:stretch;gap:10px;padding:16px;border:1px solid var(--border);border-left:5px solid var(--ec);border-radius:16px;background:var(--surface)}
#recepcao-app .rp-crm.rp-e0{--ec:#e5484d}#recepcao-app .rp-crm.rp-e1{--ec:#f5a524}#recepcao-app .rp-crm.rp-e2{--ec:#0090ff}#recepcao-app .rp-crm.rp-e3{--ec:#30a46c}
#recepcao-app .rp-l.rp-crm.pc-atr-l{border-color:#e5484d;background:color-mix(in srgb,#e5484d 6%,var(--surface))}
.rp-crm .rp-nm{font-size:18px}
#recepcao-app .rp-crm .rp-a{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;padding:0}
.rp-crm .rp-a .rp-b{justify-content:center;padding:11px 6px}
.rp-crm .rp-cp{grid-column:1 / -1;background:var(--ink);color:var(--surface)}
#recepcao-app .rp-t-conversas .rp-vazio{grid-column:1 / -1}
/* ja enviada, ou tela estreita: botoes descem para baixo do nome, senao o texto e esmagado */
@media(min-width:641px){#recepcao-app .rp-l:has(.rp-env) .rp-a{grid-column:2 / -1;justify-content:flex-start}#recepcao-app .rp-l:has(.rp-env) .rp-env{text-align:left}#recepcao-app .rp-l:has(>.rp-t:first-child):has(.rp-env) .rp-a{grid-column:1 / -1}}
@media(min-width:641px) and (max-width:900px){#recepcao-app .rp-l:has(>.rp-av) .rp-a{grid-column:2 / -1;justify-content:flex-start}}
/* linha sem bolinha (enviadas, vagas, estoque): o texto ocupa a largura toda */
#recepcao-app .rp-l:has(>.rp-t:first-child){grid-template-columns:1fr auto}
#recepcao-app a.rp-und{color:var(--ink-2);border:1px solid var(--border);background:transparent}
#recepcao-app .rp-env a.rp-und{border:0}
@media(max-width:640px){
 #recepcao-app .rp-l:has(>.rp-t:first-child){grid-template-columns:1fr}#recepcao-app .rp-l:has(>.rp-t:first-child) .rp-a{padding-left:0}
 #recepcao-app .rp-vista{font-size:12.5px}.rp-top h2{font-size:23px}
 .rp-resumo{grid-template-columns:repeat(2,1fr)}
 #recepcao-app .rp-t-conversas .rp-lst{grid-template-columns:1fr}
}
`;
  document.head.appendChild(css);

  document.addEventListener('recepcao-dados', function (ev) { DADOS = ev.detail; syncIniciar(DADOS && DADOS.sync); desenhar(); });
  document.addEventListener('recepcao-pacotes', function (ev) { PACOTES = ev.detail; desenhar(); });
  document.addEventListener('recepcao-conversas', function () { desenhar(); });
  document.addEventListener('recepcao-vagas', function () { if (VISTA === 'vagas') desenhar(); });
  document.addEventListener('click', function (ev) {
    if (ev.target.closest && ev.target.closest('.unid-btn')) setTimeout(desenhar, 80);
    var vb = ev.target.closest && ev.target.closest('.rp-vista');
    if (vb) { VISTA = { parc: 'parc', vagas: 'vagas', est: 'est' }[vb.getAttribute('data-v')] || 'cli'; desenhar(); window.scrollTo(0, 0); }
  });
})();
