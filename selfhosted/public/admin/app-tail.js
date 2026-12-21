// 分页组件（类名见 ui.css 的 .ui-pager）
function renderPager(id, page, pages, total, size, onPage, onSize){
  const box=$(id); if(!box) return;
  if(total===0){ box.innerHTML=''; return; }
  let h='<span class="ui-pager-total">共 '+total.toLocaleString()+' 条</span>';
  h+='<button class="ui-pager-item" data-pg="prev" '+(page<=1?'disabled':'')+' aria-label="上一页">‹</button>';
  const win=2; let from=Math.max(1,page-win), to=Math.min(pages,page+win);
  if(from>1){ h+='<button class="ui-pager-item" data-pg="1">1</button>'; if(from>2) h+='<span class="ui-pager-ellipsis">…</span>'; }
  for(let i=from;i<=to;i++) h+='<button class="ui-pager-item'+(i===page?' cur':'')+'" data-pg="'+i+'"'+(i===page?' aria-current="page"':'')+'>'+i+'</button>';
  if(to<pages){ if(to<pages-1) h+='<span class="ui-pager-ellipsis">…</span>'; h+='<button class="ui-pager-item" data-pg="'+pages+'">'+pages+'</button>'; }
  h+='<button class="ui-pager-item" data-pg="next" '+(page>=pages?'disabled':'')+' aria-label="下一页">›</button>';
  h+='<select class="ui-pager-size" aria-label="每页条数">'+[5,8,10,20,50].map(s=>'<option value="'+s+'"'+(s===size?' selected':'')+'>'+s+' 条/页</option>').join('')+'</select>';
  h+='<span class="ui-pager-jump">跳至 <input class="ui-pager-jump-input" type="number" min="1" max="'+pages+'" aria-label="跳转页码"> 页 <button class="ui-pager-jump-go">确定</button></span>';
  box.innerHTML=h;
  box.querySelectorAll('button[data-pg]').forEach(b=>{
    b.onclick=()=>{
      const v=b.dataset.pg;
      let p = v==='prev'?page-1 : v==='next'?page+1 : parseInt(v,10);
      if(p>=1 && p<=pages) onPage(p);
    };
  });
  const sel=box.querySelector('.ui-pager-size');
  if(sel) sel.onchange=()=>onSize(parseInt(sel.value,10));
  const inp=box.querySelector('.ui-pager-jump-input');
  const go=()=>{ const p=parseInt(inp.value,10); if(p>=1 && p<=pages) onPage(p); else inp.value=''; };
  const goBtn=box.querySelector('.ui-pager-jump-go'); if(goBtn) goBtn.onclick=go;
  if(inp) inp.onkeydown=e=>{ if(e.key==='Enter') go(); };
}
function escapeHtml(s){ return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }

function openModule(mod){
  document.querySelectorAll('.nav-mod').forEach(m=>m.classList.toggle('open', m.dataset.module===mod));
  document.querySelectorAll('.nav-sub').forEach(s=>s.classList.toggle('open', s.dataset.sub===mod));
}
function showView(view, title){
  document.querySelectorAll('.nav-item').forEach(x=>x.classList.remove('active'));
  document.querySelectorAll('.view').forEach(x=>x.classList.remove('active'));
  const nav=document.querySelector('.nav-item[data-view="'+view+'"]');
  if(nav){
    nav.classList.add('active');
    const mod=nav.closest('.nav-sub').dataset.sub;
    openModule(mod);
  }
  const sec=$('view-'+view); if(sec) sec.classList.add('active');
  state.currentView=view; renderVersion();
  syncPath(view);
  if(view==='ontology' && !state.ont.items.length) loadOntology();
  if(view==='products'){
    showProdList();
    if(!state.prod.loaded) loadProducts();
  }
}
document.querySelectorAll('.nav-mod').forEach(m=>{
  m.onclick=()=>{
    const mod=m.dataset.module;
    const sub=document.querySelector('.nav-sub[data-sub="'+mod+'"]');
    const first=sub && sub.querySelector('.nav-item');
    if(first) showView(first.dataset.view, first.dataset.title);
    else openModule(mod);
  };
});
document.querySelectorAll('.nav-item').forEach(n=>{
  n.onclick=()=>showView(n.dataset.view, n.dataset.title);
});
document.addEventListener('click',e=>{
  const g=e.target.closest('[data-goto]');
  if(g){
    const nav=document.querySelector('.nav-item[data-view="'+g.dataset.goto+'"]');
    if(nav) nav.click();
  }
});
// 浏览器前进/后退回到对应视图（pushState 触发 popstate，popstate 里按 pathname 重定位）
window.addEventListener('popstate', onRouteChange);

FIELDS.forEach(f=>{
  const el=$(f); if(!el) return;
  el.addEventListener('input',()=>{ markDirty(); renderPreview(); });
});
$('tempRange').oninput=e=>{ $('temperature').value=e.target.value; markDirty(); };
$('temperature').oninput=e=>{ $('tempRange').value=e.target.value; markDirty(); };
$('tokRange').oninput=e=>{ $('max_tokens').value=e.target.value; markDirty(); };
$('max_tokens').oninput=e=>{ $('tokRange').value=e.target.value; markDirty(); };
$('modelPresets').querySelectorAll('button').forEach(b=> b.onclick=()=>{ $('model').value=b.dataset.model; markDirty(); });
$('toolSearch').oninput=e=>{ state.search=e.target.value; state.toolPage=1; renderTools(); };
$('remember').onchange=persistToken;
$('token').addEventListener('input',persistToken);

$('reloadBtn').onclick=loadAll;

$('saveBtn').onclick=async()=>{
  if(!token()){ toast('请先在右上角填写管理口令','err'); return; }
  const cfg={};
  FIELDS.forEach(f=> cfg[f]=$(f).value);
  cfg.temperature=parseFloat(cfg.temperature);
  cfg.max_tokens=parseInt(cfg.max_tokens);
  cfg.tools_enabled=state.tools.filter(t=>t.enabled).map(t=>t.name);
  try{
    const r=await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json','X-Admin-Token':token()},body:JSON.stringify(cfg)});
    const d=await r.json();
    if(r.ok){ markClean(); toast('已保存 · 访客下次提问生效','ok'); persistToken(); await loadAll(); }
    else toast('保存失败：'+(d.error||r.status),'err');
  }catch(e){ toast('保存失败：'+e.message,'err'); }
};

restoreToken();
// 首屏按 URL 路径定位视图；/admin 无路径段或非法值落在默认 overview，并写入 /admin/overview 让地址反映当前视图
showView(viewFromPath());
loadAll();
