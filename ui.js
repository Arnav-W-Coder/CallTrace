const $ = id => document.getElementById(id);
const canvas = document.querySelector('canvas');
const names = ['Gateway', 'Cloudflare', 'Google'];
const colors = ['#60e6bc', '#8eb7ff', '#e3a3ff'];
const clock = t => new Date(t * 1000).toLocaleTimeString([], {hour12:false});
const ms = n => n == null ? '—' : Math.round(n) + ' ms';
let data, focusTime, sequence = 0, inspect;

function plot() {
  if (!data) return;
  const end = focusTime ? focusTime + 6 : data.now;
  const start = focusTime ? focusTime - 45 : end - Number($('period').value)*60;
  const rows = data.rows.filter(r => r[0] >= start && r[0] <= end);
  const w = canvas.clientWidth, h = canvas.clientHeight - 36;
  const scale = window.devicePixelRatio || 1;
  canvas.width = w * scale;
  canvas.height = (h + 36) * scale;
  const ctx = canvas.getContext('2d');
  ctx.scale(scale,scale);
  ctx.translate(0,10);
  const peak = rows.reduce((n,r) => Math.max(n,...r.slice(1)),100);
  const top = Math.ceil(peak/100)*100;
  const x = t => 42 + (w-52)*(t-start)/(end-start);
  ctx.font = '12px monospace';
  ctx.fillStyle = '#abbcd5';
  ctx.strokeStyle = '#283950';
  for (let i=0; i<=4; i++) {
    const y = h*i/4;
    ctx.fillText(top*(4-i)/4,0,y+4);
    ctx.beginPath();
    ctx.moveTo(42,y);
    ctx.lineTo(w-10,y);
    ctx.stroke();
  }
  ctx.fillText(clock(start),42,h+20);
  ctx.fillText(clock(end),w-70,h+20);
  for (const [t] of data.events) {
    if (t<start || t>end) continue;
    ctx.fillStyle = '#ffc77722';
    ctx.fillRect(x(t-15),0,x(t)-x(t-15),h);
    ctx.fillStyle = '#ffc777';
    ctx.fillRect(x(t),0,2,h);
  }
  colors.forEach((color,i) => {
    ctx.strokeStyle = ctx.fillStyle = color;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    let prev;
    for (const row of rows) {
      const v = row[i+1], t = row[0];
      if (v == null) { prev = null; continue; }
      const y = h*(1-v/top);
      if (prev && t-prev<=5) ctx.lineTo(x(t),y);
      else ctx.moveTo(x(t),y);
      ctx.fillRect(x(t)-1,y-1,2,2);
      prev = t;
    }
    ctx.stroke();
  });
  inspect = px => {
    const t = start + (px-42)*(end-start)/(w-52);
    const r = rows.find(row => Math.abs(row[0]-t)<=1.6);
    $('readout').textContent = r ? [clock(r[0]), ...names.map((n,i)=>n+' '+ms(r[i+1]))].join(' · ') : 'No sample here';
  };
}
canvas.onpointermove = e => inspect?.(e.offsetX);
window.onresize = plot;
function zoom(t) {
  focusTime = t;
  $('reset').hidden = !t;
  $('readout').textContent = t ? 'Freeze at '+clock(t)+' · Shading shows the preceding 15 seconds.' : 'Move over the plot to inspect a sample.';
  plot();
}
$('reset').onclick = () => zoom(null);

async function refresh() {
  const id = ++sequence;
  const query = '?m='+$('period').value;
  try {
    const response = await fetch('/report'+query);
    const next = await response.json();
    if (id !== sequence) return;
    data = next;
    const age = data.now - (data.rows.at(-1)?.[0] || 0);
    $('status').textContent = data.demo ? '● SIMULATED DATA' : age>8 ? 'Waiting for samples' : '● LIVE · '+clock(data.now);
    $('mark').disabled = data.demo || age>8;
    $('csv').href = '/data.csv'+query;
    $('stats').innerHTML = data.stats.map((s,i)=>
      '<div><span>'+names[i]+'</span><b>'+ms(s.p95)+'</b><small>p95 · '+s.missing+' missing / '+data.rows.length+'</small></div>').join('');
    $('hint').textContent = 'Select a report to zoom in. Metrics above cover the full range. Showing up to 50 reports.';
    $('events').replaceChildren();
    for (const [t,message] of data.events) {
      const button = document.createElement('button');
      button.className = 'event';
      const stamp = document.createElement('time');
      stamp.textContent = clock(t);
      button.append(stamp,message);
      button.onclick = () => zoom(t);
      $('events').append(button);
    }
    if (!data.events.length) $('hint').textContent = 'Allow 45 seconds for a baseline. Mark a freeze as soon as you notice it.';
    if (focusTime && !data.events.some(([t])=>t===focusTime)) zoom(null);
    plot();
  } catch {
    $('status').textContent = 'Disconnected · data may be stale';
    $('mark').disabled = true;
  }
}
$('period').onchange = () => { zoom(null); refresh(); };
$('mark').onclick = async () => {
  try {
    const r = await fetch('/mark',{method:'POST',headers:{'X-CallTrace':'1'}});
    if (!r.ok) throw Error();
    await refresh();
  } catch { alert('Could not save the freeze. Check the local server.'); }
};
refresh();
setInterval(()=>{ if (!data?.demo) refresh(); },3000);
