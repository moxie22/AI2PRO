const $ = id => document.getElementById(id);
const FIELDS = ['bot_name','welcome','model','temperature','max_tokens'];
const state = {
  cfg:{}, tools:[], status:{}, kb:[], kbDirty:false, filterCat:'全部', search:'',
  toolPage:1, toolSize:8, kbPage:1, kbSize:10,
  ont:{total:0,page:1,pages:1,size:20,q:'',items:[]},
  prod:{total:0,page:1,pages:1,size:5,q:'',items:[],loaded:false},
  baseline:null, currentView:'overview'
};
// 视图 → 版本模块 key
const VIEW_MODULE={overview:'workspace',service:'service',products:'product',governance:'product',ontology:'orchestration',kb:'orchestration',tools:'orchestration'};
// 前端路由：合法视图全集，URL 形如 /admin/products；路径段与菜单一一对应
const VALID_VIEWS=['overview','service','products','governance','ontology','kb','tools'];
let uptimeBase=0, uptimeAt=0;

function viewFromPath(){
  const seg=(location.pathname||'').replace(/^\/admin\/?/,'').replace(/\/$/,'');
  return VALID_VIEWS.indexOf(seg)>=0 ? seg : 'overview';
}
function syncPath(view){
  const target='/admin/'+view;
  if(location.pathname===target) return;
  try{ history.pushState(null,'',target+location.search); }
  catch(e){ /* 极少见：history 不可用时保持当前地址，视图仍切换 */ }
}
function onRouteChange(){
  showView(viewFromPath());
}

function toast(msg, type){
  const t = $('toast');
  t.textContent = msg;
  t.className = 'toast show' + (type ? ' ' + type : '');
  clearTimeout(toast._t);
  toast._t = setTimeout(()=>{ t.className='toast'; }, 2800);
}
function token(){ return $('token').value.trim(); }
function persistToken(){ try{ if($('remember').checked) localStorage.setItem('cs_token', token()); else localStorage.removeItem('cs_token'); }catch(e){} }
function restoreToken(){ try{ const v=localStorage.getItem('cs_token')||''; $('token').value=v; $('remember').checked=!!v; }catch(e){} }
function markDirty(){ $('saveBtn').classList.add('hot'); $('dirtyTag').style.display='inline-block'; }
function markClean(){ $('saveBtn').classList.remove('hot'); $('dirtyTag').style.display='none'; }
function fmtUptime(s){ const h=Math.floor(s/3600), m=Math.floor(s%3600/60), sec=s%60; return (h?h+':':'')+String(m).padStart(h?2:1,'0')+':'+String(sec).padStart(2,'0'); }
function renderVersion(){
  if(!state.baseline) return;
  const key=VIEW_MODULE[state.currentView]||'workspace';
  const m=(state.baseline.modules||[]).find(x=>x.key===key);
  if(!m) return;
  $('versionCode').textContent=m.version;
}
function tick(){
  const d=new Date();
  $('liveClock').textContent=d.toLocaleTimeString('zh-CN',{hour12:false});
  if(state.status && state.status.ok){ const el=$('dbUptime'); if(el) el.textContent=fmtUptime(uptimeBase+Math.floor((Date.now()-uptimeAt)/1000)); }
}
setInterval(tick,1000); tick();

async function loadAll(){
  try{
    const [cfg, tools, status, baseline] = await Promise.all([
      fetch('/api/config').then(r=>r.json()),
      fetch('/api/tools').then(r=>r.json()),
      fetch('/api/status').then(r=>r.json()),
      fetch('/api/baseline').then(r=>r.json())
    ]);
    state.cfg=cfg; state.tools=tools.tools||[]; state.status=status; state.baseline=baseline;
    FIELDS.forEach(f=>{ const el=$(f); if(el && cfg[f]!==undefined) el.value=cfg[f]; });
    syncSliders(); renderPreview();
    renderOverview(); renderTools(); renderVersion();
    if(!state.kbDirty) { await loadKB(); }
    markClean();
  }catch(e){ toast('加载失败：'+e.message,'err'); }
}
