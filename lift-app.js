
(function(){
// Eventos e precos (Rodrigo, 21/12/2026). Todo zero = cortesia: so aceita Gratis. Evento novo: acrescente aqui.
var EVENTOS=[{nome:"Lift",precos:{"Quick Massage":50,"Escova":70}},{nome:"TBF",precos:{"Quick Massage":0,"Escova":0}}];
var EVT='';try{EVT=localStorage.getItem('evt_sel')||''}catch(e){}
function evento(){return EVENTOS.filter(function(x){return x.nome===EVT})[0]}
function cortesiaDe(x){return !Object.keys(x.precos).some(function(k){return x.precos[k]>0})}
function cortesia(){var e=evento();return !!e&&cortesiaDe(e)}
var PRECO={};
var S={vinculo:"",servico:"",pagamento:""};
var $=function(i){return document.getElementById(i)};
var dbRef=null,uid="";
function diaSP(){return new Intl.DateTimeFormat('en-CA',{timeZone:'America/Sao_Paulo'}).format(new Date())}
function valor(){if(!S.servico||!S.pagamento)return 0;return S.pagamento==="Gratis"?0:(PRECO[S.servico]||0)}
function brl(n){return "R$ "+n.toLocaleString('pt-BR',{minimumFractionDigits:0})}
var DA_LOJA={"Escova":"Escova","Spa":"Quick Massage"};
function meuServico(){var p=PROF.filter(function(x){return x.nome===ATE})[0];return p?(DA_LOJA[p.unidade]||''):''}
function porLoja(){var m=meuServico();FILTRO=m||'todos';S.servico=m;$('chips').style.display=m?'none':'';
  document.querySelectorAll('[data-k="servico"] button').forEach(function(b){b.style.display=!m||b.getAttribute('data-v')===m?'':'none'});
  $('chips').querySelectorAll('button').forEach(function(c){c.classList.toggle('on',c.getAttribute('data-f')===FILTRO)});
  pintar();desenharFila()}
function pintar(){
  var ev=evento();PRECO=ev?ev.precos:{};
  if(cortesia())S.pagamento="Gratis";
  document.querySelectorAll('[data-k="pagamento"] button').forEach(function(b){b.style.display=cortesia()&&b.getAttribute('data-v')!=="Gratis"?'none':''});
  $('pQuick').textContent='10 min · '+(!ev?'escolha o evento':PRECO["Quick Massage"]?brl(PRECO["Quick Massage"]):'cortesia');
  $('pEscova').textContent=!ev?'escolha o evento':PRECO["Escova"]?brl(PRECO["Escova"]):'cortesia';
  document.querySelectorAll('.seg').forEach(function(g){var k=g.getAttribute('data-k');g.querySelectorAll('button').forEach(function(b){b.classList.toggle('on',S[k]===b.getAttribute('data-v'))})});
  $('valor').textContent=brl(valor());
  $('pagadorBox').style.display=S.pagamento==="Pix"?"block":"none";
}
document.querySelectorAll('.seg button').forEach(function(b){b.addEventListener('click',function(){var k=b.parentNode.getAttribute('data-k');S[k]=b.getAttribute('data-v');pintar()})});
function contar(){var n=0;try{var o=JSON.parse(localStorage.getItem('lift_cont')||'{}');n=(o.dia===diaSP())?o.n:0}catch(e){}return n}
function somar(){try{var n=contar()+1;localStorage.setItem('lift_cont',JSON.stringify({dia:diaSP(),n:n}))}catch(e){}showCont()}
function showCont(){var n=contar();$('cont').textContent=n?("Salvos neste aparelho hoje: "+n):""}
function msg(t,c){var m=$('msg');m.textContent=t;m.className='msg '+(c||'')}
$('zap').addEventListener('input',function(e){var d=e.target.value.replace(/\D/g,'').slice(0,11);var s=d;if(d.length>2)s='('+d.slice(0,2)+') '+d.slice(2,d.length>10?7:6)+(d.length>(d.length>10?7:6)?'-'+d.slice(d.length>10?7:6):'');e.target.value=s});
function tempo(p){return Promise.race([p,new Promise(function(_,r){setTimeout(function(){r(new Error('tempo'))},15000)})])}
$('salvar').addEventListener('click',async function(){
  var nome=$('nome').value.trim(),zap=$('zap').value.replace(/\D/g,'');
  if(nome.length<3)return msg('Falta o nome.','er');
  if(zap.length!==11||zap.charAt(2)!=='9')return msg('WhatsApp incompleto: faltam números. Celular tem 11 (DDD + 9 + número). Hoje digitou '+zap.length+'.','er');
  if(!S.vinculo)return msg('Escolha quem é: cliente ou equipe do local.','er');
  if(!S.servico)return msg('Escolha o serviço.','er');
  if(!evento()){$('evt').focus();window.scrollTo({top:0,behavior:'smooth'});return msg('Escolha o evento no topo da página.','er')}
  if(!S.pagamento)return msg('Escolha a forma de pagamento.','er');
  if(!ATE){$('ate').focus();$('ate').style.borderColor='#b3261e';window.scrollTo({top:0,behavior:'smooth'});return msg(PROF.length?'Escolha a profissional no topo da página. Sem isso a comissão não fecha.':'Nenhuma profissional cadastrada ainda. Avise o Rodrigo.','er')}
  if(!$('aceite').checked)return msg('Confirme o aceite de contato.','er');
  if(!dbRef)return msg('Sem conexão com o registro. Entre de novo na página.','er');
  if(!uid)return msg('Não identifiquei a sua conta. Entre de novo na página.','er');
  var btn=$('salvar');btn.disabled=true;msg('Salvando...');
  var agora=new Date();
  var id='a'+agora.getTime().toString(36)+Math.random().toString(36).slice(2,7);
  var dados={evento:EVT,nome:nome,whatsapp:zap,vinculo:S.vinculo,servico:S.servico,pagamento:S.pagamento,valor:valor(),
    pagador:S.pagamento==="Pix"?$('pagador').value.trim():"",profissional:ATE,aceite:true,
    criadoEm:agora.toISOString(),dia:diaSP(),uid:uid};
  try{
    await tempo(dbRef.doc('atendimentos/'+uid+'/itens/'+id).set(dados));
    await tempo(dbRef.doc('atendimentos/'+uid).set({ultimo:dados.criadoEm}));
    indexar(dados);nomesLista();dica(null);
    var pn=nome.split(/\s+/);var curto=pn[0]+(pn.length>1?' '+pn[pn.length-1].charAt(0)+'.':'');
    var aguardando=FILA.filter(function(x){return x.status==='aguardando'&&x.servico===S.servico}).length+1;
    await tempo(dbRef.doc('fila/'+id).set({evento:EVT,nome:curto,servico:S.servico,vinculo:S.vinculo,pagamento:S.pagamento,status:'aguardando',profissional:ATE,criadoEm:dados.criadoEm,dia:dados.dia}));
    var svc0=S.servico;msg('Salvo: '+nome+' · '+svc0+' · '+brl(valor())+'. Entrou na fila, posição '+aguardando+'.','ok');
    somar();
    $('nome').value='';$('zap').value='';$('pagador').value='';$('aceite').checked=false;S.vinculo='';S.servico=meuServico();pintar();
    window.scrollTo({top:0,behavior:'smooth'});
    setTimeout(function(){aba('fila')},900);
  }catch(e){msg(e&&e.message==='tempo'?'Sem resposta. Pode estar sem sinal. Confira na aba Fila se entrou, antes de tentar de novo, para não duplicar.':'Não salvou. Tente de novo; se repetir, avise o Rodrigo.','er')}
  btn.disabled=false;
});
// Fechamento (só aparece se a leitura for permitida)
var ULT=[];
function esc(s){var d=document.createElement('div');d.textContent=s==null?'':String(s);return d.innerHTML.replace(/"/g,'&quot;').replace(/'/g,'&#39;')}
var DIA_SEL='';
function nomeDia(d){try{return new Date(d+'T12:00:00Z').toLocaleDateString('pt-BR',{weekday:'short',day:'2-digit',month:'2-digit',timeZone:'UTC'})}catch(e){return d}}
async function carregar(dia){
  try{
    var us=await dbRef.collection('atendimentos').get();
    var T=[];
    for(var i=0;i<us.docs.length;i++){var s2=await dbRef.collection('atendimentos/'+us.docs[i].id+'/itens').get();s2.docs.forEach(function(d){var x=Object.assign({},d.data());x.id=d.id;T.push(x)})}
    var cont={};T.forEach(function(x){if(x.dia)cont[x.dia]=(cont[x.dia]||0)+1});
    var dias=Object.keys(cont).sort().reverse();
    if(!dia||!cont[dia])dia=dias[0]||diaSP();DIA_SEL=dia;
    $('dias').innerHTML=dias.length?dias.map(function(d){return '<button data-d="'+esc(d)+'"'+(d===dia?' class="on"':'')+'>'+esc(nomeDia(d))+'<b>'+cont[d]+'</b></button>'}).join(''):'<div class="vazio">Nenhum atendimento ainda.</div>';
    $('dias').querySelectorAll('[data-d]').forEach(function(b){b.addEventListener('click',function(){carregar(b.getAttribute('data-d'))})});
    var L=T.filter(function(x){return x.dia===dia});
    L.sort(function(a,b){return a.criadoEm<b.criadoEm?-1:1});
    var fs=await dbRef.collection('fila').where('dia','==',dia).get();var FM={};fs.docs.forEach(function(d){FM[d.id]=Object.assign({},d.data())});
    L.forEach(function(x){var f=FM[x.id]||{};x.status=f.status||'';x.atendidoPor=f.atendidoPor||'';x.profissional=f.atendidoPor||x.profissional||''});
    ULT=L;
    var tot=0,porF={Gratis:0,Pix:0,Dinheiro:0};L.forEach(function(x){tot+=x.valor||0;porF[x.pagamento]=(porF[x.pagamento]||0)+(x.valor||0)});
    $('res').innerHTML='<div><b>'+L.length+'</b><span>atendimentos</span></div><div><b>'+brl(porF.Pix||0)+'</b><span>no Pix</span></div><div><b>'+brl(porF.Dinheiro||0)+'</b><span>em dinheiro</span></div>';
    var h='<table><tr><th>Hora</th><th>Cliente</th><th>Serviço</th><th>Pago</th></tr>';
    L.forEach(function(x){var hr=new Date(x.criadoEm).toLocaleTimeString('pt-BR',{timeZone:'America/Sao_Paulo',hour:'2-digit',minute:'2-digit'});
      h+='<tr><td>'+esc(hr)+'</td><td>'+esc(x.nome)+(x.whatsapp?'<br>'+esc(x.whatsapp.replace(/^(\d{2})(\d{5})(\d{4})$/,'($1) $2-$3')):'')+'<br><span style="color:#5b6264">'+(x.evento?esc(x.evento)+' · ':'')+esc(x.vinculo)+' · '+esc(x.status==='atendido'?('atendido por '+x.profissional):(x.status==='ausente'?'não veio':'aguardando'))+'</span></td><td>'+esc(x.servico)+'</td><td>'+esc(x.pagamento)+(x.pagamento==='Gratis'?'':'<br>'+brl(x.valor||0))+(x.pagador?'<br><span style="color:#5b6264">por '+esc(x.pagador)+'</span>':'')+'</td></tr>'});
    $('lista').innerHTML=L.length?h+'</table>':'<div class="nota">Nenhum atendimento nesta data.</div>';
  }catch(e){$('dias').innerHTML='<div class="vazio">Não consegui carregar. Toque em 3 · Lista de novo.</div>'}
}
$('copiar').addEventListener('click',async function(){
  var t=ULT.map(function(x){var hr=new Date(x.criadoEm).toLocaleTimeString('pt-BR',{timeZone:'America/Sao_Paulo',hour:'2-digit',minute:'2-digit'});
    return [x.dia,hr,x.evento||'',x.nome,x.whatsapp,x.vinculo,x.servico,x.pagamento,x.valor,x.pagador||'',x.profissional,x.status||''].join('\t')}).join('\n');
  try{await navigator.clipboard.writeText(t);$('copiar').textContent='Copiado'}catch(e){$('copiar').textContent='Não copiou'}
  setTimeout(function(){$('copiar').textContent='Copiar lista'},1800)});
var FILA=[],FILTRO='todos';
var ATE='';try{ATE=localStorage.getItem('lift_ate')||''}catch(e){}
var PROF=[];
function rot(p){if(p.apelido&&p.apelido.length>1)return p.apelido;var a=p.nome.split(' ');return a.length>1?a[0]+' '+a[a.length-1]:p.nome}
function montarProf(){var s=$('ate');
  s.innerHTML='<option value="">'+(PROF.length?'Escolha o seu nome':'Nenhuma profissional cadastrada')+'</option>'+PROF.map(function(p){return '<option value="'+esc(p.nome)+'">'+esc(rot(p))+(p.unidade?' ('+esc(p.unidade)+')':'')+'</option>'}).join('');
  if(PROF.some(function(p){return p.nome===ATE}))s.value=ATE;else{ATE='';s.value=''}
  porLoja();
  $('admLista').innerHTML=PROF.map(function(p,i){return '<div class="it2"><span>'+esc(p.nome)+'</span><button data-r="'+i+'">Remover</button></div>'}).join('');
  $('admLista').querySelectorAll('[data-r]').forEach(function(b){b.addEventListener('click',function(){var L=PROF.slice();L.splice(+b.getAttribute('data-r'),1);gravarProf(L)})})}
$('ate').addEventListener('change',function(){ATE=$('ate').value;$('ate').style.borderColor='';try{localStorage.setItem('lift_ate',ATE)}catch(e){}porLoja()});
async function gravarProf(L){try{await dbRef.doc('config/profissionais').set({lista:L});$('admMsg').textContent='Lista salva.'}catch(e){$('admMsg').textContent='Não salvou: só o dono da página pode cadastrar profissionais.'}}
$('admAbrir').addEventListener('click',function(){var b=$('admBox');b.style.display=b.style.display==='none'?'block':'none'});
$('admAdd').addEventListener('click',function(){var n=$('admNome').value.trim().replace(/\s+/g,' ');if(n.length<3)return;if(PROF.some(function(p){return p.nome===n})){$('admNome').value='';return}gravarProf(PROF.concat([{nome:n,apelido:'',unidade:''}]));$('admNome').value=''});
function aba(q){var f=q==='fila',l=q==='lista';$('vCad').style.display=f||l?'none':'block';$('vFila').style.display=f?'block':'none';$('vLista').style.display=l?'block':'none';$('tCad').classList.toggle('on',!f&&!l);$('tFila').classList.toggle('on',f);$('tLista').classList.toggle('on',l);if(f)desenharFila();if(l)carregar(DIA_SEL)}
$('tCad').addEventListener('click',function(){aba('cad')});$('tFila').addEventListener('click',function(){aba('fila')});$('tLista').addEventListener('click',function(){aba('lista')});
$('chips').querySelectorAll('button').forEach(function(b){b.addEventListener('click',function(){FILTRO=b.getAttribute('data-f');$('chips').querySelectorAll('button').forEach(function(c){c.classList.toggle('on',c===b)});desenharFila()})});
function minutos(iso){return Math.max(0,Math.round((Date.now()-new Date(iso).getTime())/60000))}
function hora(iso){return new Date(iso).toLocaleTimeString('pt-BR',{timeZone:'America/Sao_Paulo',hour:'2-digit',minute:'2-digit'})}
async function marcar(id,st){
  if(st==='atendido'&&!ATE){$('ate').focus();$('ate').style.borderColor='#b3261e';alert_(PROF.length?'Escolha a profissional no topo. Sem isso a comissão não fecha.':'Nenhuma profissional cadastrada. Avise o Rodrigo.');return}
  $('ate').style.borderColor='';
  var d={status:st};
  if(st==='aguardando'){d.atendidoPor='';d.atendidoEm=''}else{d.atendidoPor=ATE;d.atendidoEm=new Date().toISOString()}
  try{await dbRef.doc('fila/'+id).update(d)}catch(e){alert_('Não atualizou. Tente de novo.')}
}
function alert_(t){var el=$('nota_fila');if(!el){el=document.createElement('div');el.id='nota_fila';el.className='msg er';$('aguard').parentNode.insertBefore(el,$('aguard'))}el.textContent=t;setTimeout(function(){el.textContent=''},3000)}
function desenharFila(){
  var ag=FILA.filter(function(x){return x.status==='aguardando'});
  $('nFila').textContent=ag.filter(function(x){return FILTRO==='todos'||x.servico===FILTRO}).length;
  var pos={};var h='';
  ag.forEach(function(x){pos[x.servico]=(pos[x.servico]||0)+1;if(FILTRO!=='todos'&&x.servico!==FILTRO)return;
    var q=x.servico==='Quick Massage';
    h+='<div class="tk'+(q?' q':'')+'"><div class="n">'+pos[x.servico]+'<small>'+(q?'Quick':'Escova')+'</small></div><div><div class="nm">'+esc(x.nome)+'</div><div class="tg">'+(x.evento?esc(x.evento)+' · ':'')+esc(x.vinculo)+' · '+(x.pagamento==='Gratis'?'grátis':esc(x.pagamento))+' · espera '+minutos(x.criadoEm)+' min'+(x.profissional?' · cadastrou '+esc(x.profissional.split(' ')[0]):'')+'</div></div><div class="bt"><button class="ok" data-i="'+esc(x._id)+'" data-s="atendido">Atendi</button><button class="no" data-i="'+esc(x._id)+'" data-s="ausente">Não veio</button></div></div>'});
  $('aguard').innerHTML=h||'<div class="vazio">Ninguém esperando'+(FILTRO==='todos'?'':' nesta fila')+'.</div>';
  var at=FILA.filter(function(x){return x.status==='atendido'&&(FILTRO==='todos'||x.servico===FILTRO)}).sort(function(a,b){return a.atendidoEm<b.atendidoEm?1:-1});
  var au=FILA.filter(function(x){return x.status==='ausente'&&(FILTRO==='todos'||x.servico===FILTRO)});
  function lista(tit,L,lbl){if(!L.length)return '';var s='<h3>'+tit+' ('+L.length+')</h3>';L.forEach(function(x){s+='<div class="it"><span><b>'+esc(x.nome)+'</b> · '+esc(x.servico)+(x.atendidoPor?' · '+esc(x.atendidoPor)+' '+esc(hora(x.atendidoEm)):'')+'</span><button data-i="'+esc(x._id)+'" data-s="aguardando">'+lbl+'</button></div>'});return s}
  $('fimFila').innerHTML=lista('Atendidos',at,'Voltar à fila')+lista('Não vieram',au,'Voltar à fila');
  document.querySelectorAll('#vFila [data-i]').forEach(function(b){b.addEventListener('click',function(){marcar(b.getAttribute('data-i'),b.getAttribute('data-s'))})});
}
var CAN_EDIT=false,ACESSO=undefined,GATE_T=null;
var H12=12*3600*1000;
function lerLS(k){try{return JSON.parse(localStorage.getItem(k)||'null')}catch(e){return null}}
function gravarLS(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}
async function hashCod(cod,salt){var enc=new TextEncoder();var k=await crypto.subtle.importKey('raw',enc.encode(cod),'PBKDF2',false,['deriveBits']);var b=await crypto.subtle.deriveBits({name:'PBKDF2',salt:enc.encode(salt),iterations:100000,hash:'SHA-256'},k,256);return Array.from(new Uint8Array(b)).map(function(x){return ('0'+x.toString(16)).slice(-2)}).join('')}
function aplicarGate(){
  var ok=false,g=$('gate');
  if(CAN_EDIT||window.LIFT_OK)ok=true;
  else if(ACESSO){var s=lerLS('lift_ok');ok=!!(s&&s.h===ACESSO.h&&Date.now()-s.t<H12)}
  document.body.classList.toggle('trava',!ok);
  g.style.display=ok?'none':'block';
  if(ok)return;
  if(ACESSO===undefined){$('gateTxt').textContent='Carregando acesso...';$('gateForm').style.display='none'}
  else if(!ACESSO){$('gateTxt').textContent='Acesso ainda não liberado. Peça o código ao Rodrigo.';$('gateForm').style.display='none'}
  else{$('gateTxt').textContent='Digite o código que o Rodrigo passou para o time.';$('gateForm').style.display='block'}
}
$('entrar').addEventListener('click',async function(){
  var gm=$('gateMsg'),lk=lerLS('lift_lock')||{n:0,ate:0};
  if(Date.now()<lk.ate){gm.textContent='Muitas tentativas. Espere '+Math.ceil((lk.ate-Date.now())/60000)+' min.';gm.className='msg er';return}
  var cod=$('cod').value;if(!cod||!ACESSO)return;
  gm.textContent='Conferindo...';gm.className='msg';
  var h='';try{h=await hashCod(cod,ACESSO.salt)}catch(e){gm.textContent='Este navegador não consegue conferir o código. Use o Chrome ou o Safari.';gm.className='msg er';return}
  if(h===ACESSO.h){gravarLS('lift_ok',{h:h,t:Date.now()});gravarLS('lift_lock',{n:0,ate:0});$('cod').value='';aplicarGate();return}
  lk.n=(lk.n||0)+1;if(lk.n>=5){lk={n:0,ate:Date.now()+5*60000};gm.textContent='Código incorreto. Bloqueado por 5 minutos.'}else gm.textContent='Código incorreto. Restam '+(5-lk.n)+' tentativas.';
  gravarLS('lift_lock',lk);gm.className='msg er'});
$('admCodSalvar').addEventListener('click',async function(){
  var c=$('admCod').value;if(c.length<6){$('admMsg').textContent='O código precisa ter pelo menos 6 caracteres.';return}
  try{var salt=Array.from(crypto.getRandomValues(new Uint8Array(12))).map(function(x){return ('0'+x.toString(16)).slice(-2)}).join('');var h=await hashCod(c,salt);
    await dbRef.doc('config/acesso').set({h:h,salt:salt,em:new Date().toISOString()});$('admCod').value='';$('admMsg').textContent='Código definido. Quem já entrou terá de digitar o novo.'}
  catch(e){$('admMsg').textContent='Não salvou: só o dono da página define o código.'}});
var UNSUB=null,DIA_FILA='';
function inscrever(){
  if(typeof UNSUB==='function'){try{UNSUB()}catch(e){}}
  DIA_FILA=diaSP();
  try{dbRef.doc('config/profissionais').onSnapshot(function(s){var d=s.exists?s.data():null;PROF=((d&&d.lista)||[]).map(function(p){return typeof p==='string'?{nome:p,apelido:'',unidade:''}:p});montarProf()},function(){})}catch(e){}
  try{UNSUB=dbRef.collection('fila').where('dia','==',DIA_FILA).onSnapshot(function(snap){
    FILA=snap.docs.map(function(d){var x=Object.assign({},d.data());x._id=d.id;return x});
    FILA.sort(function(a,b){return a.criadoEm<b.criadoEm?-1:1});
    desenharFila();
  },function(){})}catch(e){}
}
setInterval(function(){if(DIA_FILA&&diaSP()!==DIA_FILA){FILA=[];inscrever()}if($('vFila').style.display!=='none')desenharFila()},60000);
var CLI={};
function nomesLista(){$('nomes').innerHTML=Object.keys(CLI).map(function(z){return '<option value="'+esc(CLI[z].nome)+'"></option>'}).join('')}
function indexar(x){if(!x||!x.whatsapp)return;var o=CLI[x.whatsapp]||{n:0};if(!o.ult||x.criadoEm>=o.ult){o.nome=x.nome;o.vinculo=x.vinculo;o.ult=x.criadoEm}o.n+=1;CLI[x.whatsapp]=o}
async function carregarCli(){try{var s=await dbRef.collection('atendimentos/'+uid+'/itens').limit(1000).get();s.docs.forEach(function(d){indexar(d.data())});nomesLista()}catch(e){}}
function dica(c){$('dicaNome').textContent=c?('Já atendido por você: '+c.nome+' ('+c.n+(c.n===1?' vez':' vezes')+'). Dados preenchidos.'):''}
$('zap').addEventListener('input',function(){var z=$('zap').value.replace(/\D/g,'');var c=z.length===11?CLI[z]:null;
  if(c){$('nome').value=c.nome;S.vinculo=c.vinculo;pintar();dica(c)}else dica(null)});
$('nome').addEventListener('input',function(){var v=$('nome').value.trim().toLowerCase();if(v.length<3)return;
  for(var z in CLI){if(CLI[z].nome.toLowerCase()===v){$('zap').value=z;$('zap').dispatchEvent(new Event('input'));return}}});
$('evt').innerHTML='<option value="">Escolha o evento</option>'+EVENTOS.map(function(x){return '<option value="'+esc(x.nome)+'">'+esc(x.nome)+(cortesiaDe(x)?' (cortesia)':'')+'</option>'}).join('');
if(EVENTOS.some(function(x){return x.nome===EVT}))$('evt').value=EVT;else EVT='';
$('evt').addEventListener('change',function(){EVT=$('evt').value;try{localStorage.setItem('evt_sel',EVT)}catch(e){}S.pagamento='';pintar()});
pintar();showCont();
(async function(){
  var u=null;try{u=await claude.use('user');if(u&&u.id)uid=String(await u.id())}catch(e){}
  try{CAN_EDIT=!!(u&&u.canEdit&&await u.canEdit())}catch(e){CAN_EDIT=false}
  aplicarGate();GATE_T=setTimeout(function(){if(ACESSO===undefined&&!CAN_EDIT){$('gateTxt').textContent='Sem conexão com o registro. Verifique a internet e abra de novo.'}},10000);
  try{dbRef=await claude.use('db')}catch(e){dbRef=null}
  if(!dbRef){msg('Registro indisponível. Abra a página de novo, já com a conta Claude.','er');return}
  try{dbRef.doc('config/acesso').onSnapshot(function(s){ACESSO=s.exists?Object.assign({},s.data()):null;aplicarGate()},function(){})}catch(e){}
  inscrever();carregarCli();
})();
})();
