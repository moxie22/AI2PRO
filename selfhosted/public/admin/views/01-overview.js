/* 工作台四看板渲染（规格 025） */
function dbVal(v){ return (v===null||v===undefined||v==='') ? '—' : v; }
function dbPct(v){ return (v===null||v===undefined) ? '—' : (v+'%'); }
function dbSetGauge(numId, barId, val, pct, ok){
  const n=$(numId); if(!n) return;
  n.textContent=dbVal(val);
  const bar=$(barId);
  if(bar){
    bar.style.width=(ok===null||pct===null||pct===undefined)?'0':Math.max(0,Math.min(100,pct))+'%';
    bar.className='bd-fill'+(ok===null?'':(ok?' ok':' err'));
  }
  n.className='bd-num'+(ok===null?'':(ok?' ok':' err'));
}
function dbBarList(containerId, items, total){
  const box=$(containerId); if(!box) return;
  box.innerHTML='';
  if(!items || !items.length){ box.textContent='暂无数据'; return; }
  const max=Math.max(1,...items.map(x=>x.count||0));
  items.forEach(it=>{
    const row=document.createElement('div'); row.className='bd-entry';
    const pct=total?Math.round((it.count||0)/total*100):0;
    const name=document.createElement('span'); name.className='bd-entry-name'; name.textContent=it.entry||it.name||'未知'; name.title=name.textContent;
    const track=document.createElement('div'); track.className='bd-entry-track';
    const fill=document.createElement('div'); fill.className='bd-entry-fill'; fill.style.width=((it.count||0)/max*100)+'%';
    track.appendChild(fill);
    const num=document.createElement('span'); num.className='bd-entry-num'; num.textContent=it.count==null?'—':it.count;
    const pctEl=document.createElement('span'); pctEl.className='bd-entry-pct'; pctEl.textContent=pct+'%';
    row.appendChild(name); row.appendChild(track); row.appendChild(num); row.appendChild(pctEl);
    box.appendChild(row);
  });
}
function dbTrend(points){
  const box=$('dbTrend'); if(!box) return;
  if(!points || !points.length){ box.textContent='暂无数据'; return; }
  const W=320,H=82,PAD=8;
  const vals=points.map(p=>Number(p.count)||0);
  const mx=Math.max(1,...vals);
  const n=points.length;
  const x=i=>PAD+(W-2*PAD)*(n===1?0.5:i/(n-1));
  const y=v=>H-PAD-(H-2*PAD)*(v/mx);
  const pts=vals.map((v,i)=>[x(i),y(v)]);
  const line=pts.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+' '+p[1].toFixed(1)).join(' ');
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox','0 0 '+W+' '+H);
  svg.setAttribute('preserveAspectRatio','none');
  const path=document.createElementNS(ns,'path');
  path.setAttribute('d',line); path.setAttribute('fill','none');
  path.setAttribute('stroke','var(--brand)'); path.setAttribute('stroke-width','2');
  path.setAttribute('stroke-linejoin','round'); path.setAttribute('stroke-linecap','round');
  svg.appendChild(path);
  pts.forEach((p,i)=>{
    const c=document.createElementNS(ns,'circle');
    c.setAttribute('cx',p[0].toFixed(1)); c.setAttribute('cy',p[1].toFixed(1)); c.setAttribute('r','2.6');
    c.setAttribute('fill','var(--brand)'); svg.appendChild(c);
    const t=document.createElementNS(ns,'text');
    t.setAttribute('x',p[0].toFixed(1)); t.setAttribute('y',(p[1]-7).toFixed(1));
    t.setAttribute('text-anchor','middle'); t.setAttribute('font-size','10');
    t.setAttribute('fill','var(--muted)'); t.textContent=vals[i];
    svg.appendChild(t);
  });
  box.innerHTML=''; box.appendChild(svg);
}
function renderOverview(){
  const s=state.status;
  if(!s || !s.ok) return;
  const d=s.dashboard||{};
  const u=d.users||{}, sv=d.service||{}, p=d.products||{}, o=d.orchestration||{};

  // 系统用户看板
  $('dbTodayVisitors').textContent=dbVal(u.today_visitors);
  $('dbTotalVisitors').textContent=dbVal(u.total_visitors);
  $('dbTodaySessions').textContent=dbVal(u.today_sessions);
  $('dbActiveSessions').textContent=dbVal(u.active_sessions);
  dbTrend(u.trend_7d);
  dbBarList('dbEntries',u.entries,u.total_visitors);

  // 客服中心看板
  $('dbTodayRounds').textContent=dbVal(sv.today_rounds);
  $('dbTotalRounds').textContent=dbVal(sv.total_rounds);
  const hr=sv.hit_rate;
  dbSetGauge('dbHitRate','dbHitBar',dbPct(hr),hr,(hr===null||hr===undefined)?null:(hr>=90));
  const ms=sv.avg_ms;
  const msText=(ms===null||ms===undefined)?'—':(ms>=60000?(ms/60000).toFixed(1)+' 分钟':(ms/1000).toFixed(1)+' 秒');
  const msPct=(ms===null||ms===undefined)?null:Math.min(100,ms/60000*100);
  dbSetGauge('dbAvgMs','dbMsBar',msText,msPct,(ms===null||ms===undefined)?null:(ms<=60000));
  const tc=sv.tool_calls||{};
  $('dbToolTotal').textContent=dbVal(tc.total);
  const toolItems=Object.entries(tc.by_tool||{}).map(([k,v])=>({entry:k,count:v}));
  dbBarList('dbToolBars',toolItems,tc.total);
  $('dbMissRate').textContent=dbPct(sv.miss_rate);

  // 商品中心看板
  $('dbProdTotal').textContent=dbVal(p.total);
  $('dbProdBrands').textContent=dbVal(p.brands);
  $('dbProdCats').textContent=dbVal(p.categories);
  dbSetGauge('dbImageRate','dbImageBar',dbPct(p.image_rate),p.image_rate,null);
  dbSetGauge('dbVectorRate','dbVectorBar',dbPct(p.vector_rate),p.vector_rate,null);
  $('dbOntology').textContent=dbVal(p.ontology_count);

  // 编排中心看板
  const on=s.ok && s.key_ready;
  $('dbStatus').textContent=on?'在线':'待命';
  $('dbStatus').className='bd-num '+(on?'ok':'err');
  const te=o.tools_enabled, tt=o.tools_total;
  $('dbTools').textContent=(te==null||tt==null)?'—':(te+'/'+tt);
  const toolsBar=$('dbToolsBar');
  if(toolsBar){ toolsBar.style.width=((te==null||tt==null||!tt)?0:(te/tt*100))+'%'; toolsBar.className='bd-fill'; }
  const cd=o.config_done, ct=o.config_total;
  const cpct=(cd==null||ct==null)?null:Math.round(cd/ct*100);
  dbSetGauge('dbConfig','dbConfigBar',(cpct===null?'—':cd+'/'+ct),cpct,null);
  $('dbKbCount').textContent=dbVal(o.kb_count);
  $('dbDocCount').textContent=dbVal(o.doc_count);
  $('dbDocParsed').textContent=dbVal(o.doc_parsed);

  // 系统状态：运行时长由 tick 每秒刷新
  uptimeBase=s.uptime; uptimeAt=Date.now();
  $('dbUptime').textContent=fmtUptime(s.uptime);
  const dot=$('dbModelDot'); dot.className='bd-dot '+(on?'ok':'err');
  $('dbModelText').textContent=on?'就绪':'未就绪';
  $('dbUpdated').textContent=dbVal(s.config && s.config.updated_at);
}
