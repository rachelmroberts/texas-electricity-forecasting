// Client-side charts use embedded saved data; controls never refit models.
(() => {
  const colors = ['#858981', '#b38c58', '#3d7178'];
  const models = ['SARIMA with drift', 'Weather employment SARIMAX', 'Weather employment certifications SARIMAX'];
  const quarter = date => `${date.slice(0,4)} Q${Math.floor((Number(date.slice(5,7))-1)/3)+1}`;
  const fmt = n => Number(n).toLocaleString(undefined,{maximumFractionDigits:3});
  const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');

  function chart(id, series, unit, band=null, bars=false) {
    const host = document.getElementById(id);
    const W=1000,H=380,L=80,R=36,T=36,B=44;
    const dates = [...new Set(series.flatMap(s=>s.points.map(p=>p.x)))].sort();
    const values = series.flatMap(s=>s.points.map(p=>p.y)).filter(Number.isFinite);
    if(band) values.push(...band.flatMap(p=>[p.low,p.high]));
    let lo = bars?0:Math.min(...values), hi=Math.max(...values);
    const pad=(hi-lo)*.09||1; if(!bars)lo-=pad; hi+=pad;
    const x = i => L+(W-L-R)*(bars?(i+.5)/dates.length:i/Math.max(1,dates.length-1));
    const y = v => H-B-(v-lo)/(hi-lo)*(H-B-T);
    let svg=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(unit)} chart"><title>${esc(unit)}</title>`;
    for(let i=0;i<=5;i++) {
      const v=lo+(hi-lo)*i/5, py=y(v);
      const tick = v.toLocaleString(undefined,{maximumFractionDigits:hi-lo<1?3:1});
      svg+=`<line x1="${L}" y1="${py}" x2="${W-R}" y2="${py}" stroke="#deded3"/><text x="${L-12}" y="${py+5}" text-anchor="end" font-size="14" fill="#555d59">${tick}</text>`;
    }
    svg+=`<text x="${L}" y="17" font-size="14" fill="#555d59">${esc(unit)}</text>`;
    const stride = bars?1:Math.max(1,Math.ceil(dates.length/(host.clientWidth<600?5:8)));
    dates.forEach((d,i)=>{ if(i%stride===0) svg+=`<text x="${x(i)}" y="${H-B+25}" text-anchor="middle" font-size="12" fill="#526b7b">${esc(bars?d:quarter(d))}</text>`; });
    if(band) {
      const points=band.map(p=>`${x(dates.indexOf(p.x))},${y(p.high)}`).concat([...band].reverse().map(p=>`${x(dates.indexOf(p.x))},${y(p.low)}`)).join(' ');
      svg+=`<polygon points="${points}" fill="#3d7178" opacity=".14"/>`;
    }
    series.forEach(s=>{
      if(bars) s.points.forEach((p,i)=>{
        const bw=(W-L-R)/dates.length*.5;
        svg+=`<rect x="${x(dates.indexOf(p.x))-bw/2}" y="${y(p.y)}" width="${bw}" height="${y(0)-y(p.y)}" fill="${s.color}" rx="4"/><text x="${x(dates.indexOf(p.x))}" y="${y(p.y)-10}" text-anchor="middle" font-size="16" fill="#153345">${fmt(p.y)}</text>`;
      });
      else svg+=`<polyline points="${s.points.map(p=>`${x(dates.indexOf(p.x))},${y(p.y)}`).join(' ')}" fill="none" stroke="${s.color}" stroke-width="2.8" stroke-linejoin="round"/>`;
    });
    svg+=`<line class="hover-line" x1="0" x2="0" y1="${T}" y2="${H-B}" stroke="#526b7b" stroke-dasharray="3 4" visibility="hidden"/></svg>`;
    host.innerHTML=svg+'<div class="chart-tooltip"></div><div class="legend">'+series.map(s=>`<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join('')+(band?'<span><i style="background:#bddbdc"></i>Conditional 95% interval</span>':'')+'</div>';
    const el=host.querySelector('svg'),tip=host.querySelector('.chart-tooltip'),line=host.querySelector('.hover-line');
    el.addEventListener('pointermove',event=>{
      const rect=el.getBoundingClientRect(), px=(event.clientX-rect.left)/rect.width*W;
      const index=Math.max(0,Math.min(dates.length-1,bars?Math.floor((px-L)/(W-L-R)*dates.length):Math.round((px-L)/(W-L-R)*(dates.length-1))));
      const d=dates[index]; let text=bars?d:quarter(d);
      series.forEach(s=>{const p=s.points.find(p=>p.x===d); if(p)text+=`\n${s.name}: ${fmt(p.y)}`;});
      const interval=band?.find(p=>p.x===d); if(interval)text+=`\n95% range: ${fmt(interval.low)}–${fmt(interval.high)}`;
      tip.textContent=text;tip.style.display='block';tip.style.left=Math.min(Math.max(0,event.clientX-rect.left+14),Math.max(0,rect.width-280))+'px';tip.style.top='22px';
      line.setAttribute('x1',x(index));line.setAttribute('x2',x(index));line.setAttribute('visibility','visible');
    });
    el.addEventListener('pointerleave',()=>{tip.style.display='none';line.setAttribute('visibility','hidden');});
  }

  function raw() {
    const field=document.getElementById('series-choice').value;
    const label={total_sales_mwh:'Retail consumption (million MWh)',ln_sales:'Natural log consumption',d4_ln_sales:'Seasonal log difference',cumulative_certified_projects:'Recorded certified projects'}[field];
    chart('series-chart',[{name:label,color:colors[2],points:DATA.quarterly.filter(r=>Number.isFinite(r[field])).map(r=>({x:r.quarter,y:r[field]/(field==='total_sales_mwh'?1e6:1)}))}],label);
  }
  function comparison() {
    const kind=document.getElementById('evaluation-choice').value, rows=DATA[kind];
    chart('comparison-chart',models.map((m,i)=>({name:`Model ${i+1}`,color:colors[i],points:[{x:`Model ${i+1}`,y:(rows.find(r=>r.model===m)[kind==='validation'?'pooled_RMSE':'RMSE'])/1e6}]})),'RMSE (million MWh)',null,true);
    document.getElementById('evaluation-note').textContent={holdout:'2021 Q3–2026 Q2: one origin, 20 quarters ahead, fitted through 2021 Q2. Model 3 wins.',rolling:'Five annual origins, four quarters ahead each, 20 errors per model over the recent period. Model 3 wins.',validation:'Three common overlapping origins within training, 20 quarters ahead each. Model 1 wins; overlapping errors are dependent.'}[kind];
  }
  function forecast() {
    const selected=document.getElementById('scenario-choice').value;
    const paths=['No new certifications','Recent certification pace','Twice recent certification pace'];
    const series=[{name:'Observed consumption',color:'#526b7b',points:DATA.quarterly.filter(r=>r.quarter>='2020-01-01').map(r=>({x:r.quarter,y:r.total_sales_mwh/1e6}))}];
    const visible=selected==='all'?paths:[selected];
    visible.forEach(path=>series.push({name:path,color:colors[paths.indexOf(path)],points:DATA.scenarios.filter(r=>r.scenario===path).map(r=>({x:r.quarter,y:r.mean/1e6}))}));
    let band=null;
    if(selected!=='all'&&document.getElementById('show-interval').checked)band=DATA.scenarios.filter(r=>r.scenario===selected).map(r=>({x:r.quarter,low:r.lower95/1e6,high:r.upper95/1e6}));
    document.getElementById('show-interval').disabled=selected==='all';
    chart('forecast-chart',series,'Consumption (million MWh per quarter)',band);
    const ends=visible.map(path=>{const rows=DATA.scenarios.filter(r=>r.scenario===path);return `${path}: ${fmt(rows.at(-1).mean/1e6)} million MWh`;});
    document.getElementById('scenario-note').textContent='2031 Q2 — '+ends.join('; ')+'.'+(selected==='all'?' Intervals are hidden while comparing paths.':'');
  }
  function init() {
    raw();comparison();forecast();
    document.getElementById('series-choice').addEventListener('change',raw);
    document.getElementById('evaluation-choice').addEventListener('change',comparison);
    document.getElementById('scenario-choice').addEventListener('change',forecast);
    document.getElementById('show-interval').addEventListener('change',forecast);
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
