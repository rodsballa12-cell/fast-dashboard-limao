/* Banco da pagina Lift sobre planilha Google (Apps Script). Imita o banco do artefato:
 * claude.use('db') e claude.use('user'). Config {url,token,profissionais,dono} vem do cofre. */
(function(){
var CFG=window.LIFT_CFG,DEV=(function(){try{var d=localStorage.getItem('lift_dev');if(!d){d='d'+Math.random().toString(36).slice(2,12);localStorage.setItem('lift_dev',d)}return d}catch(e){return 'd'+Math.random().toString(36).slice(2,12)}})();
var CACHE={},LS=[],POLL=null;
function depth(p){return p.split('/').length}
function cong(o){return Object.freeze(JSON.parse(JSON.stringify(o)))}
function chamar(url,opt){return fetch(url,opt).then(function(r){return r.json()}).then(function(j){if(!j||!j.ok)throw new Error((j&&j.erro)||'falha');return j})}
function listar(pre){return chamar(CFG.url+'?token='+encodeURIComponent(CFG.token)+'&prefixo='+encodeURIComponent(pre)+'&_='+Date.now(),{cache:'no-store'}).then(function(j){
  Object.keys(CACHE).forEach(function(k){if(k.indexOf(pre)===0)delete CACHE[k]});j.docs.forEach(function(d){CACHE[d.path]=d.data});return j.docs})}
function postar(ops){return chamar(CFG.url,{method:'POST',headers:{'Content-Type':'text/plain;charset=utf-8'},body:JSON.stringify({token:CFG.token,ops:ops})})}
function semente(p){return p==='config/profissionais'&&CFG.profissionais?{lista:CFG.profissionais}:undefined}
function snapDoc(p){var d=CACHE[p];if(d===undefined)d=semente(p);return {exists:d!==undefined,id:p.split('/').pop(),data:function(){return d===undefined?undefined:cong(d)}}}
function docsDe(path,filt,lim){var n=depth(path),out=[];Object.keys(CACHE).forEach(function(k){if(k.indexOf(path+'/')===0&&depth(k)===n+1){var d=CACHE[k];if(filt.every(function(f){return d[f[0]]===f[2]}))out.push({id:k.split('/').pop(),exists:true,data:(function(dd){return function(){return cong(dd)}})(d)})}});return lim?out.slice(0,lim):out}
function disparar(){LS.forEach(function(l){l.f()})}
function iniciar(){if(POLL)return;POLL=setInterval(function(){if(document.hidden||!LS.length)return;var pres={};LS.forEach(function(l){pres[l.pre]=1});Object.keys(pres).forEach(function(pre){listar(pre).then(function(){disparar()}).catch(function(){})})},5000)}
function assinar(pre,f){var l={pre:pre,f:f,ult:''};LS.push(l);iniciar();listar(pre).then(function(){f()}).catch(function(){});return function(){LS=LS.filter(function(x){return x!==l})}}
function docRef(p){var pai=p.split('/').slice(0,-1).join('/');return {
  get:function(){return listar(p).then(function(){return snapDoc(p)})},
  set:function(d){var c=JSON.parse(JSON.stringify(d));return postar([{op:'set',path:p,data:c}]).then(function(){CACHE[p]=c;disparar()})},
  update:function(d){var c=JSON.parse(JSON.stringify(d));return postar([{op:'update',path:p,data:c}]).then(function(){CACHE[p]=Object.assign({},CACHE[p]||{},c);disparar()})},
  delete:function(){return postar([{op:'delete',path:p}]).then(function(){delete CACHE[p];disparar()})},
  onSnapshot:function(cb,er){var ult='';return assinar(p,function(){var s=snapDoc(p),j=JSON.stringify(s.exists?s.data():null);if(j!==ult){ult=j;cb(s)}})}}}
function colRef(path){var filt=[],lim=0,q={
  where:function(a,b,c){filt.push([a,b,c]);return q},limit:function(n){lim=n;return q},orderBy:function(){return q},
  get:function(){return listar(path+'/').then(function(){var d=docsDe(path,filt,lim);return {docs:d,size:d.length,empty:!d.length}})},
  onSnapshot:function(cb,er){var ult='';return assinar(path+'/',function(){var d=docsDe(path,filt,lim),j=JSON.stringify(d.map(function(x){return [x.id,x.data()]}));if(j!==ult){ult=j;cb({docs:d,size:d.length,empty:!d.length})}})},
  doc:function(id){return docRef(path+'/'+id)}};return q}
var db={doc:docRef,collection:colRef};
window.claude={use:async function(n){if(n==='db')return db;if(n==='user')return {id:async function(){return DEV},canEdit:async function(){return !!CFG.dono}};return null}};
})();
