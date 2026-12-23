// Web page of the IN-18 clock: one static page (served from flash), filled by /api/state and saved with /save.
// The time-zone list lives here (label -> POSIX TZ string); the firmware only stores the POSIX string.
#pragma once

static const char WEB_PAGE[] = R"HTML(<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>IN-18 Clock</title>
<style>
:root{--bg:#141110;--card:#1e1a18;--line:#2f2926;--text:#eee6df;--dim:#9a8f87;--acc:#ff8a2a;--acc2:#ffb066;--ok:#6cc070;--bad:#e0625a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:560px;margin:0 auto;padding:16px 16px 96px}
header{text-align:center;padding:12px 0 4px}
.clock{font:300 54px/1 "Courier New",monospace;letter-spacing:4px;color:var(--acc);text-shadow:0 0 6px #ff6a00,0 0 22px #ff5a0099}
.date{color:var(--dim);margin-top:6px}
.chips{display:flex;flex-wrap:wrap;gap:6px;justify-content:center;margin:12px 0 4px}
.chip{font-size:13px;padding:3px 10px;border-radius:99px;background:var(--card);border:1px solid var(--line);color:var(--dim)}
.chip b{color:var(--text);font-weight:600}.chip.ok b{color:var(--ok)}.chip.bad b{color:var(--bad)}
nav{display:flex;gap:4px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:4px;margin:16px 0;position:sticky;top:6px;z-index:2}
nav button{flex:1;border:0;background:none;color:var(--dim);padding:9px 4px;border-radius:9px;font:inherit;font-size:14px;cursor:pointer}
nav button.on{background:var(--acc);color:#1a0d00;font-weight:600}
section{display:none}section.on{display:block}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:4px 16px;margin-bottom:12px}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:13px 0;border-bottom:1px solid var(--line)}
.row:last-child{border-bottom:0}
.row.col{flex-direction:column;align-items:stretch}
.lbl{display:flex;flex-direction:column}.lbl small{color:var(--dim);font-size:13px}
.head{display:flex;justify-content:space-between;align-items:center;gap:8px}.val{color:var(--acc2);font-variant-numeric:tabular-nums}
input[type=text],input[type=password],select{width:100%;background:#151210;color:var(--text);border:1px solid var(--line);border-radius:9px;padding:10px;font:inherit}
input:focus,select:focus{outline:2px solid var(--acc);outline-offset:-1px}
select.sm{width:auto}
input[type=range]{width:100%;accent-color:var(--acc);height:28px}
.sw{position:relative;width:48px;height:28px;flex:none}
.sw input{opacity:0;width:0;height:0}
.sw span{position:absolute;inset:0;background:#3a332f;border-radius:99px;transition:.2s;cursor:pointer}
.sw span:before{content:"";position:absolute;width:22px;height:22px;left:3px;top:3px;background:#fff;border-radius:50%;transition:.2s}
.sw input:checked+span{background:var(--acc)}.sw input:checked+span:before{transform:translateX(20px)}
.seg{display:flex;background:#151210;border:1px solid var(--line);border-radius:10px;padding:3px;gap:3px}
.seg label{flex:1;text-align:center}.seg input{display:none}
.seg span{display:block;padding:8px 2px;border-radius:7px;cursor:pointer;color:var(--dim);font-size:14px}
.seg input:checked+span{background:var(--acc);color:#1a0d00;font-weight:600}
input[type=color]{width:56px;height:36px;border:1px solid var(--line);border-radius:9px;background:none;padding:2px;cursor:pointer}
.swatches{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.swatches i{width:28px;height:28px;border-radius:50%;cursor:pointer;border:2px solid #0000}
.swatches i:hover{border-color:#fff}
.btn{border:1px solid var(--line);background:#2a2421;color:var(--text);border-radius:10px;padding:10px 16px;font:inherit;cursor:pointer}
.btn:hover{border-color:var(--acc)}
.nets{margin-top:8px;display:flex;flex-direction:column;gap:4px;max-height:220px;overflow:auto}
.nets div{display:flex;justify-content:space-between;padding:8px 10px;border-radius:8px;background:#151210;cursor:pointer}
.nets div:hover{background:#2a2421}.nets small{color:var(--dim)}
.pw{position:relative}.pw input{padding-right:60px}.pw button{position:absolute;right:6px;top:6px;background:none;border:0;color:var(--dim);cursor:pointer;padding:6px}
.hint{color:var(--dim);font-size:13px;margin:8px 0}
.bar{position:fixed;left:0;right:0;bottom:0;background:#141110ee;border-top:1px solid var(--line);padding:12px 16px;backdrop-filter:blur(6px)}
.bar .in{max-width:560px;margin:0 auto;display:flex;align-items:center;gap:12px}
.bar .msg{flex:1;color:var(--dim);font-size:14px}
.save{background:var(--acc);color:#1a0d00;border:0;border-radius:10px;padding:12px 28px;font:inherit;font-weight:700;cursor:pointer}
.save:disabled{opacity:.4;cursor:default}
nav{flex-wrap:wrap}nav button{flex:1 0 22%}
.tubes{display:grid;grid-template-columns:repeat(6,1fr);gap:6px;margin-top:8px}.tubes label{text-align:center;color:var(--dim);font-size:13px}.tubes select{padding:8px 2px;text-align:center}
.kv{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:14px}.kv span{color:var(--dim)}.kv b{font-weight:500;text-align:right;overflow-wrap:anywhere}
.sat{display:grid;grid-template-columns:52px 1fr 34px;gap:8px;align-items:center;font-size:13px;padding:2px 0}.sat i{height:8px;border-radius:4px;background:var(--bad)}.sat i.m{background:var(--acc)}.sat i.g{background:var(--ok)}
pre{margin:8px 0;padding:10px;background:#151210;border-radius:9px;font:12px/1.5 "Courier New",monospace;max-height:320px;overflow:auto;white-space:pre-wrap;word-break:break-all}
.dis{opacity:.45;pointer-events:none}
</style></head><body><div class="wrap">
<header><div class="clock" id="clk">--:--:--</div><div class="date" id="dt">&nbsp;</div>
<div class="chips"><span class="chip" id="cSrc">Time source <b>-</b></span><span class="chip" id="cGps">GPS <b>-</b></span>
<span class="chip" id="cRtc">RTC <b>-</b></span><span class="chip" id="cWifi">Wi-Fi <b>-</b></span></div></header>

<nav><button type="button" data-t="disp" class="on">Display</button><button type="button" data-t="night">Night</button>
<button type="button" data-t="leds">Lights</button><button type="button" data-t="time">Time</button><button type="button" data-t="wifi">Wi-Fi</button>
<button type="button" data-t="care">Care</button><button type="button" data-t="gps">GPS</button><button type="button" data-t="update">Update</button></nav>

<form id="f" autocomplete="off">
<section id="disp" class="on"><div class="card">
 <div class="row col"><div class="head"><span>Tube brightness</span><span class="val" id="vBright"></span></div>
  <input type="range" name="bright" min="1" max="10"></div>
 <div class="row"><div class="lbl">24-hour time<small>Off = 12-hour (1:00 PM shows as 01)</small></div><label class="sw"><input type="checkbox" name="h24"><span></span></label></div>
 <div class="row"><div class="lbl">Show the date<small>DD.MM.YY for 3 seconds every minute</small></div><label class="sw"><input type="checkbox" name="date"><span></span></label></div>
</div><div class="card"><div class="row"><div class="lbl">Tube test<small>Runs all digits on every tube for 20 seconds</small></div><button type="button" class="btn" id="test">Run test</button></div></div>
</section>

<section id="night"><div class="card">
 <div class="row"><div class="lbl">Night mode<small>Dims the tubes and turns the lights off</small></div><label class="sw"><input type="checkbox" name="night"><span></span></label></div>
 <div id="nightOpts">
 <div class="row"><span>Starts at</span><select class="sm" name="nfrom"></select></div>
 <div class="row"><span>Ends at</span><select class="sm" name="nto"></select></div>
 <div class="row col"><div class="head"><span>Tube brightness at night</span><span class="val" id="vNbright"></span></div>
  <input type="range" name="nbright" min="0" max="10"></div>
 </div></div>
</section>

<section id="leds"><div class="card">
 <div class="row col"><span>Light under the tubes</span>
  <div class="seg"><label><input type="radio" name="lmode" value="0"><span>Off</span></label><label><input type="radio" name="lmode" value="1"><span>Colour</span></label>
  <label><input type="radio" name="lmode" value="2"><span>Rainbow</span></label><label><input type="radio" name="lmode" value="3"><span>Breathing</span></label></div></div>
 <div id="ledOpts">
 <div class="row col" id="rowCol"><div class="head"><span>Colour</span><input type="color" name="lrgb"></div><div class="swatches" data-for="lrgb"></div></div>
 <div class="row col" id="rowBcol"><div class="head"><span>Breathing colour</span><input type="color" name="brgb"></div><div class="swatches" data-for="brgb"></div></div>
 <div class="row col"><div class="head"><span>Brightness</span><span class="val" id="vLbright"></span></div>
  <input type="range" name="lbright" min="0" max="120"></div>
 <div class="row col"><span>LED type (bit timing) - change if the light flickers or shows wrong colours</span>
  <div class="seg"><label><input type="radio" name="ltim" value="0"><span>WS2812</span></label><label><input type="radio" name="ltim" value="1"><span>WS2811 fast</span></label>
  <label><input type="radio" name="ltim" value="2"><span>WS2811 slow</span></label><label><input type="radio" name="ltim" value="3"><span>WS2811D-F5</span></label></div></div>
 <div class="row col"><span>Colour order - change if red and green are swapped</span>
  <div class="seg"><label><input type="radio" name="lgrb" value="1"><span>GRB</span></label><label><input type="radio" name="lgrb" value="0"><span>RGB</span></label></div></div>
 </div></div>
</section>

<section id="time"><div class="card">
 <div class="row col"><span>Time zone</span><select name="tz" id="tz"></select>
  <div class="hint">Summer time is switched automatically where your region uses it.</div></div>
 <div class="row"><div class="lbl">Set from this phone<small id="stInfo">Takes the time of this device, no internet needed. Also corrects the RTC chip.</small></div><button type="button" class="btn" id="setT">Set time</button></div>
 <div class="row col"><span>Time sources</span><div class="hint" style="margin:0">GPS is used first (only with a fix, coordinates in Ukraine and 60 seconds of stable data), then the internet (when Wi-Fi is connected), then the clock's own RTC chip, which keeps time without power.</div></div>
</div></section>

<section id="wifi"><div class="card">
 <div class="row col"><div class="head"><span>Network</span><button type="button" class="btn" id="scan" style="padding:6px 12px">Search</button></div>
  <input type="text" name="ssid" placeholder="Network name">
  <div class="nets" id="nets"></div></div>
 <div class="row col"><span>Password</span><div class="pw"><input type="password" name="pass" id="pass" placeholder="Empty = keep saved password"><button type="button" id="eye">show</button></div></div>
 <div class="row col"><div class="hint" style="margin:0" id="wInfo"></div></div>
</div><div class="card">
 <div class="row col"><div class="lbl">Password of the clock's own access point<small>8 to 63 Latin letters, digits or signs. The clock restarts; then connect to it with the new password.</small></div>
  <input type="text" name="appass" maxlength="63" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Empty = keep the current password" style="margin-top:8px"><div class="hint" id="apDef" style="display:none;color:var(--bad)">The factory password is still in use. It is public, so set your own.</div></div>
</div></section>

<section id="care"><div class="card">
 <div class="row col"><div class="lbl">Tube recovery<small>Burns one weak digit per tube without a break. Tubes set to "time" keep showing the time.</small></div>
  <div class="tubes" id="rTubes"></div></div>
 <div class="row"><span>Duration</span><select class="sm" id="rH"><option value="1">1 hour</option><option value="2">2 hours</option><option value="4" selected>4 hours</option><option value="8">8 hours</option><option value="12">12 hours</option><option value="24">24 hours</option><option value="48">48 hours</option></select></div>
 <div class="row"><div class="lbl"><span id="rInfo">Not running</span><small>Starts at once, no need to press Save</small></div><button type="button" class="btn" id="rGo">Start</button></div>
</div><div class="card">
 <div class="row"><div class="lbl">Nightly care<small>Burns the digits the clock rarely shows</small></div><label class="sw"><input type="checkbox" name="care"><span></span></label></div>
 <div id="careOpts"><div class="row"><span>Starts at</span><select class="sm" name="cfrom"></select></div>
 <div class="row col"><div class="head"><span>Duration</span><span class="val" id="vCmin"></span></div><input type="range" name="cmin" min="5" max="120" step="5"></div></div>
</div></section>

<section id="gps"><div class="card">
 <div class="row col"><b id="gDiag">Loading...</b></div>
 <div class="row col"><div class="kv" id="gKv"></div></div>
 <div class="row col"><span>Satellites (signal, dB-Hz)</span><div id="gSats"></div></div>
</div><div class="card"><div class="row col"><div class="head"><span>Received data</span><button type="button" class="btn" id="gHold" style="padding:6px 12px">Pause</button></div>
 <pre id="gLog"></pre><div class="hint" style="margin:0">Newest line at the bottom. A line that starts with ! arrived damaged.</div></div></div></section>

<section id="update"><div class="card">
 <div class="row"><div class="lbl"><span>Firmware <b id="uVer">-</b></span><small id="uSt"></small></div></div>
 <div class="row col"><span>Update password</span><input type="password" id="uPass" autocomplete="off"></div>
 <div class="row col"><div class="head"><div class="lbl">From GitHub<small>This phone or computer downloads it and passes it to the clock</small></div><button type="button" class="btn" id="uGit">Check</button></div></div>
 <div class="row col"><div class="lbl">From a file<small>IN18Clock.bin</small></div><input type="file" id="uFile" style="margin-top:8px;max-width:100%"><div class="hint" id="uInfo">No file chosen</div>
  <progress id="uBar" max="100" value="0" style="width:100%;display:none"></progress><button type="button" class="btn" id="uGo" disabled>Install</button></div>
 <div class="hint">The tubes stay dark during the update. Do not switch the clock off. If the new firmware does not start, the clock goes back to the old one by itself.</div>
</div><div class="card">
 <div class="row"><div class="lbl">Previous firmware<small id="uBackI"></small></div><button type="button" class="btn" id="uBack">Go back</button></div>
 <div class="row col"><div class="lbl">New update password<small>8 to 40 characters. Enter the current one above.</small></div><input type="password" id="uNew" autocomplete="off" style="margin:8px 0"><button type="button" class="btn" id="uSet">Change password</button><div class="hint" id="uMsg"></div></div>
</div></section>
</form>
</div>

<div class="bar"><div class="in"><span class="msg" id="msg">All changes saved</span><button class="save" id="save" disabled>Save</button></div></div>

<script>
const TZ=[
["UTC",[["UTC (no summer time)","UTC0"]]],
["Europe",[["London, Dublin, Lisbon","GMT0BST,M3.5.0/1,M10.5.0"],["Berlin, Paris, Rome, Madrid, Warsaw, Prague, Vienna, Amsterdam, Stockholm","CET-1CEST,M3.5.0,M10.5.0/3"],
 ["Kyiv, Helsinki, Riga, Vilnius, Tallinn, Bucharest, Sofia, Athens","EET-2EEST,M3.5.0/3,M10.5.0/4"],["Chisinau","EET-2EEST,M3.5.0,M10.5.0/3"],
 ["Istanbul, Minsk, Moscow","<+03>-3"]]],
["Africa",[["Casablanca","<+01>-1"],["Lagos","WAT-1"],["Johannesburg","SAST-2"],["Cairo","EET-2EEST,M4.5.5/0,M10.5.4/24"],["Nairobi","EAT-3"]]],
["Asia",[["Jerusalem, Tel Aviv","IST-2IDT,M3.4.4/26,M10.5.0"],["Dubai, Baku, Tbilisi, Yerevan","<+04>-4"],["Tehran","<+0330>-3:30"],
 ["Tashkent, Almaty, Karachi","<+05>-5"],["India","IST-5:30"],["Kathmandu","<+0545>-5:45"],["Dhaka","<+06>-6"],["Bangkok, Jakarta, Hanoi","<+07>-7"],
 ["Beijing, Hong Kong, Singapore, Taipei, Manila","<+08>-8"],["Tokyo, Seoul","<+09>-9"]]],
["Australia / Pacific",[["Perth","AWST-8"],["Darwin","ACST-9:30"],["Adelaide","ACST-9:30ACDT,M10.1.0,M4.1.0/3"],["Brisbane","AEST-10"],
 ["Sydney, Melbourne, Canberra, Hobart","AEST-10AEDT,M10.1.0,M4.1.0/3"],["Auckland","NZST-12NZDT,M9.5.0,M4.1.0/3"],["Honolulu","HST10"]]],
["Americas",[["St. John's (Newfoundland)","NST3:30NDT,M3.2.0,M11.1.0"],["Halifax","AST4ADT,M3.2.0,M11.1.0"],["São Paulo, Buenos Aires","<-03>3"],
 ["Santiago","<-04>4<-03>,M9.1.6/24,M4.1.6/24"],["New York, Toronto, Miami","EST5EDT,M3.2.0,M11.1.0"],["Bogotá, Lima","<-05>5"],
 ["Chicago, Winnipeg","CST6CDT,M3.2.0,M11.1.0"],["Mexico City","CST6"],["Denver, Calgary","MST7MDT,M3.2.0,M11.1.0"],["Phoenix","MST7"],
 ["Los Angeles, Vancouver, Seattle","PST8PDT,M3.2.0,M11.1.0"],["Anchorage","AKST9AKDT,M3.2.0,M11.1.0"]]]];
const $=s=>document.querySelector(s),f=$('#f');let dirty=false,loaded=false;
const COLS=['#ff5000','#ff2200','#ffb000','#ffffff','#00c060','#00b0ff','#0040ff','#8020ff','#ff0080'];
function pad(n){return String(n).padStart(2,'0')}
function utc(v){const m=v.replace(/^(<[^>]*>|[A-Za-z]+)/,'').match(/^([+-]?)(\d+)(?::(\d+))?/);if(!m)return 'UTC';
 const neg=m[1]!='-',h=+m[2],mi=+(m[3]||0);return (h||mi)?'UTC'+(neg?'-':'+')+h+(mi?':'+pad(mi):''):'UTC±0'}
for(const n of ['nfrom','nto','cfrom']){const s=f[n];for(let h=0;h<24;h++)s.add(new Option(pad(h)+':00',h))}
function fillTz(cur){const s=$('#tz');s.innerHTML='';let found=false;
 for(const [g,l] of TZ){const og=document.createElement('optgroup');og.label=g;for(const [n,v] of l){const o=new Option(utc(v)+'  '+n,v);if(v==cur)found=true;og.append(o)}s.append(og)}
 if(!found&&cur){const o=new Option('Custom ('+cur+')',cur);s.prepend(o)}s.value=cur}
document.querySelectorAll('.swatches').forEach(w=>{for(const c of COLS){const i=document.createElement('i');i.style.background=c;
 i.onclick=()=>{f[w.dataset.for].value=c;change()};w.append(i)}});
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('on',x==b));
 document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id==b.dataset.t));location.hash=b.dataset.t});
if(location.hash){const b=document.querySelector('nav button[data-t="'+location.hash.slice(1)+'"]');if(b)b.click()}
let APN='',LMAX=120,rec=false,hold=false;
const RT=[1,2,3,4,5,6].map(i=>{const l=document.createElement('label'),s=document.createElement('select');l.append('V'+i,s);s.add(new Option('time','-'));
 for(let k=0;k<10;k++)s.add(new Option(k,k));$('#rTubes').append(l);return s});
function view(){
 $('#vBright').textContent=f.bright.value*10+'%';
 $('#vNbright').textContent=f.nbright.value==0?'Off':f.nbright.value*10+'%';
 $('#vLbright').textContent=Math.round(f.lbright.value/LMAX*100)+'%';
 $('#nightOpts').classList.toggle('dis',!f.night.checked);
 $('#vCmin').textContent=f.cmin.value+' min';$('#careOpts').classList.toggle('dis',!f.care.checked);
 const m=f.lmode.value;$('#ledOpts').classList.toggle('dis',m=='0');
 $('#rowCol').style.display=m=='1'?'':'none';$('#rowBcol').style.display=m=='3'?'':'none'}
function change(){view();if(!loaded)return;dirty=true;$('#save').disabled=false;$('#msg').textContent='Unsaved changes'}
const own=e=>e.target.closest('#rTubes')||e.target.closest('#update')||e.target.id=='rH';
f.addEventListener('input',e=>own(e)||change());f.addEventListener('change',e=>own(e)||change());
function chip(id,txt,cls){const e=$(id);e.querySelector('b').textContent=txt;e.className='chip '+(cls||'')}
async function poll(){try{const r=await fetch('/api/state');const d=await r.json();
 $('#clk').textContent=d.valid?d.time:'--:--:--';$('#dt').textContent=d.valid?d.date:'Waiting for a time source';
 chip('#cSrc',d.src,d.src=='none'?'bad':'ok');chip('#cGps',d.gps,d.gps=='trusted'?'ok':d.gps=='not trusted'?'bad':'');chip('#cRtc',d.rtc?'ok':'not found',d.rtc?'ok':'bad');
 chip('#cWifi',d.wifi.up?d.wifi.ip:'not connected',d.wifi.up?'ok':'bad');
 $('#wInfo').innerHTML=d.wifi.up?'Connected to <b>'+esc(d.wifi.ssid)+'</b> ('+d.wifi.rssi+' dBm). Address: <b>http://'+d.host+'.local</b> or <b>http://'+d.wifi.ip+'</b>'
  :(d.s.ssid?'Trying to connect to <b>'+esc(d.s.ssid)+'</b>...':'Not set up. Pick your network above.')+' Setup access point: <b>'+esc(d.ap)+'</b>';
 APN=d.ap;$('#apDef').style.display=d.apDef?'':'none';
 if(!loaded){const s=d.s;LMAX=d.ledMax;f.lbright.max=LMAX;
  for(const k of ['bright','nbright','lbright','ssid','lrgb','brgb','cfrom','cmin'])f[k].value=s[k];
  for(const k of ['h24','date','night','care'])f[k].checked=s[k];f.nfrom.value=s.nfrom;f.nto.value=s.nto;f.lmode.value=s.lmode;f.ltim.value=s.ltim;f.lgrb.value=s.lgrb;fillTz(s.tz);
  if(d.rec.left)[...d.rec.d].forEach((c,i)=>RT[i].value=c);
  view();loaded=true}
 fwShow(d.fw);
 rec=d.rec.left>0;$('#rGo').textContent=rec?'Stop':'Start';
 $('#rInfo').textContent=rec?'Running: '+[...d.rec.d].map((c,i)=>c=='-'?'':'V'+(i+1)+' = '+c).filter(x=>x).join(', ')+'. '+Math.floor(d.rec.left/60)+' h '+pad(d.rec.left%60)+' min left':'Not running';
}catch(e){chip('#cWifi','no answer','bad')}}
function esc(s){return String(s).replace(/[&<>"]/g,c=>'&#'+c.charCodeAt(0)+';')}
$('#save').onclick=async()=>{const b=$('#save');b.disabled=true;$('#msg').textContent='Saving...';
 try{const r=await fetch('/save',{method:'POST',body:new URLSearchParams(new FormData(f))});const d=await r.json();if(!d.ok){b.disabled=false;$('#msg').textContent=d.error||'Could not save';return}dirty=false;const na=f.appass.value;f.pass.value=f.appass.value='';
  $('#msg').textContent=d.restart?(na?'Saved. The clock restarts. Connect to '+APN+' with the new password.':'Saved. The clock restarts to join the new network...'):'All changes saved';
  if(d.restart)setTimeout(()=>location.reload(),15000)}catch(e){b.disabled=false;$('#msg').textContent='Could not save, try again'}};
$('#test').onclick=()=>{fetch('/test');$('#test').textContent='Running...';setTimeout(()=>$('#test').textContent='Run test',20000)};
$('#rGo').onclick=async()=>{const d=RT.map(s=>s.value).join('');if(!rec&&d=='------'){$('#rInfo').textContent='Choose a digit for at least one tube';return}
 try{await fetch('/recover',{method:'POST',body:new URLSearchParams({d,h:rec?0:$('#rH').value})});poll()}catch(e){$('#rInfo').textContent='No answer, try again'}};
$('#setT').onclick=async()=>{const i=$('#stInfo');try{const r=await(await fetch('/settime',{method:'POST',body:new URLSearchParams({ms:Date.now()})})).json();
 i.textContent=r.ok?'Done: the clock now shows the time of this device'+(r.rtc?', the RTC chip is corrected too.':'. RTC chip not found.'):'The time of this device looks wrong';poll()}catch(e){i.textContent='No answer, try again'}};
$('#gHold').onclick=()=>{hold=!hold;$('#gHold').textContent=hold?'Resume':'Pause'};
async function gpsPoll(){if(!$('#gps').classList.contains('on')||hold)return;try{const g=await(await fetch('/api/gps')).json();
 $('#gDiag').textContent=g.diag;$('#gDiag').style.color=g.trusted?'var(--ok)':g.diag.startsWith('Not trusted')?'var(--bad)':'var(--acc2)';
 const df=g.diff,ad=Math.abs(df),off=df===undefined?'-':ad<2?'same':(df>0?'+':'-')+(ad<120?ad+' s':ad<7200?Math.round(ad/60)+' min':ad<172800?Math.round(ad/3600)+' h':Math.round(ad/86400)+' days');
 const rows=[['Time in the data (UTC)',g.utc||'none yet'],['The same in local time',g.local||'-'],['Difference from the clock',off],
  ['Fix',g.status=='A'?'yes':'no'],['Coordinates',g.lat===undefined?'-':g.lat.toFixed(4)+', '+g.lon.toFixed(4)+(g.ua?' (Ukraine)':' (outside Ukraine)')],['Used for the clock',g.trusted?'yes':'no'],['Fix type',['-','none','2D','3D'][g.fix]||'-'],['Satellites used',g.used],['HDOP',g.hdop||'-'],
  ['Sentences good / damaged',g.good+' / '+g.bad],['Last data',g.age<0?'never':g.age+' s ago'],['Module message',g.text||'-']];
 $('#gKv').innerHTML=rows.map(r=>'<span>'+r[0]+'</span><b>'+esc(r[1])+'</b>').join('');
 $('#gSats').innerHTML=g.sats.sort((a,b)=>b[2]-a[2]).map(s=>'<div class="sat"><span>'+esc(s[0])+' '+s[1]+'</span><i class="'+(s[2]>=30?'g':s[2]>=25?'m':'')+'" style="width:'+Math.min(100,s[2]*2)+'%"></i><span>'+(s[2]||'-')+'</span></div>').join('')||'<small class="hint">None</small>';
 const l=$('#gLog');l.textContent=g.log.join('\n');l.scrollTop=l.scrollHeight}catch(e){$('#gDiag').textContent='No answer from the clock'}}
setInterval(gpsPoll,2000);
let fwBin=null,fwSig=null,fwUrl='',fwVer='',busy=false,waitBoot=0;
function fwShow(w){if(!w)return;if(waitBoot&&Date.now()>waitBoot){waitBoot=0;dirty=false;location.hash='update';location.reload();return}
 fwUrl=w.url;fwVer=w.v;$('#uVer').textContent=w.v;$('#uSt').textContent='Built '+w.b+(w.wait?'. New: on probation, '+w.wait+' s left. Keep the power on':'');
 $('#uBack').disabled=!w.back||busy;$('#uBackI').textContent=w.back?'Kept in the second memory slot':'None stored yet'}
async function fwPost(u,o){const r=await fetch(u,{method:'POST',body:new URLSearchParams({pass:$('#uPass').value,...o})});return r.json()}
function fwRestart(i){i.textContent='Done, the clock restarts. If this page does not come back in a minute, connect to the clock again and reload it.';waitBoot=Date.now()+6000}
$('#uFile').onchange=async()=>{const x=$('#uFile').files[0],i=$('#uInfo');fwBin=fwSig=null;$('#uGo').disabled=true;if(!x){i.textContent='No file chosen';return}
 if(x.size>1966080){i.textContent='The file is too large. Choose IN18Clock.bin or IN18Clock.ino.bin, not the merged one';return}
 const b=new Uint8Array(await x.arrayBuffer()),m=new TextDecoder('latin1').decode(b).match(/IN18CLOCK-FW:(\d[\w.-]*)\|/);
 if(b[0]!=0xE9||b[12]!=5||b[13]!=0||!m){i.textContent='This is not the IN-18 clock firmware';return}
 fwBin=x;i.textContent='Version '+m[1]+', '+Math.round(x.size/1024)+' KB';$('#uGo').disabled=false};
function vcmp(a,b){a=a.split('.');b=b.split('.');for(let k=0;k<3;k++){const d=(parseInt(a[k])||0)-(parseInt(b[k])||0);if(d)return d}return 0}
$('#uGit').onclick=async()=>{const i=$('#uInfo'),g=$('#uGit');if(busy)return;g.disabled=true;fwBin=fwSig=null;$('#uGo').disabled=true;$('#uFile').value='';i.textContent='Asking GitHub...';
 try{const o={cache:'no-store',signal:AbortSignal.timeout(90000)},r=await fetch(fwUrl+'latest.json',o);if(!r.ok)throw 0;const l=await r.json(),c=vcmp(l.version,fwVer);
  if(c<0)i.textContent='GitHub has '+l.version+', the clock already has a newer one';
  else{i.textContent='Downloading version '+l.version+'...';const q=await fetch(fwUrl+l.file,o);if(!q.ok)throw 0;const b=await q.blob();
   if(b.size!=l.size)i.textContent='The download is incomplete or GitHub is still updating. Try again in 5 minutes';
   else{fwBin=b;fwSig=l;$('#uGo').disabled=false;i.textContent=(c?'New version ':'The clock already has this version: ')+l.version+' ('+Math.round(b.size/1024)+' KB). Downloaded, press Install'+(c?'':' to write it again')+'. '+(l.notes||'')}}
 }catch(e){i.textContent='No internet on this device. Leave this page open, switch to a network with internet, press Check, then connect to the clock again and press Install.'}g.disabled=false};
$('#uGo').onclick=async()=>{const i=$('#uInfo'),g=$('#uGo'),p=$('#uBar');if(!fwBin||busy)return;busy=true;g.disabled=true;
 const end=t=>{busy=false;g.disabled=false;p.style.display='none';i.textContent=t};
 try{const a=await fwPost('/fw/auth');if(!a.ok)return end(a.error)}catch(e){return end('No answer from the clock. Connect to it and press Install again')}
 const q=new XMLHttpRequest();q.open('POST','/update');q.setRequestHeader('X-Pass',encodeURIComponent($('#uPass').value));q.setRequestHeader('Content-Type','application/octet-stream');
 if(fwSig){q.setRequestHeader('X-Ver',fwSig.version);q.setRequestHeader('X-Sha',fwSig.sha256);q.setRequestHeader('X-Sig',fwSig.sig)}
 p.style.display='';q.upload.onprogress=e=>{p.value=e.loaded/e.total*100;i.textContent=e.loaded<e.total?'Sending: '+Math.round(p.value)+'%':'Checking...'};
 q.onload=()=>{let r={};try{r=JSON.parse(q.responseText)}catch(e){}if(!r.ok)return end(r.error||'The update failed, the old firmware stays');busy=false;p.style.display='none';fwRestart(i)};
 q.onerror=()=>end('The connection broke. Check the version above: if it has not changed, try again');q.send(fwBin)};
$('#uBack').onclick=async()=>{const i=$('#uMsg');if(!confirm('Start the previous firmware?'))return;try{const r=await fwPost('/fw/back');r.ok?fwRestart(i):i.textContent=r.error}catch(e){i.textContent='No answer, try again'}};
$('#uSet').onclick=async()=>{const i=$('#uMsg');try{const r=await fwPost('/fw/pass',{new:$('#uNew').value});i.textContent=r.ok?'Password changed':r.error;if(r.ok){$('#uPass').value=$('#uNew').value;$('#uNew').value=''}}catch(e){i.textContent='No answer, try again'}};
$('#eye').onclick=()=>{const p=$('#pass');p.type=p.type=='password'?'text':'password';$('#eye').textContent=p.type=='password'?'show':'hide'};
function bars(r){return r>-55?'▂▄▆█':r>-67?'▂▄▆':r>-78?'▂▄':'▂'}
async function scan(){const n=$('#nets');n.innerHTML='<small>Searching...</small>';$('#scan').disabled=true;
 for(let i=0;i<20;i++){const d=await (await fetch('/api/scan')).json();
  if(d.nets){n.innerHTML='';if(!d.nets.length)n.innerHTML='<small>No networks found</small>';
   for(const w of d.nets){const e=document.createElement('div');e.innerHTML='<span>'+esc(w.ssid)+(w.lock?' 🔒':'')+'</span><small>'+bars(w.rssi)+'</small>';
    e.onclick=()=>{f.ssid.value=w.ssid;change();n.innerHTML='';f.pass.focus()};n.append(e)}break}
  await new Promise(r=>setTimeout(r,800))}$('#scan').disabled=false}
$('#scan').onclick=scan;
window.onbeforeunload=()=>dirty?'':undefined;
poll();setInterval(poll,1000);
</script></body></html>)HTML";
