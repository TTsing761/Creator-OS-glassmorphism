const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = n => n==null ? '-' : (n>=10000 ? (n/10000).toFixed(1)+'w' : String(n));
let currentFmt = 'csv';

function toast(msg){const el=$('#toast');el.textContent=msg;el.classList.add('show');clearTimeout(el._t);el._t=setTimeout(()=>el.classList.remove('show'),2600);}
async function api(path,opts={}){const r=await fetch(path,opts);if(!r.ok){let m=r.statusText;try{m=(await r.json()).detail||m}catch{}throw new Error(m)}return r.json();}

$('#fmtTabs').onclick = e => {
  const b=e.target.closest('.tab'); if(!b) return;
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));
  b.classList.add('active'); currentFmt=b.dataset.fmt;
  $('#libContent').placeholder = currentFmt==='csv'
    ? 'CSV 示例（支持中文表头）：\n标题,播放量,点赞,评论,标签\n上班上多了反而赚不到钱,1280000,96000,8000,知识分享'
    : currentFmt==='json'
    ? 'JSON 数组：[{"title":"...","views":1000,"likes":100,"tags":["知识分享"]}]'
    : '每行一条：标题 | 链接 | 作者 | 点赞数';
};

async function importData(){
  const btn=$('#importBtn'); btn.disabled=true; btn.textContent='分析中…';
  try{
    const r=await api('/api/libraries',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      name:$('#libName').value||'未命名选题库', creator:$('#libCreator').value.trim(),
      format:currentFmt, content:$('#libContent').value, use_llm:$('#useLlm').checked,
    })});
    render(r); toast(`已分析 ${r.n_items} 条内容`);
  }catch(e){toast('导入失败：'+e.message)}
  btn.disabled=false; btn.textContent='导入并分析';
}
$('#importBtn').onclick=importData;

$('#seedBtn').onclick=async()=>{
  const b=$('#seedBtn');b.disabled=true;b.textContent='加载中…';
  try{ render(await api('/api/libraries/seed',{method:'POST'})); toast('演示选题库已加载'); }
  catch(e){toast('失败：'+e.message)}
  b.disabled=false;b.textContent='加载演示数据';
};

function render(d){
  $('#empty').classList.add('hidden'); $('#dashboard').classList.remove('hidden');
  const rp=d.report;
  document.title=`${d.name} · 选题库`;
  $('#libTitle').textContent=d.name;
  $('#libMeta').textContent=`${rp.n_items} 条内容 · ${d.creator||'未指定创作者'} · ${new Date(rp.created_at).toLocaleString('zh-CN')}`;
  const badge=$('#modeBadge');
  badge.textContent = rp.mode==='llm' ? `AI · ${rp.model}` : '规则版';
  badge.classList.toggle('llm', rp.mode==='llm');

  const tiers=rp.tier_distribution||{};
  const views=(d.items||[]).reduce((a,i)=>a+(i.views||0),0);
  const avgEng=(rp.analyses||[]).reduce((a,x)=>a+x.engagement_score,0)/Math.max(1,rp.n_items);
  $('#kpis').innerHTML=`
    <div class="kpi"><div class="v">${rp.n_items}</div><div class="l">分析内容数</div></div>
    <div class="kpi"><div class="v">${fmt(views)}</div><div class="l">累计播放量</div></div>
    <div class="kpi"><div class="v">${tiers['爆款']||0}</div><div class="l">爆款内容</div></div>
    <div class="kpi"><div class="v">${avgEng.toFixed(1)}</div><div class="l">平均互动率</div></div>`;
  $('#suggestions').innerHTML=(rp.suggestions||[]).map(s=>`<li>${esc(s)}</li>`).join('');

  drawBars($('#hookChart'), rp.hook_distribution||{}, ['#c99a3f','#6b7c8a','#7f8a63','#a89478','#b0684f','#8a8073','#9aa39a','#c4b59a']);
  drawBars($('#topicChart'), rp.topic_distribution||{}, ['#c99a3f','#6b7c8a','#7f8a63','#a89478','#b0684f','#8a8073','#9aa39a','#c4b59a']);

  drawScatter($('#scatterChart'), rp.scatter||[]);

  $('#comparison').innerHTML = (rp.comparison||[]).length
    ? `<table><thead><tr><th>对比维度</th><th>爆款</th><th>普通</th><th>差异</th><th>洞察</th></tr></thead><tbody>`+
      rp.comparison.map(c=>`<tr><td>${esc(c.dimension)}</td><td>${esc(c.viral_value)}</td><td>${esc(c.normal_value)}</td><td>${esc(c.delta)}</td><td>${esc(c.insight)}</td></tr>`).join('')+`</tbody></table>`
    : '<p class="muted">样本中爆款与普通内容数量不足，无法对比。建议导入至少各 2 条。</p>';

  $('#topItems').innerHTML = `<table><thead><tr><th>#</th><th>标题</th><th>平台</th><th>播放</th><th>互动率</th><th>Hook</th></tr></thead><tbody>`+
    (rp.top_items||[]).map((t,i)=>`<tr><td>${i+1}</td><td>${esc(t.title)}</td><td>${esc(t.platform)}</td><td>${fmt(t.views)}</td><td>${t.engagement.toFixed(1)}%</td><td><span class="tag">${esc(t.hook)}</span></td></tr>`).join('')+`</tbody></table>`;

  const p=rp.profile||{};
  $('#portraitName').textContent = `画像 · ${esc(p.name||'')}`;
  $('#portraitBody').innerHTML=`
    <div class="kpis" style="grid-template-columns:repeat(2,1fr);margin-bottom:14px">
      <div class="kpi"><div class="v" style="font-size:16px">${esc(p.niche||'-')}</div><div class="l">领域定位</div></div>
      <div class="kpi"><div class="v">${esc(p.consistency_score||0)}%</div><div class="l">风格一致性</div></div>
    </div>
    <p class="muted">${esc(p.tone_summary||'')}</p>
    ${p.ai_portrait?`<p class="muted" style="margin-top:10px">${esc(p.ai_portrait)}</p>`:''}
    <h3 style="margin-top:16px">代表性 Hook</h3>
    ${(p.signature_hooks||[]).map(h=>`<li><strong>${esc(h.type)}</strong> ×${esc(h.count)} — ${esc(h.why)}</li>`).join('')}
    <h3 style="margin-top:16px">最佳选题方向</h3>
    ${(p.best_topics||[]).map(t=>`<li><strong>${esc(t.topic)}</strong> — ${esc(t.evidence)}</li>`).join('')}`;

  $('#analysisList').innerHTML=(rp.analyses||[]).map(a=>`
    <div style="padding:10px 0;border-bottom:1px solid #f0f1f4">
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:4px">
        <span class="tag ${a.virality_tier==='爆款'?'hot':a.virality_tier==='潜力'?'potential':'normal'}">${esc(a.virality_tier)}</span>
        <strong style="font-size:12px">${esc(a.subtopic||a.item_id)}</strong>
      </div>
      <p class="muted" style="font-size:12px">${esc(a.hook_type)} · ${esc(a.topic_category)} · 可复制性 ${a.replicability}/10 · 互动 ${a.engagement_score.toFixed(1)}</p>
      <p class="muted" style="font-size:11px;margin-top:3px">${esc(a.why_it_works)}</p>
    </div>`).join('');

  $('#disclaimer').textContent=rp.disclaimer||'';
}

function drawBars(host,obj,colors){
  const entries=Object.entries(obj).sort((a,b)=>b[1]-a[1]);
  if(!entries.length){host.innerHTML='<p class="muted">暂无数据</p>';return}
  const max=Math.max(...entries.map(e=>e[1]),1);
  host.innerHTML=entries.map(([k,v],i)=>`<div class="bar-row">
    <div class="bar-label">${esc(k)}</div>
    <div class="bar-track"><div class="bar-fill" style="width:${v/max*100}%;background:${colors[i%colors.length]}"></div></div>
    <div class="bar-val">${v}</div></div>`).join('');
}

function drawScatter(host,items){  if(!items.length){host.innerHTML='<p class="muted">暂无数据</p>';return}
  const W=660,H=280,pad={l:52,r:20,t:20,b:44};
  const maxV=Math.max(...items.map(x=>x.views),1);
  const maxE=Math.max(...items.map(x=>x.engagement),1);
  const x=v=>pad.l+(v/maxV)*(W-pad.l-pad.r);
  const y=e=>H-pad.b-(e/maxE)*(H-pad.t-pad.b);
  const grid=[0,.25,.5,.75,1].map(f=>`<line x1="${pad.l}" y1="${y(maxE*f)}" x2="${W-pad.r}" y2="${y(maxE*f)}" stroke="#eceef2" stroke-width="1"/><text x="${pad.l-8}" y="${y(maxE*f)}" text-anchor="end" dominant-baseline="central" font-size="10" fill="#98a1b0">${(maxE*f).toFixed(1)}</text>`).join('');
  const dots=items.map(it=>{
    const color=it.tier==='爆款'?'#b0684f':it.tier==='潜力'?'#c99a3f':'#6b7c8a';
    return `<circle cx="${x(it.views)}" cy="${y(it.engagement)}" r="6" fill="${color}" fill-opacity=".65" stroke="${color}" stroke-width="1"><title>${esc(it.title)} · ${fmt(it.views)} 播放 · ${it.engagement}%</title></circle>`;
  }).join('');
  host.innerHTML=`<div class="scatter"><svg viewBox="0 0 ${W} ${H}">
    ${grid}
    <line x1="${pad.l}" y1="${H-pad.b}" x2="${W-pad.r}" y2="${H-pad.b}" stroke="#e6e8ec"/>
    ${dots}
    <text x="${(W+pad.l)/2}" y="${H-8}" text-anchor="middle" font-size="10" fill="#98a1b0">播放量</text>
    <text x="12" y="${H/2}" text-anchor="middle" font-size="10" fill="#98a1b0" transform="rotate(-90 12 ${H/2})">互动率 %</text>
    <text x="${W-pad.r}" y="${H-6}" text-anchor="end" font-size="10" fill="#98a1b0">${fmt(maxV)}</text>
  </svg></div>`;
}

// Deep link: /library/<id> opens an existing library; a bare /library keeps the
// import form. Without this the gallery's "打开选题看板" always landed on empty.
const deepLinkId = (location.pathname.match(/^\/library\/([^/]+)/) || [])[1];
if(deepLinkId){
  api('/api/libraries/'+encodeURIComponent(deepLinkId))
    .then(render)
    .catch(e=>toast('加载失败：'+e.message));
}
