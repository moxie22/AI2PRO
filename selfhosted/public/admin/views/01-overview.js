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
