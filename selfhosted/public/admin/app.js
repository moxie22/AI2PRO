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
// 前端路由：合法视图全集，URL 形如 /admin#products；hash 与菜单一一对应
const VALID_VIEWS=['overview','service','products','governance','ontology','kb','tools'];
let uptimeBase=0, uptimeAt=0, suppressHash=false;

function viewFromHash(){
  const v=(location.hash||'').replace(/^#/,'');
  return VALID_VIEWS.indexOf(v)>=0 ? v : 'overview';
}
function syncHash(view){
  const target='#'+view;
  if(location.hash===target) return;
  suppressHash=true;
  try{ history.pushState(null,'',location.pathname+location.search+target); }
  catch(e){ location.hash=view; }
  suppressHash=false;
}
function onRouteChange(){
  if(suppressHash) return;
  showView(viewFromHash());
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
  if(state.status && state.status.ok) $('kpiUptime').textContent=fmtUptime(uptimeBase+Math.floor((Date.now()-uptimeAt)/1000));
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

function syncSliders(){
  $('tempRange').value = $('temperature').value || 0.3;
  $('tokRange').value = $('max_tokens').value || 800;
}
function renderPreview(){
  const name=$('bot_name').value.trim() || '产品咨询客服';
  const wel=$('welcome').value.trim() || '你好，有什么可以帮你？';
  $('pvName').textContent=name;
  $('pvBot').textContent=name.slice(0,1).toUpperCase();
  $('pvBubble').textContent=wel;
}
function renderOverview(){
  const s=state.status;
  if(!s || !s.ok) return;
  const on=s.ok && s.key_ready;
  $('kpiService').textContent=on?'在线':'待命';
  $('kpiService').className='kv '+(on?'ok':'err');
  $('kpiTools').textContent=s.tools.enabled+'/'+s.tools.total;
  $('kpiConfig').textContent=s.config.done+'/'+s.config.total;
  uptimeBase=s.uptime; uptimeAt=Date.now();
  $('kpiUptime').textContent=fmtUptime(s.uptime);

  const ck=$('checkList'); ck.innerHTML='';
  Object.entries(s.config.checks).forEach(([k,v])=>{
    const d=document.createElement('div'); d.className='check-row';
    d.innerHTML='<span class="ci '+(v?'ok':'warn')+'">'+(v?'✓':'!')+'</span><span>'+k+'</span><span class="check-state '+(v?'ok':'warn')+'">'+(v?'已配置':'待补充')+'</span>';
    ck.appendChild(d);
  });
  $('checkSum').textContent=s.config.done+' / '+s.config.total+' 项就绪';

  const cb=$('catBars'); cb.innerHTML='';
  const max=Math.max(1,...Object.values(s.tools.by_category).map(x=>x.total));
  Object.entries(s.tools.by_category).forEach(([cat,v])=>{
    const row=document.createElement('div'); row.className='cat-row';
    const fp=v.total?Math.round(v.enabled/v.total*100):0;
    row.innerHTML='<span class="cat-name">'+cat+'</span><div class="cat-track"><div class="cat-fill" style="width:'+(v.total/max*100)+'%"><span class="cat-enfill" style="width:'+fp+'%"></span></div></div><span class="cat-num">'+v.enabled+'/'+v.total+'</span><span class="cat-pct">'+fp+'%</span>';
    cb.appendChild(row);
  });
  $('catSum').textContent='启用 '+s.tools.enabled+' / '+s.tools.total;
}

function renderTools(){
  const chips=$('catChips'); chips.innerHTML='';
  const cats=['全部'].concat(Array.from(new Set(state.tools.map(t=>t.category))));
  cats.forEach(c=>{
    const b=document.createElement('button');
    b.className='chip'+(state.filterCat===c?' active':'');
    b.textContent=c;
    b.onclick=()=>{ state.filterCat=c; state.toolPage=1; renderTools(); };
    chips.appendChild(b);
  });

  const kw=state.search.trim().toLowerCase();
  const grid=$('toolGrid'); grid.innerHTML='';
  const filtered=state.tools.filter(t=>{
    if(state.filterCat!=='全部' && t.category!==state.filterCat) return false;
    if(kw && !(t.name+' '+t.description+' '+t.source).toLowerCase().includes(kw)) return false;
    return true;
  });
  const pages=Math.max(1,Math.ceil(filtered.length/state.toolSize));
  if(state.toolPage>pages) state.toolPage=pages;
  const start=(state.toolPage-1)*state.toolSize;
  filtered.slice(start,start+state.toolSize).forEach(t=>{
    const card=document.createElement('div');
    card.className='tool'+(t.enabled?'':' off');

    const head=document.createElement('div'); head.className='tool-head';
    const name=document.createElement('span'); name.className='tool-name'; name.textContent=t.name; head.appendChild(name);
    const cat=document.createElement('span'); cat.className='tag'; cat.textContent=t.category; head.appendChild(cat);
    const src=document.createElement('span'); src.className='tag src'; src.textContent=t.source; head.appendChild(src);
    const sw=document.createElement('label'); sw.className='switch';
    const cb=document.createElement('input'); cb.type='checkbox'; cb.checked=!!t.enabled; cb.value=t.name; cb.dataset.tool=t.name; cb.onchange=()=>{ t.enabled=cb.checked; card.classList.toggle('off',!cb.checked); markDirty(); };
    sw.appendChild(cb); sw.appendChild(document.createTextNode('启用')); head.appendChild(sw);
    card.appendChild(head);

    const desc=document.createElement('div'); desc.className='tool-desc'; desc.textContent=t.description; card.appendChild(desc);
    const props=Object.keys(t.parameters.properties||{});
    const params=document.createElement('div'); params.className='tool-params'; params.textContent='参数：'+(props.length?props.join(', '):'无'); card.appendChild(params);

    const actions=document.createElement('div'); actions.className='tool-actions';
    const testBtn=document.createElement('button'); testBtn.className='ui-btn ui-btn-default ui-btn-sm'; testBtn.textContent='测试接口';
    testBtn.onclick=()=>{ panel.classList.toggle('open'); };
    actions.appendChild(testBtn); card.appendChild(actions);

    const panel=document.createElement('div'); panel.className='testpanel';
    props.forEach(k=>{
      const spec=t.parameters.properties[k];
      const arg=document.createElement('div'); arg.className='arg';
      const lab=document.createElement('label');
      const req=(t.parameters.required||[]).includes(k);
      lab.textContent=k+(req?' *':''); arg.appendChild(lab);
      const inp=document.createElement('input'); inp.type='text'; inp.dataset.arg=k; inp.dataset.type=spec.type||'string'; inp.placeholder=spec.description||'';
      arg.appendChild(inp); panel.appendChild(arg);
    });
    const runBtn=document.createElement('button'); runBtn.className='ui-btn ui-btn-primary ui-btn-sm'; runBtn.textContent='运行测试';
    runBtn.onclick=()=>runTest(t.name,panel); panel.appendChild(runBtn);
    const result=document.createElement('div'); result.className='test-result'; result.dataset.result=t.name; panel.appendChild(result);
    card.appendChild(panel);

    grid.appendChild(card);
  });
  $('toolCount').textContent='共 '+filtered.length+' 个';
  renderPager('toolPager', state.toolPage, pages, filtered.length, state.toolSize, p=>{ state.toolPage=p; renderTools(); }, s=>{ state.toolSize=s; state.toolPage=1; renderTools(); });
}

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

async function runTest(name, panel){
  if(!token()){ toast('请先在右上角填写管理口令','err'); return; }
  const params={};
  panel.querySelectorAll('input[data-arg]').forEach(inp=>{
    const v=inp.value.trim(); if(!v) return;
    params[inp.dataset.arg]=inp.dataset.type==='integer'||inp.dataset.type==='number'?Number(v):v;
  });
  const res=panel.querySelector('[data-result]'); res.textContent='运行中…';
  try{
    const r=await fetch('/api/tool/test',{method:'POST',headers:{'Content-Type':'application/json','X-Admin-Token':token()},body:JSON.stringify({name:name,params:params})});
    const d=await r.json();
    if(d.ok) res.textContent=JSON.stringify(d.data,null,2);
    else res.textContent='失败：'+(d.error||r.status);
  }catch(e){ res.textContent='失败：'+e.message; }
}

// ===== 商品库 =====
function prodListPane(){ return $('prodListPane'); }
function prodDetailPane(){ return $('prodDetailPane'); }
function showProdList(){
  prodListPane().style.display='';
  prodDetailPane().style.display='none';
}
async function loadProducts(){
  const p=state.prod;
  const url='/api/products?page='+p.page+'&size='+p.size+'&q='+encodeURIComponent(p.q);
  let d;
  try{ d=await fetch(url).then(r=>r.json()); }
  catch(e){ $('prodRows').innerHTML=''; $('prodEmpty').style.display=''; $('prodEmpty').textContent='商品库加载失败：'+e.message; $('prodPager').innerHTML=''; return; }
  p.total=d.total||0; p.page=d.page||1; p.pages=d.pages||1; p.size=d.size||5; p.items=d.items||[]; p.loaded=true;
  $('prodTotal').textContent='共 '+p.total.toLocaleString()+' 条';
  const box=$('prodRows'); box.innerHTML='';
  if(!p.items.length){
    $('prodEmpty').style.display=''; $('prodPager').innerHTML=''; return;
  }
  $('prodEmpty').style.display='none';
  p.items.forEach(it=>{
    const tr=document.createElement('tr'); tr.className='ui-table-row-click';
    const cImg=document.createElement('td');
    const im=document.createElement('img'); im.className='ui-table-thumb'; im.src=it.image||''; im.alt=it.name||''; im.loading='lazy';
    im.onerror=()=>{ im.style.visibility='hidden'; };
    cImg.appendChild(im); tr.appendChild(cImg);
    const cName=document.createElement('td');
    const nm=document.createElement('div'); nm.className='ui-table-main'; nm.textContent=it.name||'—';
    const id=document.createElement('div'); id.className='ui-table-sub'; id.textContent=it.id||'';
    cName.appendChild(nm); cName.appendChild(id); tr.appendChild(cName);
    const cBrand=document.createElement('td'); cBrand.textContent=it.brand||'—'; tr.appendChild(cBrand);
    const cCat=document.createElement('td');
    const tag=document.createElement('span'); tag.className='ui-table-tag'; tag.textContent=it.category||'—';
    cCat.appendChild(tag); tr.appendChild(cCat);
    const cTitle=document.createElement('td'); cTitle.className='ui-table-ellipsis'; cTitle.textContent=it.title||'—'; cTitle.title=it.title||''; tr.appendChild(cTitle);
    const cAttr=document.createElement('td');
    const ac=document.createElement('span'); ac.className='ui-table-num'; ac.textContent=(it.attrCount||0)+' 项';
    cAttr.appendChild(ac); tr.appendChild(cAttr);
    tr.onclick=()=>openProduct(it.id);
    box.appendChild(tr);
  });
  renderPager('prodPager', p.page, p.pages, p.total, p.size,
    pg=>{ p.page=pg; loadProducts(); },
    sz=>{ p.size=sz; p.page=1; loadProducts(); });
}
async function openProduct(id){
  let d;
  try{ d=await fetch('/api/products/detail?id='+encodeURIComponent(id)).then(r=>r.json()); }
  catch(e){ toast('详情加载失败：'+e.message,'err'); return; }
  if(!d.found){ toast('商品不存在','err'); return; }
  renderProductDetail(d.item);
}
function renderProductDetail(it){
  const pane=prodDetailPane(); pane.innerHTML='';
  const crumb=document.createElement('div'); crumb.className='ui-crumb';
  crumb.innerHTML='<button class="ui-crumb-link" data-goto="products">商品中心</button>';
  pane.appendChild(crumb);
  const head=document.createElement('div'); head.className='prod-detail-head';
  const name=document.createElement('h3'); name.className='ui-page-title';
  name.textContent=it.name||'—'; head.appendChild(name); pane.appendChild(head);

  const grid=document.createElement('div'); grid.className='prod-detail-grid';
  const img=document.createElement('img'); img.className='prod-hero'; img.src=it.image||''; img.alt=it.name||'';
  img.onerror=()=>{ img.style.visibility='hidden'; };
  grid.appendChild(img);

  const fields=document.createElement('div'); fields.className='prod-fields';
  const fixed=[
    ['商品编码',it.id,true],['商品品名',it.name,false],
    ['品牌',it.brand,false],['类目',it.category,false],
    ['标题',it.title,false]
  ];
  fixed.forEach(([lab,val,mono])=>{
    const f=document.createElement('div'); f.className='prod-field';
    const l=document.createElement('div'); l.className='lab'; l.textContent=lab;
    const v=document.createElement('div'); v.className='val'+(mono?' mono':''); v.textContent=val||'—';
    f.appendChild(l); f.appendChild(v); fields.appendChild(f);
  });
  grid.appendChild(fields); pane.appendChild(grid);

  const sec=document.createElement('div'); sec.className='prod-section';
  const h4=document.createElement('h4');
  h4.textContent='动态属性';
  const cnt=document.createElement('span'); cnt.className='ui-table-tag'; cnt.textContent=(it.attrs||[]).length+' 项';
  h4.appendChild(cnt); sec.appendChild(h4);
  const attrs=it.attrs||[];
  if(attrs.length){
    const tb=document.createElement('table'); tb.className='ui-table';
    const thead=document.createElement('thead');
    thead.innerHTML='<tr><th>属性名</th><th>属性值</th></tr>'; tb.appendChild(thead);
    const tbody=document.createElement('tbody');
    attrs.forEach(a=>{
      const tr=document.createElement('tr');
      const td1=document.createElement('td'); td1.textContent=a.name;
      const td2=document.createElement('td'); td2.textContent=a.value;
      tr.appendChild(td1); tr.appendChild(td2); tbody.appendChild(tr);
    });
    tb.appendChild(tbody); sec.appendChild(tb);
  }else{
    const em=document.createElement('div'); em.className='ui-table-empty'; em.style.padding='20px'; em.textContent='该商品无动态属性。';
    sec.appendChild(em);
  }
  pane.appendChild(sec);
  prodListPane().style.display='none';
  pane.style.display='';
}
$('prodSearchBtn').onclick=()=>{ state.prod.q=$('prodSearch').value.trim(); state.prod.page=1; loadProducts(); };
$('prodSearch').addEventListener('keydown',e=>{ if(e.key==='Enter') $('prodSearchBtn').click(); });

// ===== 本体标准 =====
async function loadOntology(){
  const o=state.ont;
  const q=encodeURIComponent(o.q);
  const url='/api/ontology/list?page='+o.page+'&size='+o.size+'&q='+q;
  try{
    const d=await fetch(url).then(r=>r.json());
    o.total=d.total||0; o.page=d.page||1; o.pages=d.pages||1; o.size=d.size||20; o.items=d.items||[];
  }catch(e){
    $('ontList').innerHTML='<div class="kb-empty">本体列表加载失败：'+e.message+'</div>'; return;
  }
  $('ontTotal').textContent='共 '+o.total.toLocaleString()+' 条';
  $('ontPageInfo').textContent='每页 '+o.size+' 条';
  const box=$('ontList'); box.innerHTML='';
  if(!o.items.length){ box.innerHTML='<div class="kb-empty">没有匹配的本体品类。</div>'; $('ontPager').innerHTML=''; return; }
  o.items.forEach((it,idx)=>{
    const row=document.createElement('div'); row.className='ont-row';
    const line=document.createElement('div'); line.className='ont-line';
    const nm=document.createElement('span'); nm.className='ont-name'; nm.textContent=it.name||'—'; line.appendChild(nm);
    const cd=document.createElement('span'); cd.className='ont-code'; cd.textContent=it.categoryCode||it.ontologyId||'—'; line.appendChild(cd);
    const an=document.createElement('span'); an.className='ont-num'; an.textContent=(it.attrs||[]).length+' 项'; line.appendChild(an);
    const sc=document.createElement('span'); sc.className='ont-src'; sc.textContent=it.source||'—'; sc.title=it.source||''; line.appendChild(sc);
    row.appendChild(line);

    const det=document.createElement('div'); det.className='ont-detail'; det.dataset.idx=idx;
    const syns=(it.synonyms||[]).filter(Boolean);
    if(syns.length){
      const s=document.createElement('div'); s.className='ont-syn';
      s.innerHTML='<b>别名：</b>';
      s.appendChild(document.createTextNode(syns.join('、')));
      det.appendChild(s);
    }
    const attrs=it.attrs||[];
    if(attrs.length){
      const tb=document.createElement('table'); tb.className='ui-table';
      const thead=document.createElement('thead');
      thead.innerHTML='<tr><th>属性</th><th>类型</th><th>单位</th><th>可选值 / 示例</th><th>必填</th><th>备注</th></tr>';
      tb.appendChild(thead);
      const tbody=document.createElement('tbody');
      attrs.forEach(a=>{
        const tr=document.createElement('tr');
        const vals=(a.values||[]).concat(a.examples||[]);
        const cells=[a.name||'',a.type||'',a.unit||'',vals.join('、'),a.required?'是':'',a.note||''];
        cells.forEach((c,ci)=>{
          const td=document.createElement('td');
          if(ci===3 && vals.length) td.className='ui-table-accent';
          td.textContent=c; tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
      tb.appendChild(tbody); det.appendChild(tb);
    }
    const excl=it.exclusions||[];
    if(excl.length){
      const e=document.createElement('div'); e.className='ont-excl';
      e.innerHTML='<b>排除：</b>';
      e.appendChild(document.createTextNode(excl.join('；')));
      det.appendChild(e);
    }
    if(it.source){
      const src=document.createElement('div'); src.className='ont-excl';
      src.innerHTML='<b>来源：</b>';
      src.appendChild(document.createTextNode(String(it.source)));
      det.appendChild(src);
    }
    if(!det.children.length){ const em=document.createElement('div'); em.className='ont-syn'; em.textContent='该条目无扩展属性。'; det.appendChild(em); }
    row.appendChild(det);
    line.onclick=()=>det.classList.toggle('open');
    box.appendChild(row);
  });
  renderPager('ontPager', o.page, o.pages, o.total, o.size,
    p=>{ o.page=p; loadOntology(); },
    s=>{ o.size=s; o.page=1; loadOntology(); });
}
$('ontSearchBtn').onclick=()=>{ state.ont.q=$('ontSearch').value.trim(); state.ont.page=1; loadOntology(); };
$('ontSearch').addEventListener('keydown',e=>{ if(e.key==='Enter') $('ontSearchBtn').click(); });

// ===== 知识库 =====
async function loadKB(){
  try{
    const d=await fetch('/api/kb').then(r=>r.json());
    state.kb=(d.items||[]).map(x=>({id:x.id,title:x.title||'',content:x.content||''}));
    state.kbDirty=false; renderKB();
  }catch(e){ $('kbList').innerHTML='<div class="kb-empty">知识库加载失败：'+e.message+'</div>'; }
}
function renderKB(){
  const box=$('kbList'); box.innerHTML='';
  $('kbTotal').textContent='共 '+state.kb.length+' 条';
  $('kbDirtyInfo').textContent=state.kbDirty?'有未保存的改动':'';
  const pages=Math.max(1,Math.ceil(state.kb.length/state.kbSize));
  if(state.kbPage>pages) state.kbPage=pages;
  if(!state.kb.length){
    $('kbPager').innerHTML='';
    box.innerHTML='<div class="kb-empty">还没有知识条目，点「+ 新增一条」开始。</div>'; return;
  }
  const start=(state.kbPage-1)*state.kbSize;
  state.kb.slice(start,start+state.kbSize).forEach((it,li)=>{
    const i=start+li;
    const row=document.createElement('div'); row.className='kbitem';
    const head=document.createElement('div'); head.className='kbitem-head';
    const num=document.createElement('span'); num.className='kbnum'; num.textContent=i+1; head.appendChild(num);
    const title=document.createElement('input'); title.type='text'; title.className='kb-title';
    title.value=it.title; title.placeholder='条目标题，例如：营业时间';
    title.oninput=()=>{ it.title=title.value; kbMarkDirty(); };
    head.appendChild(title);
    const del=document.createElement('button'); del.className='kb-del'; del.textContent='×'; del.title='删除这条';
    del.onclick=()=>{ if(confirm('删除这条知识？记得点「保存知识库」才生效。')){ state.kb.splice(i,1); kbMarkDirty(); renderKB(); } };
    head.appendChild(del);
    row.appendChild(head);
    const content=document.createElement('textarea'); content.className='kb-content'; content.rows=2;
    content.value=it.content; content.placeholder='这条知识的具体内容，写成明确的事实';
    content.oninput=()=>{ it.content=content.value; kbMarkDirty(); };
    row.appendChild(content);
    box.appendChild(row);
  });
  renderPager('kbPager', state.kbPage, pages, state.kb.length, state.kbSize, p=>{ state.kbPage=p; renderKB(); }, s=>{ state.kbSize=s; state.kbPage=1; renderKB(); });
}
function kbMarkDirty(){ state.kbDirty=true; $('kbDirtyInfo').textContent='有未保存的改动'; }

$('kbAddBtn').onclick=()=>{
  state.kb.push({id:Date.now(),title:'',content:''});
  state.kbPage=Math.ceil(state.kb.length/state.kbSize);
  kbMarkDirty(); renderKB();
  const rows=$('kbList').querySelectorAll('.kbitem');
  const last=rows[rows.length-1]; if(last){ last.scrollIntoView({block:'nearest',behavior:'smooth'}); const inp=last.querySelector('.kb-title'); if(inp) inp.focus(); }
};
$('kbSaveBtn').onclick=async()=>{
  if(!token()){ toast('请先在右上角填写管理口令','err'); return; }
  const items=state.kb.filter(x=>x.title.trim()||x.content.trim());
  if(!items.length && state.kb.length){ toast('请至少填写一条内容完整的信息','err'); return; }
  try{
    const r=await fetch('/api/kb',{method:'POST',headers:{'Content-Type':'application/json','X-Admin-Token':token()},body:JSON.stringify({items:items})});
    const d=await r.json();
    if(r.ok){ state.kb=(d.items||[]).map(x=>({id:x.id,title:x.title||'',content:x.content||''})); state.kbDirty=false; renderKB(); toast('知识库已保存 · 访客下次提问生效','ok'); }
    else toast('保存失败：'+(d.error||r.status),'err');
  }catch(e){ toast('保存失败：'+e.message,'err'); }
};
$('kbSearchBtn').onclick=async()=>{
  const q=$('kbQuery').value.trim();
  if(!q){ toast('先输入一个问题','err'); return; }
  const box=$('kbSearchResult'); box.innerHTML='<div class="testing">检索中…</div>';
  try{
    const d=await fetch('/api/kb/search?q='+encodeURIComponent(q)).then(r=>r.json());
    if(!d.hits||!d.hits.length){ box.innerHTML='<div class="kb-empty">没有命中知识库条目，客服会按编排口径回答。</div>'; return; }
    box.innerHTML=d.hits.map(h=>
      '<div class="kb-hit"><div class="kb-hit-head"><span class="kb-hit-title">'+
      escapeHtml(h.title||('知识 '+h.id))+'</span><span class="kb-score">相关度 '+h.score+'</span></div>'+
      '<div class="kb-hit-body">'+escapeHtml(h.content)+'</div></div>'
    ).join('');
  }catch(e){ box.innerHTML='<div class="kb-empty">检索失败：'+e.message+'</div>'; }
};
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
  syncHash(view);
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
// 浏览器前进/后退与手动改 hash 都回到对应视图（pushState 触发 popstate，location.hash 触发 hashchange）
window.addEventListener('popstate', onRouteChange);
window.addEventListener('hashchange', onRouteChange);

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
// 首屏按 URL hash 定位视图；无 hash 或非法值落在默认 overview，并写入 #overview 让地址反映当前视图
showView(viewFromHash());
loadAll();
