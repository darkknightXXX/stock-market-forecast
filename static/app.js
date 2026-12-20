"use strict";
const $ = id => document.getElementById(id);
const names = {AAPL:"Apple",NVDA:"NVIDIA",MSFT:"Microsoft",GOOGL:"Alphabet",AMZN:"Amazon",TSLA:"Tesla"};
const fmt = (n,k=2) => n.toLocaleString("ru-RU",{minimumFractionDigits:k,maximumFractionDigits:k});
const date = d => d.split("-").reverse().join(".");
const text = (id,s) => { $(id).textContent=s; };
const pressed = (b,v) => b.setAttribute("aria-pressed",String(v));
let symbol="AAPL", data, testing=false, request;
for (const key of Object.keys(names)) {
  const b=document.createElement("button");
  b.textContent=key;
  b.title=names[key];
  b.onclick=()=>{symbol=key;load();};
  $("symbols").append(b);
}
async function load(){
  request?.abort();
  const controller=request=new AbortController();
  for(const b of $("symbols").children) pressed(b,b.textContent===symbol);
  const horizon=Number($("horizon").value);
  data=null;
  $("quality").hidden=$("panel").hidden=true;
  $("status").hidden=false;
  text("status","Stocker обучает модель для "+symbol+"… Первый расчёт может занять несколько секунд.");
  try {
    const response=await fetch("/api/forecast",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({symbol,horizon,source:$("source").value}),signal:controller.signal});
    const result=await response.json();
    if(!response.ok) throw Error(typeof result.detail==="string"?result.detail:"Проверьте параметры.");
    if(controller!==request)return;
    data=result;
    render();
  } catch(e) {
    if(controller!==request)return;
    text("status","Ошибка загрузки. "+e.message+" ");
    const b=document.createElement("button"); b.textContent="Повторить"; b.onclick=load; $("status").append(b);
  }
}
function render(){
  const [d,last]=data.history.at(-1),[f,end]=data.future.at(-1), change=(end/last-1)*100;
  $("status").hidden=true;
  $("quality").hidden=$("panel").hidden=false;
  text("company",names[symbol]+" · "+symbol);
  text("subtitle",(data.source==="snapshot"?"Снимок":"Онлайн")+" на "+date(d)+" · "+data.history.length+" "+(data.history.length%10===1 && data.history.length%100!==11?"наблюдение":"набл.")+" · USD");
  text("lastDate","Закрытие "+date(d)); text("last","$"+fmt(last));
  text("endDate","Прогноз на "+date(f));text("end","$"+fmt(end));
  text("delta",(change>0?"+":"")+fmt(change)+" %");$("delta").className=change<0?"down":"up";
  const row=(name,s)=>"<tr><td>"+name+"</td><td>"+fmt(s.mae,3)+"</td><td>"+fmt(s.mape,3)+"</td></tr>";
  $("scores").innerHTML=row("Stocker · LSTM",data.model)+row("Предыдущее закрытие",data.baseline);
  const diff=data.model.mae-data.baseline.mae;
  text("verdict",diff===0?"Средняя абсолютная ошибка одинакова.":"По MAE точнее "+(diff>0?"предыдущее закрытие":"Stocker")+". Разница — $"+fmt(Math.abs(diff),3)+".");
  draw();
}
function draw(){
  if(!data)return;
  pressed($("prediction"),!testing);pressed($("check"),testing);$("rangeLabel").hidden=testing;
  text("series",testing?"Stocker · на один день":"Прогноз Stocker");
  const history=data.history.slice(testing?-data.validation.length:-Number($("range").value));
  const points=testing?history:history.concat(data.future);
  const model=testing?data.validation:[history.at(-1),...data.future];
  const values=history.concat(model).map(p=>p[1]);
  const svg=$("chart"),w=svg.clientWidth,h=svg.clientHeight;
  const hi=Math.max(...values),lo=Math.min(...values),step=Math.max((hi-lo)/4,0.01);
  const width=w-68, dx=width/(points.length-1);
  const x=i=>48+dx*i,y=v=>20+(hi-v)/(4*step)*(h-57);
  const path=(p,start=0)=>p.map((a,i)=>(i?"L":"M")+x(start+i).toFixed(2)+" "+y(a[1]).toFixed(2)).join("");
  const cut=x(history.length-1);
  const label=(a,b,s,align="start")=>'<text x="'+a+'" y="'+b+'" fill="#5c6e86" font-size="12" text-anchor="'+align+'">'+s+'</text>';
  let html='<defs><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#255ced" stop-opacity=".16"/><stop offset="1" stop-color="#255ced" stop-opacity=".01"/></linearGradient></defs>';
  for(let i=0;i<5;i++){
    const v=hi-i*step;
    html+=label(0,y(v)+4,fmt(v,step<2?1:0))+'<path stroke="#e1e8f1" d="M48 '+y(v)+'H'+(w-20)+'"/>';
  }
  const ticks=w<550?2:5;
  for(let i=0;i<=ticks;i++){
    const j=Math.round(i*(points.length-1)/ticks);
    html+=label(x(j),h-10,date(points[j][0]).slice(0,6)+points[j][0].slice(2,4),i===ticks?"end":i?"middle":"start");
  }
  if(!testing)html+='<rect fill="#fff3e4" opacity=".7" x="'+cut+'" y="12" width="'+(w-20-cut)+'" height="'+(h-49)+'"/><path d="M'+cut+' 12V'+(h-37)+'" stroke="#dfa367" stroke-dasharray="3 4"/>';
  html+='<path d="'+path(history)+'L'+cut+' '+(h-37)+'H48Z" fill="url(#wash)"/>';
  for(const [p,start,color,dash] of [[history,0,"#255ced","none"],[model,testing?0:history.length-1,"#d26b0f","6 4"]]){
    html+='<path fill="none" stroke="'+color+'" stroke-width="2.4" stroke-linejoin="round" stroke-dasharray="'+dash+'" d="'+path(p,start)+'"/><circle fill="'+color+'" stroke="white" stroke-width="2" r="5" cx="'+x(start+p.length-1)+'" cy="'+y(p.at(-1)[1])+'"/>';
  }
  svg.innerHTML=html+'<path id="cursor" stroke="#789" stroke-dasharray="3 3"/>';
  $("tip").hidden=true;
  svg.onpointermove=e=>{
    const i=Math.max(0,Math.min(points.length-1,Math.round((e.clientX-svg.getBoundingClientRect().left-48)/dx)));
    $("cursor").setAttribute("d","M"+x(i)+" 10V"+(h-37));
    const [day,value]=points[i];
    text("tip",date(day)+"\n"+(i<history.length?"Факт":"Прогноз")+"  $"+fmt(value)+(testing?"\nStocker  $"+fmt(model[i][1]):""));
    $("tip").hidden=false;
    $("tip").style.left=Math.min(w-$("tip").offsetWidth,x(i)+6)+"px";
  };
  svg.onpointerleave=()=>{$("tip").hidden=true;$("cursor").removeAttribute("d");};
}
$("csv").onclick=()=>{
  const rows=["date,symbol,forecast_usd",...data.future.map(([d,p])=>[d,symbol,p.toFixed(2)].join(","))];
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([rows.join("\r\n")],{type:"text/csv"}));
  a.download=symbol+"-"+data.future.length+".csv";a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
$("prediction").onclick=()=>{testing=false;draw();};
$("check").onclick=()=>{testing=true;draw();};
$("source").onchange=$("horizon").onchange=load;
$("range").onchange=draw;
window.addEventListener("resize",draw);
load();
