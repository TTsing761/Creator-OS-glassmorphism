const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = n => n==null?'0':Number(n)>=10000?(Number(n)/10000).toFixed(1)+'w':String(n);
// Engagement may be absent on datasets saved before it was serialized; derive it.
const engOf = e => {
  if(!e) return null;
  if(typeof e.engagement_rate==='number') return e.engagement_rate;
  const v=Number(e.views)||0;
  if(!v) return 0;
  return Math.min(100,((Number(e.likes)||0)+(Number(e.comments)||0)+(Number(e.shares)||0)+(Number(e.collects)||0))/v*100);
};

const APP = { tab:'dashboard', cat:'all', chip:'all', seg:'overview',
  metrics:[], videos:[], libraries:[], datasets:[], search:'' };

function toast(m){const t=$('#toast');t.textContent=m;t.classList.add('show');clearTimeout(t._t);t._t=setTimeout(()=>t.classList.remove('show'),2500)}
async function api(p,o={}){const r=await fetch(p,o);if(!r.ok){let m=r.statusText;try{m=(await r.json()).detail||m}catch{}throw new Error(m)}return r.json()}

// ---------- boot ----------
async function boot(){
  APP.health=await api('/api/health').catch(()=>null);
  const sb=$('#sbAnalyze');
  if(sb) sb.onclick=()=>document.querySelector('.tab[data-tab="videos"]').click();
  await Promise.all([loadMetrics(),loadVideos(),loadLibraries()]);
  render();
  toast('欢迎回来 · 内容馆已就绪');
}

async function loadMetrics(){
  const ds=await api('/api/metrics/datasets').catch(()=>[]);
  APP.datasets=ds;
  if(ds.length){
    const full=await api('/api/metrics/datasets/'+ds[0].dataset_id).catch(()=>null);
    APP.metrics=full?.entries||[];
  }
}
async function loadVideos(){APP.videos=await api('/api/videos').catch(()=>[])}
async function loadLibraries(){APP.libraries=await api('/api/libraries').catch(()=>[])}

// ---------- item model ----------
// Relative tiering: absolute thresholds don't transfer across accounts/platforms,
// so grade against this dataset's own quartiles (same idea as the topic library).
function tierCuts(){
  const rates=APP.metrics.map(engOf).filter(v=>typeof v==='number').sort((a,b)=>a-b);
  if(rates.length<4) return {hi:8,lo:4};
  const at=p=>rates[Math.min(rates.length-1,Math.floor(rates.length*p))];
  return {hi:at(0.75),lo:at(0.25)};
}
function allItems(){
  const {hi,lo}=tierCuts();
  const m=APP.metrics.map(e=>{const eng=engOf(e);return{kind:'metrics',id:e.entry_id,title:e.title,platform:e.platform,
    date:e.publish_date,views:e.views,likes:e.likes,eng,tags:e.tags||[],
    status:(eng??0)>=hi?'爆款':(eng??0)>=lo?'潜力':'常态',raw:e}});
  const v=APP.videos.map(x=>({kind:'videos',id:x.video_id,title:x.topic||x.filename,platform:'视频分析',
    date:x.generated_at,views:null,likes:null,eng:null,
    tags:[x.analyzer==='builtin'?'实测':'模拟'],status:'已分析',raw:x}));
  const l=APP.libraries.map(x=>({kind:'library',id:x.library_id,title:x.name,platform:'选题库',
    date:x.created_at,views:null,likes:null,eng:null,
    tags:x.creator?[x.creator]:[],status:'选题库',raw:x}));
  if(APP.tab==='metrics') return m;
  if(APP.tab==='videos') return v;
  if(APP.tab==='library') return l;
  return [...m,...v,...l];
}

function filtered(){
  let items=allItems();
  if(APP.cat!=='all'&&APP.cat!=='week'&&APP.cat!=='top'&&APP.cat!=='analyzed'){
    items=items.filter(i=>i.platform===APP.cat);
  }
  if(APP.cat==='week'){
    const cutoff=Date.now()-7*86400000;
    items=items.filter(i=>!i.date||new Date(i.date).getTime()>cutoff);
  }
  if(APP.cat==='top') items=items.filter(i=>i.status==='爆款');
  if(APP.cat==='analyzed') items=items.filter(i=>i.kind!=='metrics');
  if(APP.chip==='week') items=items.filter(i=>!i.date||new Date(i.date).getTime()>Date.now()-7*86400000);
  if(APP.chip==='story') items=items.filter(i=>i.kind==='videos'||i.kind==='library');
  if(APP.chip==='none') items=items.filter(i=>i.kind==='metrics');
  if(APP.search) items=items.filter(i=>(i.title+' '+(i.tags||[]).join(' ')).toLowerCase().includes(APP.search));
  return items.sort((a,b)=>(b.views||0)-(a.views||0));
}

// ---------- render ----------
function render(){
  const items=filtered();
  const titles={
    dashboard:['创作者中心','今日概览 · 全部数据来自本地'],
    metrics:['流量数据','各平台作品表现'],
    videos:['视频分析','已拆解的作品与报告'],
    library:['选题库','爆款方向与 Hook 归纳'],
    agent:['Agent 工作流','只读本地数据，结果可追溯'],
    settings:['设置','模型接口与偏好']};
  $('#collectionTitle').textContent=titles[APP.tab][0];
  $('#collectionMeta').textContent=titles[APP.tab][1];

  const totalViews=APP.metrics.reduce((a,e)=>a+e.views,0);
  const totalLikes=APP.metrics.reduce((a,e)=>a+e.likes,0);
  const hot=APP.metrics.filter(e=>(engOf(e)??0)>=tierCuts().hi).length;

  const set=(id,v)=>{const el=$('#'+id); if(el) el.textContent=v;};
  set('segCount1',items.length); set('segCount2',APP.metrics.length);
  set('segCount3',APP.videos.length); set('segCount4',APP.libraries.length);
  set('rcAll',allItems().length);
  set('rcWeek',APP.metrics.filter(e=>!e.publish_date||new Date(e.publish_date).getTime()>Date.now()-7*86400000).length);
  set('rcTop',hot);
  set('rcDy',APP.metrics.filter(e=>e.platform==='抖音').length);
  set('rcXhs',APP.metrics.filter(e=>e.platform==='小红书').length);
  set('rcBili',APP.metrics.filter(e=>e.platform==='B站').length);
  set('rcHot',hot); set('rcAna',APP.videos.length);
  set('tabBadgeMetrics',APP.metrics.length);

  const sr=$('#statRow');
  if(sr) sr.innerHTML=`
    <div class="stat-mini"><strong class="num">${items.length}</strong><span>COLLECTED</span></div>
    <div class="stat-mini"><strong class="num">${num(totalViews)}</strong><span>VIEWS</span></div>
    <div class="stat-mini"><strong class="num">${hot}</strong><span>HOT</span></div>
    <div class="stat-mini"><strong class="num">${num(totalLikes)}</strong><span>LIKES</span></div>`;

  const isList=['metrics','videos','library'].includes(APP.tab);
  $('#filterBar').classList.toggle('hidden',!isList);
  $('#chips').classList.add('hidden');

  if(APP.tab==='settings'){ renderSettings(); return; }
  if(APP.tab==='agent'){ renderAgents(); return; }
  if(APP.tab==='dashboard'){ renderWorkbench(); return; }

  const grid=$('#cardGrid');
  grid.className='cards';
  $('#emptyState').classList.add('hidden');
  if(!items.length){
    grid.innerHTML='<p style="color:#9C9C9C;font-size:12px">没有匹配的内容。</p>';
    return;
  }
  grid.innerHTML=items.map((it,i)=>cardHTML(it,i)).join('');
  grid.querySelectorAll('.card').forEach((el,idx)=>el.onclick=()=>openDrawer(items[idx]));
}

function cardHTML(it,i){
  const glyphMap={'抖音':'抖','小红书':'红','B站':'B'};
  const gcls=it.kind==='videos'?'g-video':it.kind==='library'?'g-lib'
    :it.platform==='抖音'?'g-dy':it.platform==='小红书'?'g-xhs':'g-bili';
  const glyph=it.kind==='videos'?'视':it.kind==='library'?'选':(glyphMap[it.platform]||'·');
  const tagClass=it.status==='爆款'?'hot':it.status==='已分析'?'gold':'';
  const metrics=it.kind==='metrics'
    ? `<span>播放 <b>${num(it.views)}</b></span><span>互动 <b>${(it.eng??0).toFixed(1)}%</b></span>`
    : it.kind==='videos' ? `<span>时长 <b>${Math.round(it.raw.duration_sec||0)}s</b></span><span>${esc(it.raw.analyzer||'')}</span>`
    : `<span>样本 <b>${it.raw.n_items||0}</b></span><span>${esc(it.raw.mode||'')}</span>`;
  return `<article class="card">
    <div class="card-top">
      <span class="glyph ${gcls}">${glyph}</span>
      <span class="card-tag ${tagClass}">${esc(it.status)}</span>
      <span class="card-status">${esc(it.platform)}</span>
    </div>
    <h3>${esc(it.title||'未命名')}</h3>
    <div class="sub">${it.date?esc(String(it.date).slice(0,10)):'本地内容'}</div>
    <div class="card-foot"><div class="card-metrics">${metrics}</div>
      <div class="card-labels">${(it.tags||[]).slice(0,2).map(t=>`<span>${esc(t)}</span>`).join('')}</div></div>
  </article>`;
}

// ---------- bento dashboard ----------
function sparkline(values,w=70,h=20){
  const v=values.filter(x=>x!=null);
  if(v.length<2) return '';
  const max=Math.max(...v), min=Math.min(...v), span=(max-min)||1;
  const pts=v.map((x,i)=>`${((i/(v.length-1))*w).toFixed(1)},${(h-((x-min)/span)*(h-4)-2).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" style="width:${w}px;height:${h}px">
    <polyline points="${pts}" fill="none" stroke="#E87555" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" opacity=".8"/></svg>`;
}

function aggOf(list){
  const views=list.reduce((a,e)=>a+(e.views||0),0);
  const inter=list.reduce((a,e)=>a+(e.likes||0)+(e.comments||0)+(e.shares||0)+(e.collects||0),0);
  const fans=list.reduce((a,e)=>a+(e.followers_gained||0),0);
  return {views,inter,fans,eng:views?inter/views*100:0,n:list.length};
}

function kpiCard(label,value,cur,prev,icSvg,note,spark){
  let d=null;
  if(prev!==undefined&&prev!==null&&prev>0) d=(cur-prev)/prev*100;
  const dHtml=d==null?'':`<span class="kpi-delta ${d>=0?'up':'down'}">${d>=0?'▲':'▼'} ${Math.abs(d).toFixed(1)}%</span>`;
  return `<section class="be be-kpi">
    <div>
      <div class="kpi-top"><span class="kpi-label">${label}</span><span class="kpi-ic">${icSvg}</span></div>
      <div class="kpi-val num">${value}</div>
    </div>
    <div class="kpi-foot">${dHtml}${spark||''}<span class="kpi-note">${note}</span></div>
  </section>`;
}

const IC={
  play:'<svg viewBox="0 0 16 16"><path d="M5 3.5l7 4.5-7 4.5z"/></svg>',
  heart:'<svg viewBox="0 0 16 16"><path d="M8 13s-5-3.2-5-6.2A2.8 2.8 0 0 1 8 5a2.8 2.8 0 0 1 5 1.8C13 9.8 8 13 8 13z"/></svg>',
  users:'<svg viewBox="0 0 16 16"><circle cx="6" cy="6" r="2.3"/><path d="M2.5 12.5c.4-2 1.8-3 3.5-3s3.1 1 3.5 3"/><path d="M11 5.2a2 2 0 0 1 0 3.6"/></svg>',
  add:'<svg viewBox="0 0 16 16"><path d="M8 3v10M3 8h10"/></svg>'
};

function renderWorkbench(){
  const grid=$('#cardGrid');
  grid.className='bento';
  $('#emptyState').classList.add('hidden');

  const list=APP.metrics;
  const now=new Date(), day=86400000;
  const hour=now.getHours();
  const greet=hour<6?'夜深了':hour<11?'早上好':hour<14?'中午好':hour<18?'下午好':'晚上好';
  const dstr=`${now.getMonth()+1} 月 ${now.getDate()} 日`;

  const recent=list.filter(e=>e.publish_date&&(now-new Date(e.publish_date))<=7*day);
  const prev=list.filter(e=>e.publish_date&&(now-new Date(e.publish_date))>7*day&&(now-new Date(e.publish_date))<=14*day);
  const cur=aggOf(recent), old=aggOf(prev), all=aggOf(list);

  const days=new Map();
  list.forEach(e=>{
    const d=(e.publish_date||'').slice(0,10); if(!d) return;
    const row=days.get(d)||{}; row[e.platform]=(row[e.platform]||0)+(e.views||0);
    days.set(d,row);
  });
  const dates=[...days.keys()].sort();
  const last7=dates.slice(-7).map(d=>Object.values(days.get(d)).reduce((a,b)=>a+b,0));

  const plats={};
  list.forEach(e=>{
    const k=e.platform||'其他';
    plats[k]=plats[k]||{v:0,i:0,n:0};
    plats[k].v+=e.views||0;
    plats[k].i+=(e.likes||0)+(e.comments||0)+(e.shares||0)+(e.collects||0);
    plats[k].n++;
  });
  const platTotal=Object.values(plats).reduce((a,x)=>a+x.v,0)||1;
  const top=[...list].sort((a,b)=>(b.views||0)-(a.views||0)).slice(0,5);
  const vids=[...APP.videos].sort((a,b)=>String(b.generated_at||'').localeCompare(String(a.generated_at||''))).slice(0,2);
  const goal=5, done=cur.n;

  grid.innerHTML=`
    <section class="be be-hero">
      <div>
        <h2>${greet}，<br>今天也要好好创作</h2>
        <p class="lead">${dstr} · 已收录 ${list.length} 条作品，${APP.videos.length} 条视频完成拆解</p>
      </div>
      <div class="hero-goal">
        <div class="gl"><span>本周发布目标</span><b class="num">${done} / ${goal}</b></div>
        <div class="bar"><i style="width:${Math.min(100,done/goal*100).toFixed(0)}%"></i></div>
      </div>
      <div class="hero-quick">
        <button class="qb" data-go="videos"><i><svg viewBox="0 0 16 16"><rect x="2.5" y="4" width="11" height="8" rx="2.4"/><path d="M6.6 6.4l3.4 1.8-3.4 1.8z"/></svg></i>分析视频</button>
        <button class="qb" data-go="metrics"><i><svg viewBox="0 0 16 16"><path d="M2.5 12l3.5-4 2.5 2.5L11 5l2.5 2.5"/><path d="M2.5 14h11"/></svg></i>流量数据</button>
        <button class="qb" data-go="library"><i><svg viewBox="0 0 16 16"><path d="M8 2.6a4 4 0 0 0-2.4 7.2c.5.4.8 1 .8 1.6v.5h3.2v-.5c0-.6.3-1.2.8-1.6A4 4 0 0 0 8 2.6z"/><path d="M6.9 13.4h2.2"/></svg></i>选题库</button>
        <button class="qb" data-go="agent"><i><svg viewBox="0 0 16 16"><path d="M8 2.4l1.3 3.4 3.5 1.2-3.5 1.3L8 11.6 6.7 8.3 3.2 7l3.5-1.2z"/></svg></i>Agent</button>
      </div>
    </section>

    ${kpiCard('总播放',num(all.views),cur.views,old.views,IC.play,'近 7 天 vs 前 7 天',sparkline(last7))}
    ${kpiCard('平均互动率',all.eng.toFixed(1)+'%',cur.eng,old.eng,IC.heart,'互动 / 播放')}
    ${kpiCard('涨粉',(all.fans>=0?'+':'')+num(all.fans),cur.fans,old.fans,IC.users,'全周期累计')}
    ${kpiCard('本周新增',done,cur.n,old.n,IC.add,'近 7 天发布')}

    <section class="be be-trend">
      <div class="be-head">
        <div><h3>播放趋势</h3><span class="sub">按平台拆分 · 缺数据处断线</span></div>
        <div class="range" id="beRange">
          <button data-r="d" class="active">Daily</button><button data-r="w">Weekly</button>
        </div>
      </div>
      <div class="chart-wrap" id="beTrend"></div>
      <div class="legend" id="beLegend"></div>
    </section>

    <section class="be be-chat">
      <div class="chat-glow"></div>
      <div class="chat-head">
        <span class="chat-pill"><svg viewBox="0 0 16 16"><path d="M8 2.6l1.2 3.2 3.3 1.1-3.3 1.2L8 11.3 6.8 8.1 3.5 6.9l3.3-1.1z"/></svg>AI 助手</span>
        <span class="chat-mode">${(APP.health&&APP.health.llm&&APP.health.llm.configured)?'模型已接入':'规则模式'}</span>
      </div>
      <div class="chat-msgs" id="chatMsgs"></div>
      <div class="chat-sugg" id="chatSugg">
        <button data-q="本周表现如何">本周表现</button>
        <button data-q="哪条最好">最好的一条</button>
        <button data-q="平台对比">平台对比</button>
      </div>
      <form class="chat-input" id="chatForm">
        <input id="chatInput" placeholder="问问你的数据…" autocomplete="off">
        <button class="chat-send" type="submit" aria-label="发送"><svg viewBox="0 0 16 16"><path d="M3 8h9M8.5 4.5L12 8l-3.5 3.5"/></svg></button>
      </form>
    </section>

    <section class="be be-donut">
      <div class="be-head"><h3>平台占比</h3><span class="r">按播放量</span></div>
      <div class="donut-wrap">
        <div id="beDonut"></div>
        <div class="donut-legend" id="beDonutLegend"></div>
      </div>
    </section>

    <section class="be be-top">
      <div class="be-head"><h3>热门内容</h3><span class="r">Top 5</span></div>
      <div class="top-list">
        ${top.map((e,i)=>`<div class="top-row"><span class="i num">${i+1}</span>
          <span class="t">${esc(e.title||'未命名')}</span>
          <span class="v num">${num(e.views)}<em class="m">${(engOf(e)||0).toFixed(1)}%</em></span></div>`).join('')}
      </div>
    </section>

    <section class="be be-recent">
      <div class="be-head"><h3>最近分析</h3><span class="r">视频</span></div>
      <div class="rec-list">
        ${vids.length?vids.map(v=>`<a class="rec-item" href="/report/${encodeURIComponent(v.video_id)}" target="_blank">
          <span class="rec-thumb"><svg viewBox="0 0 16 16"><rect x="2.8" y="4" width="10.4" height="8" rx="2"/><path d="M6.8 6.5l3 1.7-3 1.7z"/></svg></span>
          <span class="rec-txt"><strong>${esc(v.topic||v.filename||'未命名')}</strong>
            <em>${v.analyzer==='builtin'?'实测':'模拟'} · ${Math.round(v.duration_sec||0)}s</em></span></a>`).join('')
        : '<p class="sub" style="font-size:11px;color:#9C9C9C">还没有分析过视频</p>'}
      </div>
    </section>`;

  requestAnimationFrame(()=>drawTrend(dates,days,APP.range||'d'));
  drawDonut(plats,platTotal);
  renderChat();

  grid.querySelectorAll('[data-go]').forEach(el=>el.onclick=()=>{
    const btn=document.querySelector(`.tab[data-tab="${el.dataset.go}"]`); if(btn) btn.click();
  });
  const rng=$('#beRange');
  if(rng) rng.onclick=e=>{
    const b=e.target.closest('button'); if(!b) return;
    rng.querySelectorAll('button').forEach(x=>x.classList.toggle('active',x===b));
    APP.range=b.dataset.r;
    drawTrend(dates,days,APP.range);
  };
  const form=$('#chatForm');
  if(form) form.onsubmit=e=>{e.preventDefault(); const q=$('#chatInput').value.trim(); if(!q) return;
    $('#chatInput').value=''; sendChat(q);};
  const sg=$('#chatSugg');
  if(sg) sg.onclick=e=>{const b=e.target.closest('button'); if(b) sendChat(b.dataset.q);};
}

function drawTrend(dates,days,mode){
  const host=$('#beTrend'); if(!host) return;
  if(dates.length<2){ host.innerHTML='<p class="sub" style="font-size:11px;color:#9C9C9C">数据点不足两个日期</p>';
    $('#beLegend').innerHTML=''; return; }

  let labels=dates, series={};
  if(mode==='w'){
    const weeks={};
    dates.forEach(d=>{
      const dt=new Date(d+'T00:00:00');
      const monday=new Date(dt.getTime()-((dt.getDay()+6)%7)*86400000);
      const key=monday.toISOString().slice(0,10);
      weeks[key]=weeks[key]||{};
      Object.entries(days.get(d)).forEach(([pl,v])=>{weeks[key][pl]=(weeks[key][pl]||0)+v;});
    });
    labels=Object.keys(weeks).sort();
    series=weeks;
  }else{
    dates.forEach(d=>series[d]=days.get(d));
  }

  const plats=[...new Set(APP.metrics.map(e=>e.platform))];
  const colors={'抖音':'#292929','小红书':'#E87555','B站':'#8FA3B8'};
  const data=plats.map(pl=>({name:pl,color:colors[pl]||'#9C9C9C',
    values:labels.map(l=>series[l][pl]??null)}));

  const W=Math.max(360,Math.round(host.clientWidth||620)), H=Math.max(96,Math.round((host.clientHeight||190)-18));
  const pad={l:40,r:8,t:10,b:20};
  const maxV=Math.max(1,...data.flatMap(s=>s.values.filter(v=>v!=null)));
  const x=i=>pad.l+(i/(labels.length-1))*(W-pad.l-pad.r);
  const y=v=>H-pad.b-(v/maxV)*(H-pad.t-pad.b);

  const grid=[0,.5,1].map(f=>`<line x1="${pad.l}" y1="${y(maxV*f)}" x2="${W-pad.r}" y2="${y(maxV*f)}" stroke="#F0F0F0"/>
    <text x="${pad.l-6}" y="${y(maxV*f)}" text-anchor="end" dominant-baseline="central" font-size="9" fill="#B8B8B8">${num(Math.round(maxV*f))}</text>`).join('');

  const lines=data.map(sr=>{
    const runs=[];let cur=[];
    sr.values.forEach((v,i)=>{if(v==null){if(cur.length)runs.push(cur);cur=[];}else cur.push(i);});
    if(cur.length)runs.push(cur);
    return runs.map(run=>run.length===1
      ? `<circle cx="${x(run[0])}" cy="${y(sr.values[run[0]])}" r="2.5" fill="${sr.color}"/>`
      : `<polyline points="${run.map(i=>`${x(i)},${y(sr.values[i])}`).join(' ')}" fill="none" stroke="${sr.color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>`).join('')
      + sr.values.map((v,i)=>v==null?'':`<circle cx="${x(i)}" cy="${y(v)}" r="2.4" fill="#fff" stroke="${sr.color}" stroke-width="1.6"><title>${esc(sr.name)} · ${labels[i]} · ${num(v)}</title></circle>`).join('');
  }).join('');

  const step=Math.max(1,Math.ceil(labels.length/6));
  const xs=labels.map((d,i)=>{
    if(!(i%step===0||i===labels.length-1)) return '';
    const anchor=i===0?'start':(i===labels.length-1?'end':'middle');
    return `<text x="${x(i)}" y="${H-4}" text-anchor="${anchor}" font-size="9" fill="#B8B8B8">${d.slice(5)}</text>`;
  }).join('');

  host.innerHTML=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="height:${H}px">${grid}${lines}${xs}</svg>`;
  $('#beLegend').innerHTML=data.map(sr=>`<span><i style="background:${sr.color}"></i>${esc(sr.name)}</span>`).join('');
}

function drawDonut(plats,total){
  const host=$('#beDonut'); if(!host) return;
  const entries=Object.entries(plats).sort((a,b)=>b[1].v-a[1].v);
  const colors=['#292929','#E87555','#8FA3B8','#C9A227'];
  const R=42, C=2*Math.PI*R;
  let offset=0;
  const segs=entries.map(([pl,d],i)=>{
    const frac=d.v/total, len=frac*C, dash=`${len} ${C-len}`;
    const el=`<circle cx="59" cy="59" r="${R}" fill="none" stroke="${colors[i%colors.length]}"
      stroke-width="14" stroke-dasharray="${dash}" stroke-dashoffset="${-offset}"
      transform="rotate(-90 59 59)"><title>${esc(pl)} · ${num(d.v)}</title></circle>`;
    offset+=len; return el;
  }).join('');
  host.innerHTML=`<svg viewBox="0 0 118 118" style="width:118px;height:118px">
    <circle cx="59" cy="59" r="${R}" fill="none" stroke="#F4F4F3" stroke-width="14"/>${segs}</svg>`;
  $('#beDonutLegend').innerHTML=entries.map(([pl,d],i)=>
    `<div class="dl-row"><i style="background:${colors[i%colors.length]}"></i>${esc(pl)}
      <b>${(d.v/total*100).toFixed(0)}%</b></div>`).join('');
}

// ---------- AI chat (rule mode, local data only) ----------
function pushChat(role,html){ (APP.chat=APP.chat||[]).push({role,html,time:Date.now()}); }

function renderChat(){
  const box=$('#chatMsgs'); if(!box) return;
  if(!APP.chat||!APP.chat.length){
    pushChat('bot','你好，我是这个工作台的助手。我可以读你本地的流量、选题库和视频分析结果——问我「本周表现」「最好的一条」「平台对比」。');
  }
  box.innerHTML=APP.chat.map(m=>{
    const t=m.time?new Date(m.time).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false}):'';
    return `<div class="msg ${m.role==='me'?'me':'bot'}">${m.html}<time>${t}</time></div>`;
  }).join('');
  box.scrollTop=box.scrollHeight;
}

function sendChat(q){
  pushChat('me',esc(q)); renderChat();
  const box=$('#chatMsgs');
  const typing=document.createElement('div');
  typing.className='msg bot'; typing.textContent='…';
  box.appendChild(typing); box.scrollTop=box.scrollHeight;
  setTimeout(()=>{ typing.remove(); pushChat('bot',chatReply(q)); renderChat(); },260);
}

function chatReply(q){
  const list=APP.metrics;
  if(!list.length) return '本地还没有流量数据。先在「流量」里导入，或点顶部的演示数据生成一份。';
  const now=new Date(), day=86400000;
  const recent=list.filter(e=>e.publish_date&&(now-new Date(e.publish_date))<=7*day);
  const cur=aggOf(recent.length?recent:list);

  if(/本周|近 ?7|这周/.test(q)){
    return `近 7 天：${cur.n} 条作品，播放 <b class="num">${num(cur.views)}</b>，互动率 <b class="num">${cur.eng.toFixed(1)}%</b>，涨粉 <b class="num">+${num(cur.fans)}</b>。<br>
      <span style="color:#9C9C9C">依据：${cur.n} 条本地记录。</span>`;
  }
  if(/最好|最火|爆款|最高/.test(q)){
    const t=[...list].sort((a,b)=>(b.views||0)-(a.views||0))[0];
    return `播放最高的是「${esc(t.title||'未命名')}」：<b class="num">${num(t.views)}</b> 播放，
      互动率 <b class="num">${(engOf(t)||0).toFixed(1)}%</b>（${esc(t.platform)}）。
      <br><span style="color:#9C9C9C">依据：单条记录，未做跨平台口径换算。</span>`;
  }
  if(/平台|对比/.test(q)){
    const byP={};
    list.forEach(e=>{const pl=e.platform;byP[pl]=byP[pl]||{v:0,i:0,n:0};
      byP[pl].v+=e.views||0;byP[pl].i+=(e.likes||0)+(e.comments||0)+(e.shares||0)+(e.collects||0);byP[pl].n++;});
    const rows=Object.entries(byP).map(([pl,d])=>{
      const r=d.v?d.i/d.v*100:0;
      return `<div class="kv"><span>${esc(pl)} · ${d.n} 条</span><b>${r.toFixed(1)}%</b></div>`;
    }).join('');
    return `各平台互动率（互动/播放）：${rows}
      <span style="color:#9C9C9C;display:block;margin-top:4px">口径不同，只做平台内比较。</span>`;
  }
  if(/选题|方向/.test(q)){
    return `选题建议在「选题」和「Agent → 选题 Agent」里，会用 Hook 分布推导可复制方向。<br>
      <span style="color:#9C9C9C">我这边不做无数据的猜测。</span>`;
  }
  if(/视频|分析/.test(q)){
    return APP.videos.length
      ? `已拆解 ${APP.videos.length} 条视频。点「最近分析」里的条目看完整报告。`
      : '还没有分析过视频。上传一条后我会读出切镜、节奏和主色板。';
  }
  return `我能回答：本周表现 · 最好的一条 · 平台对比 · 选题方向 · 视频分析<br>
    <span style="color:#9C9C9C">当前是规则模式（未接入大模型），答案由本地数据直接算出。</span>`;
}

// ---------- agents ----------
const AGENTS=[
  {id:'review',name:'复盘 Agent',desc:'复盘一段时间内的作品表现与平台差异',src:'流量数据集'},
  {id:'topic',name:'选题 Agent',desc:'从选题库的 Hook 与高表现内容推导可复制方向',src:'选题库 + 流量'},
  {id:'video',name:'视频分析 Agent',desc:'拆解最近一条视频的节奏、镜头与视觉风格',src:'视频实测结果'},
];

function agentHint(t){ return `<p class="sub" style="font-size:11px;color:#9C9C9C">${esc(t)}</p>`; }

function renderAgents(){
  const grid=$('#cardGrid');
  grid.className='agent-view';
  $('#emptyState').classList.add('hidden');
  const mode=APP.health&&APP.health.llm&&APP.health.llm.configured;

  grid.innerHTML=`
    <div class="agent-head">
      <p style="max-width:520px">每个 Agent 只读本地数据，输出会标注数据范围；涉及写操作一律不自动执行。</p>
      <span class="mode-chip ${mode?'on':''}">${mode?'模型已接入':'规则模式（未配置模型）'}</span>
    </div>
    <div class="agent-grid">
      ${AGENTS.map(a=>`<article class="agent-card">
        <header><div class="ac-title"><h3>${a.name}</h3><p>${a.desc}</p></div>
          <button class="btn ghost" data-run="${a.id}">运行</button></header>
        <div class="ac-meta">数据源 · ${a.src}</div>
        <div class="ac-out" id="out-${a.id}">${agentHint('尚未运行')}</div>
      </article>`).join('')}
    </div>
    <div class="agent-log-wrap">
      <div class="al-head">执行记录</div>
      <div class="agent-log" id="agentLog">${agentHint('暂无记录')}</div>
    </div>`;

  grid.querySelectorAll('[data-run]').forEach(b=>b.onclick=()=>runAgent(b.dataset.run,b));
  (APP.agentLogs||[]).forEach(l=>appendLogLine(l));
}

function appendLogLine(l){
  const box=$('#agentLog'); if(!box) return;
  const hint=box.querySelector('.sub'); if(hint) box.innerHTML='';
  box.insertAdjacentHTML('afterbegin',
    `<div class="log-line"><span class="lg-time">${esc(l.time)}</span>
      <strong>${esc(l.name)}</strong><span>${esc(l.detail)}</span><em>${esc(l.cost)}</em></div>`);
}

async function runAgent(id,btn){
  const a=AGENTS.find(x=>x.id===id);
  const t0=performance.now();
  btn.disabled=true; btn.textContent='运行中…';
  try{
    let r;
    if(id==='review') r=await agentReview();
    else if(id==='topic') r=await agentTopic();
    else r=await agentVideo();
    $('#out-'+id).innerHTML=r.html;
    const rec={time:new Date().toLocaleTimeString('zh-CN',{hour12:false}),name:a.name,
      detail:r.detail,cost:Math.round(performance.now()-t0)+' ms'};
    APP.agentLogs=APP.agentLogs||[]; APP.agentLogs.push(rec); appendLogLine(rec);
  }catch(e){ $('#out-'+id).innerHTML=agentHint('运行失败：'+e.message); }
  btn.disabled=false; btn.textContent='运行';
}

async function agentReview(){
  const list=APP.metrics;
  if(!list.length) return {html:agentHint('还没有流量数据。'),detail:'0 条数据'};
  const all=aggOf(list);
  const sorted=[...list].sort((a,b)=>(b.views||0)-(a.views||0));
  const top=sorted.slice(0,3), low=sorted.slice(-2).reverse();
  const byP={};
  list.forEach(e=>{const pl=e.platform;byP[pl]=byP[pl]||{v:0,i:0,n:0};
    byP[pl].v+=e.views||0;byP[pl].i+=(e.likes||0)+(e.comments||0)+(e.shares||0)+(e.collects||0);byP[pl].n++;});
  const plats=Object.entries(byP).map(([pl,d])=>({p:pl,n:d.n,r:d.v?d.i/d.v*100:0})).sort((a,b)=>b.r-a.r);

  const html=`
    <div class="ac-kpis">
      <div><b class="num">${num(all.views)}</b><span>总播放</span></div>
      <div><b class="num">${all.eng.toFixed(1)}%</b><span>平均互动</span></div>
      <div><b class="num">${list.length}</b><span>作品</span></div>
    </div>
    <div class="ac-sec"><h4>表现最好</h4>
      <ol class="ac-list">${top.map(e=>`<li><span>${esc(e.title||'未命名')}</span><em>${num(e.views)} · ${(engOf(e)||0).toFixed(1)}%</em></li>`).join('')}</ol></div>
    <div class="ac-sec"><h4>需要关注</h4>
      <ul class="ac-list">${low.map(e=>`<li><span>${esc(e.title||'未命名')}</span><em>${num(e.views)}</em></li>`).join('')}</ul></div>
    <div class="ac-sec"><h4>平台差异（互动率）</h4>
      <ul class="ac-list">${plats.map(pl=>`<li><span>${esc(pl.p)} · ${pl.n} 条</span><em>${pl.r.toFixed(1)}%</em></li>`).join('')}</ul></div>
    <p class="ac-note">依据：${list.length} 条本地记录；只做同平台对比，未跨平台求和。</p>`;
  return {html,detail:`${list.length} 条记录`};
}

async function agentTopic(){
  if(!APP.libraries.length) return {html:agentHint('还没有选题库。先在「选题」里导入一份。'),detail:'0 个选题库'};
  const lib=APP.libraries[0];
  const full=await api('/api/libraries/'+encodeURIComponent(lib.library_id));
  const rp=full.report||{};
  const hooks=Object.entries(rp.hook_distribution||{}).sort((a,b)=>b[1]-a[1]).slice(0,3);
  const topics=Object.entries(rp.topic_distribution||{}).sort((a,b)=>b[1]-a[1]).slice(0,3);
  const tops=(rp.top_items||[]).slice(0,3);
  if(!hooks.length&&!tops.length) return {html:agentHint('这个选题库还没有分析结果。'),detail:'0 条样本'};

  const ideas=[];
  hooks.forEach(([h])=>topics.forEach(([t])=>ideas.push(`用「${h}」开头的 ${t} 内容`)));

  const html=`
    <div class="ac-sec"><h4>高频 Hook</h4>
      <ul class="ac-list">${hooks.map(([h,c])=>`<li><span>${esc(h)}</span><em>${c} 条</em></li>`).join('')}</ul></div>
    <div class="ac-sec"><h4>优势品类</h4>
      <ul class="ac-list">${topics.map(([t,c])=>`<li><span>${esc(t)}</span><em>${c} 条</em></li>`).join('')}</ul></div>
    <div class="ac-sec"><h4>可复制方向</h4>
      <ul class="ac-list ideas">${ideas.slice(0,4).map(x=>`<li><span>${esc(x)}</span></li>`).join('')}</ul></div>
    <p class="ac-note">依据：选题库「${esc(lib.name)}」${lib.n_items} 条样本；方向为组合推导。</p>`;
  return {html,detail:`${lib.n_items} 条样本`};
}

async function agentVideo(){
  if(!APP.videos.length) return {html:agentHint('还没有分析过视频。'),detail:'0 条视频'};
  const v=[...APP.videos].sort((a,b)=>String(b.generated_at||'').localeCompare(String(a.generated_at||'')))[0];
  const spec=await api('/api/videos/'+encodeURIComponent(v.video_id));
  const c=(spec.editing&&spec.editing.cuts)||{}, col=(spec.visual&&spec.visual.color)||{}, au=spec.audio||{};
  const measured=spec.meta&&spec.meta.analyzer==='builtin';
  const rows=[
    ['切镜', c.total_cuts!=null?`${c.total_cuts} 次 · ${c.cuts_per_minute||0}/分`:'—'],
    ['平均镜头', c.avg_shot_length_sec!=null?`${c.avg_shot_length_sec}s`:'—'],
    ['主色板', (col.palette_hex||[]).slice(0,3).join(' ')||'—'],
    ['配乐 BPM', au.music&&au.music.bpm?au.music.bpm:'—'],
    ['转写', spec.content&&spec.content.transcript_excerpt?`${spec.content.transcript_excerpt.length} 字`:'无口播'],
  ];
  const html=`
    <div class="ac-sec"><h4>${esc(v.topic||v.filename||'未命名视频')}</h4>
      <ul class="ac-list">${rows.map(([k,val])=>`<li><span>${k}</span><em>${esc(String(val))}</em></li>`).join('')}</ul></div>
    <div class="ac-sec"><h4>可复用点</h4>
      <ul class="ac-list ideas">
        <li><span>${c.avg_shot_length_sec?`镜头约 ${c.avg_shot_length_sec}s，可套用同节奏`:'节奏数据缺失'}</span></li>
        <li><span>${(col.palette_hex||[]).length?`沿用主色 ${esc(col.palette_hex[0])}`:'未提取到主色'}</span></li>
      </ul></div>
    <p class="ac-note">依据：${measured?'本地实测':'模拟数据'}；<a href="/report/${esc(v.video_id)}" target="_blank">打开完整报告 →</a></p>`;
  return {html,detail:`1 条视频 · ${measured?'实测':'模拟'}`};
}

function openDrawer(it){
  const d=$('#drawer');d.classList.remove('hidden');
  $('#drawerTitle').textContent=it.kind==='metrics'?'流量详情':it.kind==='videos'?'视频详情':'选题库详情';
  let rows='',actions='';
  if(it.kind==='metrics'){
    const e=it.raw;
    rows=[['平台',e.platform],['标题',e.title],['发布日期',e.publish_date||'-'],['播放量',num(e.views)],['点赞',num(e.likes)],['评论',num(e.comments)],['分享',num(e.shares)],['收藏',num(e.collects)],['涨粉','+'+num(e.followers_gained)],['互动率',(engOf(e)??0).toFixed(2)+'%']].map(([k,v])=>`<div class="drow"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('');
    if(e.url)actions=`<button class="dbtn" onclick="window.open('${esc(e.url)}','_blank')">打开原链接</button>`;
  }else if(it.kind==='videos'){
    const v=it.raw;
    rows=[['选题',v.topic],['创作者',v.creator],['时长',v.duration_sec?.toFixed(1)+'s'],['分析器',v.analyzer],['ID',v.video_id]].map(([k,val])=>`<div class="drow"><span>${esc(k)}</span><b>${esc(val||'-')}</b></div>`).join('');
    actions=`<button class="dbtn" onclick="window.open('/report/${v.video_id}','_blank')">打开 AI 报告</button>`;
  }else{
    const l=it.raw;
    rows=[['名称',l.name],['创作者',l.creator],['样本数',l.n_items],['模式',l.mode],['ID',l.library_id]].map(([k,val])=>`<div class="drow"><span>${esc(k)}</span><b>${esc(val||'-')}</b></div>`).join('');
    actions=`<button class="dbtn" onclick="window.open('/library/${l.library_id}','_blank')">打开选题看板</button>`;
  }
  $('#drawerBody').innerHTML=`<div class="drawer-hero"><div class="art-shape shape-circle" style="width:66px;height:66px"></div><strong style="font-family:var(--serif);font-size:14px">${esc(it.title)}</strong></div>${rows}${actions}`;
}
$('#drawerClose').onclick=()=>$('#drawer').classList.add('hidden');

// ---------- interactions ----------
$('#tabbar').onclick=e=>{
  const b=e.target.closest('.tab');if(!b)return;
  $$('.tab').forEach(t=>t.classList.remove('active'));b.classList.add('active');
  APP.tab=b.dataset.tab;APP.cat='all';APP.chip='all';
  $$('.rail-item').forEach(x=>x.classList.remove('active'));$('.rail-item[data-cat="all"]').classList.add('active');
  $$('.chip').forEach(x=>x.classList.toggle('active',x.dataset.chip==='all'));
  $('#drawer').classList.add('hidden');
  render();
};
$('.rail').onclick=e=>{
  const b=e.target.closest('.rail-item');if(!b)return;
  $$('.rail-item').forEach(x=>x.classList.remove('active'));b.classList.add('active');
  APP.cat=b.dataset.cat;
  // the dashboard has no content list; a category click means "show me the items"
  if(APP.tab==='dashboard'){
    APP.tab='metrics';
    const mt=document.querySelector('.tab[data-tab="metrics"]');
    if(mt){ $$('.tab').forEach(t=>t.classList.remove('active')); mt.classList.add('active'); }
  }
  render();
};
$('#chips').onclick=e=>{
  const b=e.target.closest('.chip');if(!b||b.id==='chipAdd')return;
  $$('.chip').forEach(x=>x.classList.remove('active'));b.classList.add('active');
  APP.chip=b.dataset.chip;render();
};
$('#topSegment').onclick=e=>{
  const b=e.target.closest('.seg');if(!b)return;
  $$('.seg').forEach(x=>x.classList.remove('active'));b.classList.add('active');
  APP.seg=b.dataset.seg;
  if(APP.seg==='detail')$('.rail-item[data-cat="top"]').click();
  if(APP.seg==='new')$('.rail-item[data-cat="week"]').click();
  if(APP.seg==='overview')$('.rail-item[data-cat="all"]').click();
  if(APP.seg==='style'){APP.tab='videos';$$('.tab').forEach(t=>t.classList.toggle('active',t.dataset.tab==='videos'));render()}
};
$('#searchInput').oninput=e=>{APP.search=e.target.value.trim().toLowerCase();render()};

$('#railAdd').onclick=$('#toolAdd').onclick=$('#chipAdd').onclick=importDialog;
$('#toolFilter').onclick=()=>$('.rail-item[data-cat="top"]').click();
$('#toolSort').onclick=()=>{$('#cardGrid').innerHTML=[...$$('.card')].reverse().map(c=>c.outerHTML).join('');$$('.card').forEach((el,i)=>el.onclick=()=>openDrawer(filtered()[i]))};
$('#toolBackup').onclick=()=>toast('备份：数据已保存在本地 data/ 目录');
$('#toolSeed').onclick=seedAll;

function importDialog(){
  const fmt=prompt('导入格式：csv / json / pasted','csv');if(!fmt)return;
  const content=prompt('粘贴数据内容（CSV 示例：标题,播放量,点赞,评论,标签）：');if(!content)return;
  const name=prompt('数据集名称：','我的导入数据')||'导入数据';
  api('/api/metrics/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,format:fmt,content})})
    .then(ds=>{APP.metrics=ds.entries;APP.tab='metrics';render();toast('导入成功：'+ds.entries.length+' 条')})
    .catch(e=>toast('导入失败：'+e.message));
}

// ---------- quick actions ----------
document.addEventListener('keydown',e=>{
  if(e.key==='Escape')$('#drawer').classList.add('hidden');
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();$('#searchInput').focus()}
});

// expose quick seed buttons via long-press on tool buttons
let pressTimer;
$('#toolAdd').addEventListener('mouseenter',()=>{});
$('#toolAdd').addEventListener('contextmenu',e=>{e.preventDefault();seedAll()});
function seedAll(){
  Promise.all([api('/api/metrics/seed',{method:'POST'}),api('/api/libraries/seed',{method:'POST'}),api('/api/analyze/seeded?count=4&creator=我的账号',{method:'POST'})])
    .then(()=>Promise.all([loadMetrics(),loadVideos(),loadLibraries()]))
    .then(()=>{render();toast('演示数据已生成：流量 + 视频 + 选题库')})
    .catch(e=>toast('失败：'+e.message));
}
window.seedAll=seedAll;

// ---------- settings ----------
function renderSettings(){
  const grid=$('#cardGrid');
  grid.className='cards';
  grid.innerHTML=`<div class="card settings-card" style="min-height:auto;padding:26px;cursor:default">
    <h3 style="font-family:var(--serif);font-size:17px;margin-bottom:14px">大模型接口</h3>
    <p style="font-size:11px;color:var(--ink-3);margin-bottom:14px">标准 OpenAI 兼容协议。云端填 API 地址与密钥；本地 Ollama 填 http://127.0.0.1:11434/v1，密钥留空。</p>
    <div style="display:flex;flex-direction:column;gap:10px;max-width:520px">
      <label style="font-size:11px;color:var(--ink-2)">Base URL<input id="sBase" class="fld" placeholder="https://api.deepseek.com/v1"></label>
      <label style="font-size:11px;color:var(--ink-2)">API Key<input id="sKey" class="fld" type="password" placeholder="sk-..."></label>
      <label style="font-size:11px;color:var(--ink-2)">模型名<input id="sModel" class="fld" placeholder="deepseek-chat"></label>
      <div style="display:flex;gap:8px"><button class="tool amber" id="sSave">保存接口</button><button class="tool" id="sTest">测试连接</button><button class="tool" onclick="window.seedAll()">生成演示数据</button></div>
      <pre id="sOut" style="font-size:10px;white-space:pre-wrap;color:var(--ink-2)"></pre>
    </div></div>`;
  $('#cardGrid').style.display='block';
  $('#emptyState').classList.add('hidden');
  api('/api/health').then(h=>{if(h.llm?.base_url)$('#sBase').value=h.llm.base_url;if(h.llm?.model)$('#sModel').value=h.llm.model});
  $('#sSave').onclick=async()=>{
    await api('/api/llm/configure',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({base_url:$('#sBase').value.trim(),api_key:$('#sKey').value.trim(),model:$('#sModel').value.trim()})});
    toast('接口已保存');
  };
  $('#sTest').onclick=async()=>{try{$('#sOut').textContent=JSON.stringify(await api('/api/llm/test'),null,2)}catch(e){$('#sOut').textContent='失败：'+e.message}};
}

boot();
