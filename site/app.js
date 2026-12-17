'use strict';
const $=id=>document.getElementById(id);
let db=null,items=[],dates=[],index={days:[]};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>Number(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}),money=n=>'$'+fmt(n),sig=n=>(n>0?'+':'')+fmt(n),pct=n=>sig(n)+'%',color=n=>n>0?'up':n<0?'down':'muted',trend=n=>n>0?'Uptrend':n<0?'Downtrend':'Mixed',arrow=n=>n>0?'↗':n<0?'↘':'→',dir=k=>k==='L'?'Long':'Short',dc=k=>k==='L'?'up':'down',compact=n=>n>1e6?(n/1e6).toFixed(2)+'M':n>=1e3?(n/1e3).toFixed(1)+'K':String(n);
const big=n=>n>=1e12?(n/1e12).toFixed(2)+'T':n>=1e9?(n/1e9).toFixed(1)+'B':(n/1e6).toFixed(0)+'M';
const months=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],day=d=>months[+d.slice(5,7)-1]+' '+Number(d.slice(8,10))+', '+d.slice(0,4),short=d=>months[+d.slice(5,7)-1]+' '+Number(d.slice(8,10));
const wkday=d=>['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'][new Date(d+'T12:00:00Z').getUTCDay()];
const links={yf:'Yahoo Finance',st:'Stooq',sa:'Stock Analysis',ce:'ChartExchange'};
const outlink=(url,label)=>'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(label)+' ↗</a>';
const sources=s=>Object.entries(s.sources||{}).map(([k,u])=>outlink(u,links[k]||k)).join('');
const state={side:'A',ticker:'',interval:63,flags:{zones:true,trend:true,pattern:true,ema:false,plan:true},results:[]};
const JL=()=>state.side==='J',side=s=>state.side==='A'?s.pick:JL()?s.jlaw.side:state.side,model=s=>JL()?s.jlaw:s.side[side(s)];
const status=s=>s.earn||s.shock||s.check?.status==='mismatch'?'risk':model(s).plan?'plan':model(s).score>=(JL()?60:(db.rules?.watch_score??65))?'wait':'pass';
const statuses={plan:'Conditional',risk:'Event risk',wait:'Watch',pass:'Pass'},ss={plan:0,wait:1,pass:2,risk:3};
const active=()=>state.results.find(s=>s.t===state.ticker);
const sizing=JSON.parse(localStorage.getItem('echvent.sizing')||'{"acct":10000,"risk":1}');

function spark(s){
 let vals=s.bars.slice(-20).map(b=>b[3]), lo=Math.min(...vals),hi=Math.max(...vals), pts=vals.map((v,i)=>(i*3.5).toFixed(1)+','+(24-(v-lo)/(hi-lo||1)*21).toFixed(1)).join(' '),c=vals.at(-1)>=vals[0]?'#50dfb6':'#ff8595';
 return '<svg viewBox="0 0 67 27" preserveAspectRatio="none" aria-hidden="true"><polygon points="0,27 '+pts+' 66.5,27" fill="'+c+'" fill-opacity=".07"/><polyline points="'+pts+'" fill="none" stroke="'+c+'" stroke-width="1.4" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>';
}

// ------------------------------------------------------------------ loading
async function getJSON(url){const r=await fetch(url,{cache:'no-cache'});if(!r.ok)throw new Error(url+' → HTTP '+r.status);return r.json()}
async function boot(){
 try{index=await getJSON('data/index.json')}catch(e){index={days:[]}}
 const want=new URLSearchParams(location.search).get('date');
 try{await loadDay(want&&want!==index.latest?want:null)}
 catch(e){$('fallback').innerHTML='<h2>No scan published yet</h2><p>The first scan appears here after the next weekday market close. '+esc(e.message)+'</p>';console.error(e);return}
 if(index.days.length){
  $('day').innerHTML=index.days.map(d=>'<option value="'+d.date+'">'+day(d.date)+(d.date===index.latest?' · latest':'')+' · '+d.plans+' plan'+(d.plans===1?'':'s')+(d.jplans!=null?' · '+d.jplans+' Multi-Edge':'')+'</option>').join('');
  $('day').value=db.asOf;$('day').hidden=false;
  $('day').onchange=async()=>{const d=$('day').value;history.replaceState(null,'',d===index.latest?location.pathname:'?date='+d);await loadDay(d===index.latest?null:d);render(true)}
 }
 wire();render(true)
}
async function loadDay(d){
 if(d&&!/^\d{4}-\d{2}-\d{2}$/.test(d))d=null;
 db=await getJSON(d?'data/days/'+d+'.json':'data/latest.json');
 // Symbols are rendered into HTML: keep only well-formed tickers in case an upstream feed ever sends markup.
 const okT=x=>x&&typeof x.t==='string'&&/^[A-Z0-9][A-Z0-9.\-^]{0,11}$/.test(x.t);
 db.items=(db.items||[]).filter(okT);db.market=(db.market||[]).filter(okT);items=db.items;dates=db.dates;
 if(state.interval>dates.length)state.interval=63;
}

// ------------------------------------------------------------------ page
function wire(){
 $('live').hidden=false;$('fallback').hidden=true;$('how').hidden=$('save').hidden=$('trackBtn').hidden=false;
 const setSide=v=>{state.side=v;$('side').querySelectorAll('button').forEach(b=>{b.classList.toggle('on',b.dataset.side===v);b.setAttribute('aria-pressed',b.dataset.side===v)})};
 const qm=new URLSearchParams(location.search).get('mode');const qmm=qm==='M'?'J':qm;if(['A','L','S','J'].includes(qmm))setSide(qmm);
 $('side').onclick=e=>{if(!e.target.dataset.side)return;state.side=e.target.dataset.side;$('side').querySelectorAll('button').forEach(b=>{b.classList.toggle('on',b.dataset.side===state.side);b.setAttribute('aria-pressed',b.dataset.side===state.side)});refresh(true)};
 $('query').oninput=()=>refresh(true);$('status').onchange=$('sort').onchange=()=>refresh(true);
 $('how').onclick=()=>$('method').showModal();$('allRows').onclick=matrix;$('save').onclick=saveCsv;$('trackBtn').onclick=showTrack;
 document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close());
 $('list').onclick=e=>{let el=e.target.closest('[data-t]');if(el)choose(el.dataset.t,true)};
 document.addEventListener('keydown',e=>{if(document.querySelector('dialog[open]')||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)||e.altKey||e.ctrlKey||e.metaKey)return;
 if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();step(e.key==='ArrowDown'?1:-1)}});
 let timer;window.addEventListener('resize',()=>{clearTimeout(timer);timer=setTimeout(draw,110)});
}
function render(reset){
 const hasJ=items.length&&items[0].jlaw;$('side').querySelector('[data-side=J]').hidden=!hasJ;if(!hasJ&&JL()){state.side='A';$('side').querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.side==='A'))}
 const plans=items.filter(s=>s.side[s.pick].plan).length;
 $('ver').textContent='v'+db.version;document.title='EchVent · Swing scan · '+day(db.asOf);
 $('sub').textContent=day(db.asOf)+' close · USD · '+items.length+' symbols · '+(db.archived?'Archived snapshot':'End-of-day snapshot');
 let nums=[1,0,-1].map(d=>items.filter(s=>s.d===d).length),rg=db.regime||{label:'Mixed'},rc=rg.label==='Risk-on'?'up':rg.label==='Risk-off'?'down':'gold';
 $('indexes').innerHTML=db.market.map(s=>'<div class="index"><b>'+s.t+'</b><span class="'+color(s.ret)+'">'+pct(s.ret)+'</span><small>'+trend(s.d)+' · 20D return</small></div>').join('')
  +'<div class="index"><b>'+nums[0]+' up</b><span class="rose">'+nums[2]+' down</span><div class="breadth">'+nums.map((n,i)=>'<i style="width:'+(100*n/(items.length||1))+'%;background:'+['#50dfb6','#667e94','#ff8595'][i]+'"></i>').join('')+'</div><small>'+nums[1]+' mixed · daily trend</small></div>'
  +'<div class="index"><b>Regime</b><span class="'+rc+'">'+esc(rg.label)+'</span><small>'+(rg.label==='Risk-off'?'Longs fight the tape':rg.label==='Risk-on'?'Shorts fight the tape':'SPY and QQQ disagree')+'</small></div>';
 const ch=db.checks||{};
 $('foot').innerHTML='EchVent v'+esc(db.version)+' · Scan of '+day(db.asOf)+' generated '+esc((db.generated||'').replace('T',' ').replace('Z',' UTC'))+' · '+(db.screen?.screened??'?')+' stocks screened, '+items.length+' passed the '+esc(db.screen?.name||'')+' filter · price cross-check: '+(ch.ok||0)+' matched, '+(ch.mismatch||0)+' mismatched, '+(ch.unverified||0)+' unverified. Conditional setups expire after the '+short(db.next)+' regular session. <b>Not financial advice.</b> This is an automated, rule-based screen for education and research. It places no orders and can be wrong or out of date. Check prices, news, spreads and borrow before trading. A stop can fill beyond its stated price.';
 methodText();refresh(reset);
}
function compare(a,b){
 const x=$('sort').value, sc=model(b).score-model(a).score;
 return (x==='score'?(ss[status(a)]-ss[status(b)]||sc):x==='raw'?sc:x==='t'?0:x==='drop'?a.chg-b.chg:b[x]-a[x])||a.t.localeCompare(b.t)
}
function refresh(reset=false){
 const q=$('query').value.trim().toLowerCase(),st=$('status').value;
 const arr=items.filter(s=>(!st||status(s)===st)&&(!q||[s.t,s.name,s.sector,s.nameP].join(' ').toLowerCase().includes(q))).sort(compare);
 if(q&&q.length<=5&&arr.some(s=>s.t.toLowerCase()===q))arr.unshift(arr.splice(arr.findIndex(s=>s.t.toLowerCase()===q),1)[0]);
 state.results=arr;if(reset||!active())state.ticker=arr[0]?.t||'';
 $('count').textContent=arr.length+' / '+items.length;
 $('tally').textContent=arr.filter(s=>status(s)==='plan').length+' conditional · '+arr.filter(s=>status(s)==='wait').length+' watch · '+arr.filter(s=>status(s)==='risk').length+' flagged';
 $('list').innerHTML=arr.map((s,i)=>{let m=model(s),k=side(s);return '<button class="stock '+(s.t===state.ticker?'active ':'')+(k==='S'?'bear':'')+'" data-t="'+s.t+'" title="'+esc(s.name)+' · '+statuses[status(s)]+'" aria-pressed="'+(s.t===state.ticker)+'"><span class="rank">'+(i+1)+'</span><span><b>'+s.t+'</b><small class="'+dc(k)+'">'+(k==='L'?'↗ Long':'↘ Short')+(status(s)==='plan'?' ◉':status(s)==='risk'?' <span class="gold">⚑</span>':'')+'</small></span>'+spark(s)+'<span class="ar"><span class="num">'+fmt(s.p)+'</span><small class="'+color(s.chg)+'">'+pct(s.chg)+'</small></span><span class="grade '+(m.score>=70?k==='L'?'strong':'negative':'')+'">'+m.score+'</span></button>'}).join('')||'<div class="empty">No matching symbols. <button class="smallbtn" id="reset">Clear filters</button></div>';
 if($('reset'))$('reset').onclick=()=>{$('query').value='';$('status').value='';refresh(true)};
 $('save').disabled=$('allRows').disabled=!arr.length;if(reset)$('list').scrollTop=0;detail()
}
function choose(t,jump=false){
 state.ticker=t;$('list').querySelectorAll('.stock').forEach(el=>{el.classList.toggle('active',el.dataset.t===t);el.setAttribute('aria-pressed',el.dataset.t===t)});
 const el=$('list').querySelector('.active');if(el){const box=$('list'),y=el.getBoundingClientRect().top-box.getBoundingClientRect().top;if(y<0)box.scrollTop+=y;else if(y+el.offsetHeight>box.clientHeight)box.scrollTop+=y+el.offsetHeight-box.clientHeight}
 detail();if(jump&&window.innerWidth<=850)$('detail').scrollIntoView({block:'start',behavior:'smooth'});
}
function step(n){let i=state.results.indexOf(active());if(state.results[i+n])choose(state.results[i+n].t)}

function regimeLine(k){
 const r=db.regime||{},both=r.spy===r.qqq?r.spy:null;
 if(both===null)return 'SPY is '+trend(r.spy).toLowerCase()+' and QQQ is '+trend(r.qqq).toLowerCase()+'.';
 const word=both>0?'trending up':both<0?'trending down':'mixed';
 const against=(k==='L'&&both<0)||(k==='S'&&both>0);
 return 'SPY and QQQ are both '+word+'.'+(against?' <span class="gold">This trade goes against the market. Consider smaller size.</span>':'');
}
function sizeBox(p){
 const shares=Math.floor(sizing.acct*sizing.risk/100/p.risk),cost=shares*p.entry;
 return '<div class="sizing"><label>Account size (USD)<input id="acct" type="number" min="0" step="100" value="'+sizing.acct+'"></label><label>Risk per trade (%)<input id="riskp" type="number" min="0.1" max="10" step="0.1" value="'+sizing.risk+'"></label><div class="out">'+(shares>0?'<b>'+shares.toLocaleString('en-US')+' shares</b> · position '+money(cost)+(cost>sizing.acct?' <span class="gold">(more than the account, needs margin)</span>':'')+'<br>Risk '+money(shares*p.risk)+' to the stop · TP1 '+money(shares*Math.abs(p.tp1-p.entry))+' · TP2 '+money(shares*Math.abs(p.tp2-p.entry)):'Risk budget is smaller than one share.')+'</div></div>';
}
function detail(){
 let s=active();if(!s){$('detail').innerHTML='<div class="panel empty"><h2>No stocks match this view</h2><p>Try another status or direction. Scores alone do not qualify a plan.</p></div>';return}
 const k=side(s),m=model(s),p=m.plan,i=state.results.indexOf(s),long=k==='L',col=dc(k),c=long?'#50dfb6':'#ff8595',last=s.bars.at(-1);
 let a='<div class="panel"><div class="charttop"><div class="title"><div><div class="group"><h2>'+s.t+'</h2><span class="chip">'+esc(s.ex)+'</span><span class="tag '+col+'">'+(JL()?'Multi-Edge · ':'')+dir(k)+' · '+m.score+'/100</span><span class="tag '+(p?col:status(s)==='risk'?'gold':'muted')+'">'+statuses[status(s)]+'</span>'+(m.regime==='against'?'<span class="tag gold">Against market</span>':'')+(s.earnDate?'<span class="tag gold">Earnings '+short(s.earnDate)+'</span>':'')+'</div><div class="company">'+esc(s.name)+(s.sector?' · '+esc(s.sector):'')+(s.mcap?' · Mkt cap $'+big(s.mcap):'')+(s.beta?' · β 1Y '+s.beta.toFixed(2):'')+'</div></div><div class="ar"><div class="price">'+money(s.p)+'</div><strong class="'+color(s.chg)+'">'+pct(s.chg)+' <small>1D</small></strong></div></div></div>';
 a+='<div class="chartopts spread sep"><div class="seg" id="period">'+[[21,'1M'],[63,'3M'],[126,'6M'],[252,'1Y'],[-1,'1W bars']].map(([n,label])=>'<button data-n="'+n+'" class="'+(n===state.interval?'on':'')+'" aria-pressed="'+(n===state.interval)+'"'+(n>s.bars.length?' disabled title="Archived days keep about 4 months"':'')+'>'+label+'</button>').join('')+'</div><div class="layers" id="layers"></div></div>';
 a+='<div class="readout" id="read"></div><div class="chart" id="chart"></div><div class="capt sep"><span class="trendkey">Daily <b class="'+color(s.d)+'">'+arrow(s.d)+' '+trend(s.d)+'</b> &nbsp; Weekly <b class="'+color(s.w)+'">'+arrow(s.w)+' '+trend(s.w)+'</b></span><span>Rel. volume <b>'+s.rv.toFixed(2)+'×</b></span><span>ATR 14 <b>'+money(s.atr)+'</b></span><span>RSI 14 <b>'+s.rsi.toFixed(1)+'</b></span></div></div>';
 if(p){
  const proj=/projection|cap/.test(p.method2),yhi=Math.max(...s.bars.map(b=>b[1])),ylo=Math.min(...s.bars.map(b=>b[2]));
  if(JL()){a+=jlawPlan(s,k,m,p,col,long,last)}else{
  a+='<section class="panel padded planbox"><div class="spread"><h2 class="'+col+'">Conditional '+dir(k).toLowerCase()+' · '+esc(s.nameP)+'</h2><span class="chip">'+short(db.next)+' only</span></div><div class="metrics">'+[['Entry trigger',p.entry,long?'Above signal high':'Below signal low','blue'],['Stop loss',p.stop,p.risk.toFixed(2)+' USD per share','rose'],['Take profit 1',p.tp1,p.rr1.toFixed(2)+'R · '+p.method1,'mint'],['Take profit 2',p.tp2,p.rr2.toFixed(2)+'R · '+p.method2,'mint']].map(([name,val,txt,cl])=>'<div><span class="label">'+name+'</span><b class="'+cl+'">'+money(val)+'</b><small>'+esc(txt)+'</small></div>').join('')+'</div>'
   +'<div class="reason"><strong>Wait for '+money(p.entry)+' on '+wkday(db.next)+', '+short(db.next)+'.</strong> '+s.t+' closed at '+money(s.p)+' ('+(s.p>=s.e20?'above':'below')+' its 20-day EMA at '+money(s.e20)+'). The trigger is one cent '+(long?'above':'below')+' the '+short(db.asOf)+' '+(long?'high':'low')+' of '+money(long?last[1]:last[2])+' and the stop sits 0.15 ATR '+(long?'below the low':'above the high')+'. Skip a gap through the trigger and cancel if the stop trades first. '+regimeLine(k)+'</div>'
   +(proj?'<div class="reason"><span class="gold">TP2 is a projection.</span> No confirmed pivot sits at that price'+(long&&p.tp2>yhi?'; it needs a break above the 252-session high of '+money(yhi):!long&&p.tp2<ylo?'; it needs a break below the 252-session low of '+money(ylo):'')+'. Risk is '+(p.risk/p.entry*100).toFixed(2)+'% of entry before slippage and costs.</div>':'<div class="reason">Risk is '+(p.risk/p.entry*100).toFixed(2)+'% of entry before slippage and costs.</div>')
   +(long?'':'<div class="reason muted">Confirm share availability and borrow fees before shorting.</div>')
   +sizeBox(p)+'</section>'}
 }else{
  a+='<section class="panel padded"><div class="spread"><h2>'+(status(s)==='risk'?'Event risk':status(s)==='pass'?'Pass':'Watch')+' · '+dir(k).toLowerCase()+' side</h2><span class="chip">No entry plan</span></div><p class="reason">'+m.reasons.map(esc).join(' · ')+'.</p><p class="reason muted">'+(m.reasons.some(x=>x.includes('leaves')||x.includes('pivot zone'))?'Wait for a new daily signal with more room before the next price barrier.':s.earn?'Review again after earnings.':s.shock?'Allow the five-session event window to clear, then reassess.':s.check?.status==='mismatch'?'Data sources disagree. Check the chart manually before acting.':'Recheck after the next daily close. A score alone cannot trigger a trade.')+(long?'':' Confirm share availability and borrow fees before considering a short.')+'</p></section>'
 }
 const zw=(s.res[0]||s.sup[0]);
 a+='<div class="columns"><section class="panel padded"><div class="spread"><h2>'+esc(s.nameP)+'</h2><small>Daily chart</small></div><p class="reason">'+esc(s.why)+'</p><div class="levels">'+[['Support',s.sup,'mint'],['Resistance',s.res,'rose']].map(([n,zs,cl])=>'<div><h3 class="'+cl+'">'+n+'</h3>'+(zs.length?zs.map(z=>'<div class="level" title="Band '+money(z.p-z.width)+' – '+money(z.p+z.width)+'"><span>'+money(z.p)+'</span><small>'+z.hits+' pivot'+(z.hits>1?'s':'')+' · '+z.age+'d ago</small></div>').join(''):'<div class="hint legend">No pivot in range</div>')+'</div>').join('')+'</div>'+(zw?'<p class="hint">Zone midpoint ± '+money(zw.width)+'. Daily levels are shown on both timeframes.</p>':'')+'<div class="legendrow legend"><span>EMA 20 <b>'+fmt(s.e20)+'</b></span><span>EMA 50 <b>'+fmt(s.e50)+'</b></span><span>SMA 200 <b>'+(s.sma?fmt(s.sma):'—')+'</b></span></div><div class="hint">20-day return <b class="'+color(s.ret)+'">'+pct(s.ret)+'</b> · vs SPY <b class="'+color(s.rs)+'">'+sig(s.rs)+' pp</b> · Turnover $'+fmt(s.avgD)+'M/day</div></section>';
 const pn=JL()?['Trend template','Relative strength','Setup','Volume','Market','Reward room']:['Trend alignment','Relative strength','Entry location','Candle & pattern','Volume','Target room','Market & slope'],pm=JL()?[25,20,20,10,5,20]:[28,15,12,15,10,15,5];
 a+='<section class="panel padded"><div class="spread"><h2>'+(JL()?'Multi-Edge score':'Score breakdown')+'</h2><div class="row">'+(JL()?'<span class="'+col+'">'+dir(k)+' '+m.score+'</span><span class="muted">other side '+m.other+'</span>':'<span class="mint">L '+s.side.L.score+'</span><span class="rose">S '+s.side.S.score+'</span>')+'</div></div><p class="reason">'+dir(k)+' side · '+m.score+' points out of 100'+(JL()&&m.setup?' · '+esc(m.setup):'')+'</p>'+(JL()?'<p class="hint">Edges at this price: '+(m.edges.length?m.edges.map(esc).join(' · '):'none')+'</p>':'')+pn.map((n,j)=>{let x=m.parts[j],top=pm[j];return '<div class="breakdown"><span>'+n+'</span><div class="meter"><i style="width:'+(x/top*100)+'%;background:'+c+'"></i></div><span class="ar num">'+x+'/'+top+'</span></div>'}).join('')+'<p class="legend hint">Scores rank the setup. They do not estimate a win rate. See the track record for real outcomes.</p></section></div>';
 const ck=s.check||{status:'unverified'},ckc={ok:'up',mismatch:'down',unverified:'gold'}[ck.status],ckt={ok:'✓ Cross-checked',mismatch:'✗ Sources disagree',unverified:'Unverified'}[ck.status];
 a+='<div class="panel padded"><div class="spread"><h2>Price checks</h2><span class="'+ckc+'">'+ckt+'</span></div><p class="reason">Yahoo Finance close '+money(s.p)+(ck.otherClose?' · '+esc(ck.source)+' close '+money(ck.otherClose):'')+' · '+short(db.asOf)+' volume '+s.vol.toLocaleString('en-US')+' · '+s.ohlc+' daily sessions loaded.</p><p class="hint legend">'+(ck.status==='unverified'?'Neither Nasdaq nor Stooq returned enough matching sessions to compare, so this symbol is shown but not independently verified.':'The last '+ck.compared+' closes were compared with '+esc(ck.source)+'. The largest difference was '+ck.maxDiff+'% on '+short(ck.worstDate)+' (limit '+(db.rules?0.5:0.5)+'%).'+(ck.status==='mismatch'?' New plans are blocked until the sources agree.':''))+'</p><div class="linkrow">'+sources(s)+outlink('https://www.tradingview.com/chart/?symbol='+encodeURIComponent((s.ex==='NASDAQ'?'NASDAQ':s.ex==='AMEX'?'AMEX':'NYSE')+':'+s.t.replace('-','.')),'TradingView')+'</div></div>';
 a+='<div class="spread"><button id="prev" class="button" '+(i<=0?'disabled':'')+'>← Previous</button><button class="smallbtn" id="back">Rankings ↑</button><button id="next" class="button" '+(i>=state.results.length-1?'disabled':'')+'>Next →</button></div>';
 $('detail').innerHTML=a;
 $('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);$('back').onclick=()=>$('watch').scrollIntoView({behavior:'smooth'});
 $('period').onclick=e=>{if(!e.target.dataset.n||e.target.disabled)return;state.interval=+e.target.dataset.n;detail()};
 $('layers').onclick=e=>{let btn=e.target.closest('[data-layer]');if(!btn)return;const k=btn.dataset.layer;state.flags[k]=!state.flags[k];draw()};
 if($('acct')){const upd=()=>{sizing.acct=Math.max(0,+$('acct').value||0);sizing.risk=Math.max(0,+$('riskp').value||0);localStorage.setItem('echvent.sizing',JSON.stringify(sizing));const box=$('acct').closest('.planbox').querySelector('.sizing .out'),tmp=document.createElement('div');tmp.innerHTML=sizeBox(p);box.innerHTML=tmp.querySelector('.out').innerHTML};$('acct').oninput=$('riskp').oninput=upd}
 draw()
}

function jlawPlan(s,k,m,p,col,long,last){
 const base=/Tight/.test(m.setup||''),g=m.geo||{};
 let a='<section class="panel padded planbox"><div class="spread"><h2 class="'+col+'">Multi-Edge '+dir(k).toLowerCase()+' · '+esc(m.setup)+'</h2><span class="chip">'+short(db.next)+' only</span></div><div class="metrics">'+[['Entry trigger',p.entry,base?(long?'Break of the base high':'Break of the base low'):(long?'Above the pullback day high':'Below the bounce day low'),'blue'],['Stop loss',p.stop,p.risk.toFixed(2)+' USD · '+p.riskPct.toFixed(1)+'% of entry','rose'],['Take profit 1',p.tp1,p.rr1.toFixed(2)+'R · '+p.method1+' (sell into strength)','mint'],['Take profit 2',p.tp2,p.rr2.toFixed(2)+'R · '+p.method2,'mint']].map(([name,val,txt,cl])=>'<div><span class="label">'+name+'</span><b class="'+cl+'">'+money(val)+'</b><small>'+esc(txt)+'</small></div>').join('')+'</div>';
 if(base&&g.base)a+='<div class="reason"><strong>'+(long?'Buy':'Short')+' only on the break of the '+(s.bars.length-g.base[0])+'-session base</strong> ($'+fmt(g.base[2])+'–$'+fmt(g.base[1])+', '+g.base[3].toFixed(1)+'% wide). Do not '+(long?'buy':'short')+' inside the base. Do not chase: skip it if price is already '+(long?'above':'below')+' '+money(p.noChase)+' (4% past the trigger). The stop sits just '+(long?'under the base low':'over the base high')+'.</div>';
 else a+='<div class="reason"><strong>Multiple Edge Trading Area.</strong> '+m.edges.length+' edges line up here: '+m.edges.map(esc).join(', ')+'. Enter when price '+(long?'trades above':'trades below')+' '+money(p.entry)+', confirming the area held. The stop is under the whole support area, not on it. Skip it if price runs past '+money(p.noChase)+' first.</div>';
 a+='<div class="reason">One swing, then out: sell part at TP1 into strength, more at TP2, and trail the rest with a close '+(long?'below':'above')+' the 10-day average ('+money(p.trail10)+') or 20-day ('+money(p.trail20)+'). '+regimeLine(k)+' 3-month return vs SPY '+sig(m.rs63)+' pp · '+m.fromHigh.toFixed(1)+'% below the 52-week high.</div>';
 a+=(long?'':'<div class="reason muted">Confirm share availability and borrow fees before shorting.</div>')+sizeBox(p)+'</section>';
 return a;
}
function linear(prices){
 let n=prices.length,mid=(n-1)/2,avg=prices.reduce((a,b)=>a+b,0)/n,m=prices.reduce((a,y,i)=>a+(i-mid)*y,0)/prices.reduce((a,y,i)=>a+(i-mid)**2,0);
 return [avg-m*mid,avg+m*mid]
}
function draw(){
 const s=active(),host=$('chart');if(!s||!host)return;
 const wk=state.interval===-1,flags=state.flags,plan=model(s).plan;
 const opts=[['zones','S / R','#51d5b3'],['trend',wk?'20W trend':'50D trend','#ba9cff'],['pattern','Pattern','#efc073'],['ema',wk?'EMA 10/20':JL()?'SMA 10/20/50':'EMA 20/50','#7eb8ff'],['plan','Plan','#dfe7f0']];
 $('layers').innerHTML=opts.filter(([k])=>!(k==='pattern'&&(wk||(JL()?!(s.jlaw.geo?.base||s.jlaw.geo?.tl):!s.lines.length)))&&!(k==='plan'&&!plan)).map(([k,l,c])=>'<button class="toggle '+(flags[k]?'on':'')+'" data-layer="'+k+'" aria-pressed="'+flags[k]+'"><i style="background:'+c+'"></i>'+l+'</button>').join('');
 const all=wk?s.weekly.map(w=>w.slice(1)):s.bars,ds=wk?s.weekly.map(w=>w[0]):dates.slice(-s.bars.length),len=all.length,n=wk?len:Math.min(state.interval,len),start=len-n,series=all.slice(start),bars=series.map((b,i)=>[ds[start+i],...b]);
 const W=Math.max(260,host.clientWidth-(window.innerWidth<=570?8:24)),H=host.clientHeight||345,tiny=W<490;
 const axis=tiny?59:76,left=tiny?4:9,right=W-axis,top=14,bottom=H-79,volTop=bottom+15,volBase=H-25,priceH=bottom-top;
 const pad=plan&&flags.plan?(tiny?14:32):10,stepX=(right-left-pad)/n,x=i=>left+stepX*(i-start+.5),bw=Math.max(1.1,Math.min(16,.66*stepX));
 let low=Math.min(...series.map(b=>b[2])),high=Math.max(...series.map(b=>b[1])),span=high-low||1;
 const zones=flags.zones?[...s.sup.slice(0,2).map((z,i)=>({...z,sig:'S'+(i+1),cl:'#4cddb0'})),...s.res.slice(0,2).map((z,i)=>({...z,sig:'R'+(i+1),cl:'#fa8296'}))].filter(z=>z.p>=low-.19*span&&z.p<=high+.19*span):[];
 let plans=plan&&flags.plan?[['TP2',plan.tp2,'#50dfb6'],['TP1',plan.tp1,'#50dfb6'],['Entry',plan.entry,'#82bfff'],['Stop',plan.stop,'#ff8796']]:[];
 let rng=[low,high,...plans.map(v=>v[1]),...zones.map(z=>z.p)];
 low=Math.min(...rng);high=Math.max(...rng);span=high-low||1;high+=.075*span;low-=.075*span;
 const y=v=>top+(high-v)/(high-low)*priceH,maxVol=Math.max(...series.map(b=>b[4]))||1;
 const line=(a,b,c,d,cl,width=1,dash='',alpha=1)=>'<line x1="'+a+'" x2="'+c+'" y1="'+b+'" y2="'+d+'" stroke="'+cl+'" stroke-width="'+width+'" stroke-dasharray="'+dash+'" opacity="'+alpha+'"/>';
 const rect=(a,b,w,h,c,extra='')=>'<rect x="'+a+'" y="'+b+'" width="'+w+'" height="'+h+'" fill="'+c+'" '+extra+'/>';
 const txt=(a,b,t,c='#91a7be',anchor='start',size=11)=>'<text x="'+a+'" y="'+b+'" fill="'+c+'" text-anchor="'+anchor+'" font-size="'+size+'">'+esc(t)+'</text>';
 const poly=(pts,c,sw=1.5,dash='')=>'<polyline fill="none" stroke="'+c+'" stroke-linecap="round" stroke-linejoin="round" stroke-width="'+sw+'" stroke-dasharray="'+dash+'" points="'+pts.map(([i,p])=>x(i).toFixed(2)+','+y(p).toFixed(2)).join(' ')+'"/>';
 let out='<svg viewBox="0 0 '+W+' '+H+'" style="font-family:var(--num)" role="img" aria-label="'+s.t+' '+(wk?'weekly':'daily')+' candles, volume and selected analysis overlays"><defs><clipPath id="clip"><rect x="'+left+'" y="0" width="'+(right-left)+'" height="'+(bottom+6)+'"/></clipPath></defs>';
 const ticks=Math.min(n-1,Math.max(3,Math.floor((right-left)/105)));
 for(let j=0;j<=ticks;j++){
  let i=start+Math.round((n-1)*j/ticks),a=x(i),dt=ds[i],label=(wk||n>=126)?months[Number(dt.slice(5,7))-1]+' ’'+dt.slice(2,4):months[Number(dt.slice(5,7))-1]+' '+Number(dt.slice(-2));
  out+=line(a,top,a,volBase,'#1f2d3c');out+=txt(a,H-6,label,'#94a8bd',j===0?'start':j===ticks?'end':'middle',tiny?10:11)
 }
 let stockY=y(s.p);for(let j=0;j<=5;j++){let val=low+(high-low)*j/5,b=y(val);out+=line(left,b,right,b,'#243241');if(Math.abs(stockY-b)>17)out+=txt(W-4,b+4,fmt(val),'#92a8be','end',tiny?10:11)}
 out+=line(left,volBase,right,volBase,'#263647')+line(left,bottom+8,right,bottom+8,'#263647');
 out+='<g clip-path="url(#clip)">';
 for(let z of zones){let py=y(z.p);out+=rect(left,y(z.p+z.width),right-left,Math.max(2,y(z.p-z.width)-y(z.p+z.width)),z.cl,'opacity=".085"');out+=line(left,py,right,py,z.cl,1,'5 4',.72)}
 if(flags.ema){
  if(JL()&&!wk){[[10,'#9aa8b8'],[20,'#4fd1a5'],[50,'#77bfff']].forEach(([k,cl])=>{let v=[];for(let i=k-1;i<len;i++){let t=0;for(let j=i-k+1;j<=i;j++)t+=all[j][3];v.push([i,t/k])}out+=poly(v.filter(p=>p[0]>=start),cl,1.4)})}
  else [wk?10:20,wk?20:50].forEach((k,j)=>{let f=all[0][3];let v=all.map((b,i)=>[i,f+=(b[3]-f)*2/(k+1)]);out+=poly(v.slice(start),j?'#e6a2f7':'#77bfff',1.55)})
 }
 if(flags.trend){let t=s.trend;if(wk){let [b0,b1]=linear(all.slice(-20).map(b=>b[3]));t=[[len-20,b0],[len-1,b1]]}out+=poly(t,'#b69afa',1.8,'7 4')}
 const c1='#46d5ae',c2='#fb788a';
 for(let i=0;i<n;i++){let [o,h,l,c]=series[i],a=x(i+start),cl=c>=o?c1:c2;out+=line(a,y(h),a,y(l),cl,Math.min(1.4,Math.max(.7,bw*.43)))+rect(a-bw/2,Math.min(y(o),y(c)),bw,Math.max(1.05,Math.abs(y(o)-y(c))),cl)}
 if(!wk&&flags.pattern&&JL()){const g=s.jlaw.geo||{};if(g.base&&g.base[0]>=start-1){const x0=x(Math.max(g.base[0],start))-stepX/2,x1=x(len-1)+stepX/2;out+=rect(x0,y(g.base[1]),x1-x0,Math.max(2,y(g.base[2])-y(g.base[1])),'#ffd07e','opacity=".13" stroke="#ffd07e" stroke-opacity=".7"')}if(g.tl)out+=poly(g.tl,'#ffd07e',2,'6 4')}
 else if(!wk&&flags.pattern){
  s.lines.forEach((points,j)=>{out+=poly(points,'#ffd07e',2,j===1&&s.nameP.startsWith('Double')?'5 4':'');if(points.length>2||s.nameP==='Pullback'||s.nameP==='Relief rally'||s.nameP.startsWith('Double'))out+=points.map(([i,val])=>'<circle cx="'+x(i)+'" cy="'+y(val)+'" r="3" fill="#ffcf80" stroke="#352714"/>').join('')})
 }
 out+='</g>';
 for(let i=0;i<n;i++){const [o,h,l,c,v]=series[i];let hgt=(volBase-volTop)*v/maxVol;out+=rect(x(i+start)-bw/2,volBase-hgt,bw,hgt,c>=o?c1:c2,'opacity=".52"')}
 const lastc=s.chg>=0?c1:c2;
 out+=line(left,stockY,right,stockY,lastc,1,'2 4',.8)+rect(right+1,stockY-10,axis-1,20,lastc,'rx="3"')+txt(W-4,stockY+4,fmt(s.p),'#081a21','end',tiny?10:12);
 // Plan labels sit on the left edge, S/R labels on the right edge, each with its own collision list,
 // and a label never drifts more than 40px from its level (it is dropped instead).
 const occ={l:[],r:[]};
 function flag(label,p,cl,dash,level=false){
  const side=level?'r':'l',orig=y(p),used=occ[side];let py=orig,tries=0;
  while(used.some(v=>Math.abs(v-py)<17)&&tries<8){tries++;py=orig+Math.ceil(tries/2)*10*(tries%2?1:-1)}
  if(used.some(v=>Math.abs(v-py)<17)||Math.abs(py-orig)>40||py<6||py>bottom)return;
  used.push(py);const w=Math.max(64,(label.length+fmt(p).length+1)*6.4+12),a=level?right-w-6:left+4;
  if(!level)out+=line(a+3,orig,right,orig,cl,1.2,dash,.93);
  if(Math.abs(py-orig)>1)out+=level?line(a,py,a-8,orig,cl,1,'',.88):line(a+w,py,a+w+10,orig,cl,1,'',.88);
  out+=rect(a,py-8,w,16,'#101a25','stroke="'+cl+'" stroke-opacity=".48" rx="3"')+txt(a+5,py+3.5,label+' '+fmt(p),cl,'start',10);
 }
 for(const [l,p,c] of plans)flag(l,p,c,'4 4');
 for(const z of zones)flag(z.sig,z.p,z.cl,'',true);
 out+='<g id="cross" style="display:none;pointer-events:none"><line id="cx" y1="'+top+'" y2="'+volBase+'" stroke="#b4cadd" stroke-dasharray="3 4" opacity=".75"/><circle id="cy" r="3.7" fill="#fff" stroke="#101923"/></g></svg>';
 host.innerHTML=out;
 function read(i){let [d,o,h,l,c,v]=bars[i],val=[wk?'Week ending '+day(d):day(d),'O '+fmt(o),'H '+fmt(h),'L '+fmt(l),'C '+fmt(c),'Vol '+compact(v)];$('read').innerHTML=val.map((a,j)=>'<span class="'+(j===4?(c>=o?'up':'down'):'')+'">'+a+'</span>').join('')}
 read(n-1);
 const svg=host.querySelector('svg');
 svg.onpointermove=e=>{let box=svg.getBoundingClientRect(),px=(e.clientX-box.left)*W/box.width,i=Math.max(0,Math.min(n-1,Math.round((px-left)/stepX-.5))),a=x(i+start);$('cross').style.display='';$('cx').setAttribute('x1',a);$('cx').setAttribute('x2',a);$('cy').setAttribute('cx',a);$('cy').setAttribute('cy',y(series[i][3]));read(i)};
 svg.onpointerleave=()=>{$('cross').style.display='none';read(n-1)}
}

// ------------------------------------------------------------------ table, CSV
const first=(arr,i)=>arr[i]?.p??'';
function rows(){
 return state.results.map((s,i)=>{
  const k=side(s),m=model(s),p=m.plan;
  return [s.t,i+1,dir(k),m.score,statuses[status(s)],s.p,s.chg.toFixed(2)+'%',trend(s.d),trend(s.w),s.nameP,first(s.sup,0),first(s.res,0),s.rv.toFixed(2),s.rs.toFixed(2),s.side.L.score,s.side.S.score,p?.entry??'',p?.stop??'',p?.tp1??'',p?.tp2??'',p?.rr1??'',p?.rr2??'',m.reasons.join(' / '),s.name,s.ex,s.sector,first(s.sup,1),first(s.res,1),first(s.sup,2),first(s.res,2),s.atr,s.e20,s.e50,s.sma??'',s.rsi,s.avgD,s.vol,s.beta??'',s.earnDate??'',s.check?.status??'',s.why,db.asOf,db.version]
 })
}
const fields=['Ticker','Rank','Side','Score','Status','Close','1D','Daily','Weekly','Pattern','Support 1','Resistance 1','RVOL','20D vs SPY (pp)','Long','Short','Entry','Stop','TP1','TP2','TP1 (R)','TP2 (R)','Reasons to wait','Company','Exchange','Sector','Support 2','Resistance 2','Support 3','Resistance 3','ATR 14','EMA 20','EMA 50','SMA 200','RSI 14','20D turnover (USD M)','Volume','Beta 1Y','Earnings','Price check','Pattern notes','As of','Version'];
function matrix(){
 $('tableTitle').textContent='Rankings · '+state.results.length+' stocks · '+(state.side==='A'?'Best side':dir(state.side));
 $('table').innerHTML='<table><thead><tr>'+fields.slice(0,23).map(f=>'<th>'+esc(f)+'</th>').join('')+'</tr></thead><tbody>'+rows().map(r=>'<tr>'+r.slice(0,23).map((v,i)=>'<td class="'+(i===2?dc(r[2][0]):i===6?color(parseFloat(v)):'')+'">'+(i===0?'<button data-open="'+v+'">'+v+' ↗</button>':v===''?'—':esc(v))+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
 $('table').onclick=e=>{if(e.target.dataset.open){$('matrix').close();choose(e.target.dataset.open,true)}};$('matrix').showModal()
}
function saveCsv(){
 let content=[fields,...rows()].map(row=>row.map(v=>{let c=String(v);if(/^[=+\-@\t\r]/.test(c)&&isNaN(+c))c="'"+c;return '"'+c.replace(/"/g,'""')+'"'}).join(',')).join('\r\n');
 const url=URL.createObjectURL(new Blob(['﻿'+content],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='EchVent-'+db.asOf+'-v'+db.version+'-'+({A:'both',L:'long',S:'short'}[state.side])+'.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2500)
}

// ------------------------------------------------------------------ track record
async function showTrack(){
 $('trackDlg').showModal();
 let t;try{t=await getJSON('data/track.json')}catch(e){$('trackBody').innerHTML='<p>No track record yet. It starts with the first published plan.</p>';return}
 const sm=t.summary||{},v=(x,suf='%')=>x==null?'—':x+suf,oc=o=>/TP2/.test(o)?'up':/Stopped|stop/.test(o)?'down':/TP1/.test(o)?'mint':'muted';
 $('trackBody').innerHTML='<p>Every conditional plan the scanner has published, scored against the sessions that followed. A plan is valid for one session. Gaps through the trigger are skipped. When a stop and a target trade on the same day, the stop is assumed first. R assumes half the position exits at TP1 and half at TP2, with the original stop on the rest, and a '+(20)+'-session time limit.</p>'
  +'<div class="tiles">'+[['Plans',sm.plans??0,''],['Triggered',sm.triggered??0,''],['Reached TP1',v(sm.tp1Rate),'mint'],['Reached TP2',v(sm.tp2Rate),'mint'],['Stopped first',v(sm.stopRate),'rose'],['Average R',v(sm.avgR,'R'),sm.avgR>0?'mint':sm.avgR<0?'rose':''],['Still open',sm.open??0,''],['Not triggered',sm.notTriggered??0,'']].map(([a,b,c])=>'<div><span class="label">'+a+'</span><b class="'+c+'">'+b+'</b></div>').join('')+'</div>'
  +(t.byMode?'<p class="hint">'+[['EV','EchVent rules'],['JL','Multi-Edge mode']].map(([k,l])=>{const b=t.byMode[k]||{};return '<b>'+l+'</b>: '+(b.plans||0)+' plans, '+(b.triggered||0)+' triggered, TP1 '+v(b.tp1Rate)+', stopped '+v(b.stopRate)+', average '+v(b.avgR,'R')}).join(' · ')+'</p>':'')+(t.records.length?'<div class="tablewrap"><table><thead><tr><th>Ticker</th><th>Signal</th><th>Mode</th><th>Side</th><th>Score</th><th>Entry</th><th>Stop</th><th>TP1</th><th>TP2</th><th>Outcome</th><th>R</th><th>Exit</th></tr></thead><tbody>'+t.records.map(r=>'<tr><td>'+esc(r.t)+'</td><td>'+esc(r.date)+'</td><td>'+(r.mode==='JL'?'Multi-Edge':'EchVent')+'</td><td class="'+dc(r.side)+'">'+dir(r.side)+'</td><td>'+r.score+'</td><td>'+fmt(r.entry)+'</td><td>'+fmt(r.stop)+'</td><td>'+fmt(r.tp1)+'</td><td>'+fmt(r.tp2)+'</td><td class="'+oc(r.outcome||'')+'">'+esc(r.outcome)+'</td><td>'+(r.r==null?'—':sig(r.r))+'</td><td>'+esc(r.exitDate||'')+'</td></tr>').join('')+'</tbody></table></div>':'<p class="muted">No plans have been published yet.</p>');
}

// ------------------------------------------------------------------ method
function methodText(){
 const f=db.screen?.filter||{},r=db.rules||{};
 $('methodBody').innerHTML=`
<h3>Universe: the ${esc(db.screen?.name||'')} screen</h3>
<p>Every weekday after the US close, the scanner pulls US-listed common stocks from Yahoo Finance's screener and applies the same rules as the TradingView screen: <b>price above its 200-day SMA</b>, <b>market cap above $${big(f.min_market_cap||0)}</b>, <b>1-year beta above ${f.min_beta_1y}</b> (daily returns against SPY over 252 sessions) and <b>price × volume over the last month above $${big(f.min_turnover_1m||0)}</b> (sum of close × volume over ${f.turnover_sessions} sessions). On ${day(db.asOf)}, ${db.screen?.screened??'?'} stocks were screened and ${items.length} passed. Beta and turnover are computed here, so they can differ slightly from TradingView's figures.</p>
<h3>Data and price checks</h3>
<p>Daily candles are split-adjusted, not dividend-adjusted, from Yahoo Finance. For every symbol that passes, the last 20 closes are compared with Nasdaq's published history, or with Stooq when Nasdaq has no data. If any close differs by more than ${r?0.5:0.5}%, the symbol is flagged and cannot produce a plan. Symbols neither source could confirm are marked Unverified. Benchmarks are SPY and QQQ.</p>
<h3>Trade rules</h3>
<p>Each stock gets a long and a short score. “Best side” shows the higher score, with long first on ties. A plan needs an aligned daily trend, a weekly trend that does not oppose it, a score of at least ${r.min_score}, a signal candle that closes beyond its open in the outer 40% of its range, price within ${r.max_ext_atr} ATR of the 20-day EMA, at least $${r.min_turnover_musd}M daily turnover, relative volume of at least ${r.min_rvol}× and initial risk between ${r.risk_atr_min} and ${r.risk_atr_max} ATR.</p>
<p>For a long, the trigger is one cent above the signal high and the stop is 0.15 ATR below the low. Shorts are the mirror image. A plan is good for the next session only (${short(db.next)}). Do not chase a gap through the trigger, and cancel if the stop trades first.</p>
<p>1R is the distance from entry to stop. A barrier is a pivot zone ahead of the trigger with at least two pivots, or with one pivot in the last 45 sessions. TP1 is the near edge of the first barrier, or ${r.tp1_default_r}R when there is none within ${r.tp1_barrier_max_r}R. TP2 is the next barrier edge at least 0.45R beyond TP1, capped at ${r.tp2_cap_r}R, or a ${r.tp2_default_r}R projection. Plans need at least ${r.min_rr1}R to TP1 and ${r.min_rr2}R to TP2. Every plan passes a level check: the stop, entry and targets must be in order, supports must sit below price and resistances above it.</p>
<h3>Event and market flags</h3>
<p>New plans are blocked after a daily move larger than 15% within five sessions, and when Yahoo lists earnings from the signal day through the next ${r.earnings_window_sessions} sessions. Earnings dates can move, so check them. The market regime is Risk-on when SPY and QQQ are both in daily uptrends and Risk-off when both are in downtrends. Plans against the regime are tagged “Against market”. Short borrow, spreads and fees are not checked.</p>
<h3>Multi-Edge mode</h3>
<p>The Multi-Edge switch ranks every stock with swing-trading rules built on moving averages, trend lines, channels and multiple-edge trading areas. It only trades with the trend: for longs, price is above the 50- and 200-day averages, the 50-day is above the 200-day and both are rising. Shorts are the mirror image. Leaders score higher: stronger than SPY over three months and close to the 52-week high.</p>
<ul><li><strong>Tight-range breakout.</strong> A base of at least 3 sessions, no more than ${(r.jlaw||{}).base_max_width_pct||5}% wide, near the highs. Buy only on the break of the base high, never inside it, and skip it if price is already 4% past the trigger. The stop goes just under the base and must be no more than ${(r.jlaw||{}).max_risk_pct_breakout||6}% away.</li>
<li><strong>M.E.T.A. pullback.</strong> At least ${(r.jlaw||{}).min_edges||3} edges at one price: a low-volume pullback, the 10-, 20- or 50-day average, an old resistance flipped to support, an up-trend line or a broken down-trend line, and a high-volume thrust day just before. Entry is above the pullback day's high. The stop goes under the whole support area, no more than ${(r.jlaw||{}).max_risk_pct_meta||8}% away.</li>
<li><strong>Exits.</strong> TP1 sells into strength at the next resistance, or 2R when none is near. TP2 is 3R. Trail the rest with a close below the 10- or 20-day average. TP1 must be at least ${(r.jlaw||{}).min_rr1||1.5}R.</li>
<li><strong>Points.</strong> Trend template 25, relative strength 20, setup quality 20, volume dry-up 10, market 5, reward room 20. A plan needs ${(r.jlaw||{}).min_score||65} points. In a market trending against the trade, only relative-strength leaders qualify. Volume on quarterly options-expiry Fridays is ignored.</li></ul>
<p>This is an automated rule set, not anyone's own picks or service.</p>
<h3>How the 100 points work</h3>
<ul><li><strong>Trend · 28.</strong> Daily alignment earns 16, mixed 6. Weekly alignment earns 12, mixed 5. A daily uptrend means close above EMA 20, EMA 20 above EMA 50, and EMA 20 rising over five sessions. Weekly uses EMA 10/20 with a two-week slope.</li>
<li><strong>Relative strength · 15.</strong> 7.5 points plus 0.85 per percentage point of 20-session outperformance against SPY (reversed for shorts), bounded to 0–15.</li>
<li><strong>Entry location · 12.</strong> Full marks from 0 to 1.65 ATR from EMA 20 in the trade direction. Wider distances score less.</li>
<li><strong>Candle &amp; pattern · 15.</strong> Up to 8 for the signal candle and 7 for an aligned pattern. Neutral formations earn 3.</li>
<li><strong>Volume · 10.</strong> Six times relative volume on a move in the trade direction, capped at 10. Other moves earn at most 5.</li>
<li><strong>Target room · 15.</strong> Both target minimums earn 15. Otherwise 9 for at least 1R to TP1, or 4 for 0.5R.</li>
<li><strong>Market &amp; slope · 5.</strong> SPY and QQQ each earn 2 for an aligned daily trend, 1 for mixed. An aligned 50-session slope adds 1.</li></ul>
<p>A score describes this rule set. It is not a probability. The Track record shows how published plans actually played out.</p>
<h3>Reading the chart</h3>
<p>Support and resistance come from confirmed seven-bar pivot highs and lows, grouped into zones no wider than 0.70 ATR and drawn 0.16 ATR either side of the median. Lone pivots older than 65 sessions are dropped unless they are the year's extreme. The trend overlay is a 50-session least-squares line. Patterns are checked in this order: 20-session breakout or breakdown, double top or bottom, compression across five 5-session blocks, five-session pullback, 25-session regression channel, then a tight 20-session range. They are rule-based readings, not certainties.</p>
<div id="benchlinks">${db.market.map(s=>'<div class="linkrow"><b>'+s.t+'</b>'+sources(s)+'</div>').join('')}</div>`;
}

boot();
