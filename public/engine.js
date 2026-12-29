// Half-hourly home energy scheduler. Prices in c/kWh, CO2 in g/kWh, energy in kWh per half hour.
const N=48, EXPORT=18.5, LIMIT=6 /* 12 kW per half hour */, ETA=0.95, WEAR=2;
const SEASON={w:{house:11,hp:20,pv:0.7,rise:8.6,set:16.2},s:{house:9.5,hp:10,pv:2.6,rise:7,set:19.5},u:{house:8,hp:3,pv:3.8,rise:5,set:21.9}};
const zero=()=>Array(N).fill(0), sum=a=>a.reduce((s,x)=>s+x,0), hr=i=>i/2;
function shape(w,total){const a=Array.from({length:N},(_,i)=>w(hr(i))),t=sum(a);return a.map(v=>v/t*total)}
function inputs(o){
 const S=SEASON[o.season],out=o.day==='out';
 const house=shape(h=>h<7?.35:h<9?1.2:h<17?(out?.45:1):h<22?1.7:.7,S.house-1.5);
 const heat=shape(h=>h<5?.4:h<9?1.6:h<16?(out?.5:1):h<22?1.5:.6,S.hp);
 const pv=o.kit.pv?shape(h=>{const m=h+.25;return m>S.rise&&m<S.set?Math.sin(Math.PI*(m-S.rise)/(S.set-S.rise)):0},S.pv*o.size.pv):zero();
 return {house,heat,pv}}
function run(o,smart){
 const {house,heat,pv}=inputs(o),k=o.kit,co=o.goal==='co2';
 const load=house.slice(),hp=zero(),ev=zero(),app=zero(),ch=zero(),dis=zero();
 const buy=i=>co?o.co2[i]:o.price[i], sell=i=>co?o.co2[i]:EXPORT;
 // cost of adding e kWh in slot i: spare solar only forgoes the export value
 const marg=(i,e)=>{const spare=Math.max(0,pv[i]-load[i]),a=Math.min(spare,e);return (a*sell(i)+(e-a)*buy(i))/e};
 const add=(arr,i,e)=>{arr[i]+=e;load[i]+=e};
 const room=i=>Math.max(0,LIMIT-(load[i]-pv[i]));
 if(k.hp){const max=o.size.hp/3/2;
  for(let d=0;d<N;d++){let need=heat[d];
   while(smart&&need>1e-6){let best=null;
    for(let b=0;b<=4;b++){const i=(d-b+N)%N,free=Math.min(max-hp[i],room(i));if(free<=1e-6)continue;
     const f=1+.025*b,c=marg(i,Math.min(free,need*f))*f;if(!best||c<best.c)best={i,f,c,free}}
    if(!best)break;const e=Math.min(best.free,need*best.f);add(hp,best.i,e);need-=e/best.f}
   if(need>1e-6)add(hp,d,need)}}
 if(k.ev){const can=i=>o.day==='home'||hr(i)>=18||hr(i)<8,p=o.size.ev/2;let need=7;
  if(!smart)for(let j=0;need>1e-6&&j<N;j++){const i=(36+j)%N,e=Math.min(p,need);add(ev,i,e);need-=e}
  else while(need>1e-6){let best=-1,bc=Infinity,be=0;
   for(let i=0;i<N;i++){if(!can(i)||ev[i]>0)continue;const e=Math.min(p,need,room(i));if(e<=1e-6)continue;const c=marg(i,e);if(c<bc){bc=c;best=i;be=e}}
   if(best<0)break;add(ev,best,be);need-=be}}
 {let start=36;if(smart){let bc=Infinity;for(let s=0;s<N;s++){const h=hr(s);if(h<7||h>20)continue;
    let c=0,ok=true;for(let j=0;j<4;j++){const i=s+j;if(room(i)<.375)ok=false;c+=marg(i,.375)}if(ok&&c<bc){bc=c;start=s}}}
  for(let j=0;j<4;j++)add(app,(start+j)%N,.375)}
 if(k.bat){const cap=o.size.bat,step=.25,L=Math.round(cap/step),rate=Math.min(cap/2,5)/2,M=Math.floor(rate/step);
  const net=load.map((v,i)=>v-pv[i]);
  if(!smart){let soc=0;for(let i=0;i<N;i++){if(net[i]<0){const g=Math.min(-net[i],rate,(cap-soc)/ETA);ch[i]=g;soc+=g*ETA}else{const d=Math.min(net[i],rate,soc*ETA);dis[i]=d;soc-=d/ETA}}}
  else{const wear=co?0:WEAR;let V=Array(L+1).fill(0);const P=[];
   for(let i=N-1;i>=0;i--){const W=Array(L+1),A=Array(L+1);
    for(let s=0;s<=L;s++){let best=Infinity,a=0;
     for(let d=-M;d<=M;d++){const t=s+d;if(t<0||t>L)continue;
      const c=d>0?d*step/ETA:0,x=d<0?-d*step*ETA:0;
      if(x>Math.max(0,net[i])+1e-9)continue;const g=net[i]+c-x;if(c>0&&g>LIMIT+1e-9)continue;
      const v=(g>0?g*buy(i):g*sell(i))+x*wear+V[t]+(d?1e-4:0);if(v<best){best=v;a=d}}
     W[s]=best;A[s]=a}
    V=W;P[i]=A}
   let s=0;for(let i=0;i<N;i++){const d=P[i][s];if(d>0)ch[i]=d*step/ETA;else dis[i]=-d*step*ETA;s+=d}}}
 let cost=0,kg=0,imp=0;
 for(let i=0;i<N;i++){const g=load[i]+ch[i]-dis[i]-pv[i];cost+=g>0?g*o.price[i]:g*EXPORT;kg+=g*o.co2[i];if(g>0)imp+=g}
 return {house,hp,ev,app,ch,dis,pv,cost:cost/100,kg:kg/1000,imp}}
if(typeof module!=='undefined')module.exports={run,SEASON,sum,N};
