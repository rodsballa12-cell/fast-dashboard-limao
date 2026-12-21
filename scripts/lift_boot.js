(function(){
var URL_='__URL__',DONO='data/lift_dono.json.enc',H12=12*3600*1000,quer=/[?&]dono/.test(location.search);
function lsGet(k){try{return JSON.parse(localStorage.getItem(k)||'null')}catch(e){return null}}
function lsSet(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}
function b64(s){return Uint8Array.from(atob(s),function(c){return c.charCodeAt(0)})}
function decifrar(env,senha){return crypto.subtle.importKey('raw',new TextEncoder().encode(senha),'PBKDF2',false,['deriveKey']).then(function(b){return crypto.subtle.deriveKey({name:'PBKDF2',salt:b64(env.salt),iterations:env.iter,hash:'SHA-256'},b,{name:'AES-GCM',length:256},false,['decrypt'])}).then(function(k){return crypto.subtle.decrypt({name:'AES-GCM',iv:b64(env.iv)},k,b64(env.ct))}).then(function(x){return JSON.parse(new TextDecoder().decode(x))})}
function pedir(titulo,msg){return new Promise(function(res){var f=document.createElement('div');f.setAttribute('style','position:fixed;inset:0;z-index:2147483647;background:rgba(11,11,15,.9);display:flex;align-items:center;justify-content:center;padding:16px;font-family:Montserrat,system-ui,sans-serif');
 f.innerHTML='<form style="background:#fff;color:#111;border-radius:14px;padding:22px;width:100%;max-width:340px"><div style="font-size:18px;font-weight:800;margin-bottom:6px"></div><div style="font-size:13px;color:#555;margin-bottom:14px"></div><input type="password" autocomplete="current-password" required style="width:100%;box-sizing:border-box;font-size:16px;padding:10px 12px;border:1px solid #ccc;border-radius:8px;margin-bottom:12px"><button type="submit" style="width:100%;font-size:15px;font-weight:700;padding:11px;border:0;border-radius:8px;background:#F2D340;color:#111">Entrar</button></form>';
 f.querySelectorAll('div')[0].textContent=titulo;f.querySelectorAll('div')[1].textContent=msg;document.body.appendChild(f);var c=f.querySelector('input');setTimeout(function(){c.focus()},50);
 f.querySelector('form').addEventListener('submit',function(ev){ev.preventDefault();var v=c.value;f.remove();res(v)})})}
function buscar(a){return fetch(a+'?_='+Date.now(),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.json()})}
async function abrir(arq,chave,titulo){var env=await buscar(arq),msg='Digite a senha. Ela fica salva neste aparelho por 12 horas.';
 var s=lsGet(chave);if(s&&Date.now()-s.t<H12){try{return await decifrar(env,s.s)}catch(e){}}
 var lk=lsGet('lift_lock')||{n:0,ate:0};
 for(;;){if(Date.now()<lk.ate){msg='Muitas tentativas. Espere '+Math.ceil((lk.ate-Date.now())/60000)+' min e abra de novo.';await pedir(titulo,msg);continue}
  var senha=await pedir(titulo,msg);try{var o=await decifrar(env,senha);lsSet(chave,{s:senha,t:Date.now()});lsSet('lift_lock',{n:0,ate:0});return o}catch(e){lk.n=(lk.n||0)+1;if(lk.n>=5){lk={n:0,ate:Date.now()+5*60000};msg='Bloqueado por 5 minutos.'}else msg='Senha incorreta. Restam '+(5-lk.n)+' tentativas.';lsSet('lift_lock',lk)}}}
function carregar(src){return new Promise(function(ok,er){var s=document.createElement('script');s.src=src+'?v='+Date.now();s.onload=ok;s.onerror=function(){er(new Error(src))};document.body.appendChild(s)})}
async function entrar(){var s=lsGet('lift_c'),msg='Digite a senha da equipe. Ela vale por 12 horas neste aparelho.';
 if(s&&Date.now()-s.t<H12)return s.c;
 for(;;){var senha=await pedir('Atendimento em eventos',msg);
  var av=document.createElement('div');av.setAttribute('role','status');av.style.cssText='padding:32px 24px;font:600 16px Montserrat,system-ui,sans-serif;text-align:center';av.textContent='Conferindo a senha...';document.body.appendChild(av);
  var j=await fetch(URL_,{method:'POST',headers:{'Content-Type':'text/plain;charset=utf-8'},body:JSON.stringify({entrar:senha})}).then(function(r){return r.json()}).catch(function(){return {erro:'rede'}});av.remove();
  if(j.ok){lsSet('lift_c',{c:j.cfg,t:Date.now()});return j.cfg}
  msg=j.erro==='senha'?'Senha incorreta. Tente de novo.':j.erro==='espere'?'Muitas tentativas. Espere 10 minutos.':'Sem resposta. Confira a internet e tente de novo.'}}
async function iniciar(){try{
 var cfg=quer?await abrir(DONO,'lift_sd','Painel do dono'):await entrar();
 window.LIFT_CFG=cfg;window.LIFT_OK=true;await carregar('lift-shim.js');await carregar('lift-app.js')}
 catch(e){var d=document.createElement('div');d.style.cssText='padding:24px;font-family:system-ui';d.textContent='Não foi possível abrir. Verifique a internet e atualize a página.';document.body.appendChild(d)}}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',iniciar);else iniciar();
})();
