"use strict";
// R10 bounded synthetic research; no production execution or promotion.
function evolutionaryDiscovery() {
  "use strict";
  const MASK=4095, STEPS=64, TRAIN=12, HOLD=48, TRIALS=36;
  function check(ok,msg){if(!ok)throw Error(msg);}
  function rng(seed){let s=(seed>>>0)||1;return n=>{s^=s<<13;s^=s>>>17;s^=s<<5;return(s>>>0)%n;};}
  function pop(x){let k=0;while(x){x&=x-1;k++;}return k;}
  function normalize(a){
    check(Array.isArray(a)&&a.length>=1&&a.length<=8&&a.every(x=>Number.isInteger(x)&&x>=-2&&x<=MASK&&x!==0),"invalid genome");
    return [...new Set(a)].sort((x,y)=>x-y);
  }
  // -1: random coordinate XOR; -2: uniform restart; positive: fixed XOR.
  const catalog=[[-1],[-2],[-1,15,240,3840],[15,240,3840],[-2,-1],[-1,3,12,48,192,768,3072]].map(normalize);
  function move(x,m,r){return m===-2?r(4096):x^(m===-1?1<<r(12):m);}
  function mutate(parent,other,r,mode){
    let a=parent.slice(),i=r(a.length);
    if(mode===0)a[i]=a[i]>0?(a[i]^(1<<r(12)))||1:1<<r(12);
    if(mode===1){if(a.length<8)a.push(1+r(MASK));else a[i]=1+r(MASK);}
    if(mode===2){if(a.length>1)a.splice(i,1);else a.push(a[0]===-1?-2:-1);}
    if(mode===3){const b=other[r(other.length)],v=a[i]>0&&b>0?(a[i]^b)||1:b;if(a.length<8)a.push(v);else a[i]=v;}
    return normalize(a);
  }
  function randomGenome(r){const a=[-1],size=1+r(7);for(let i=0;i<size;i++)a.push(1+r(MASK));return normalize(a);}
  function tasks(family,seed){
    const r=rng(seed),ids=Array.from({length:4096},(_,i)=>i);
    for(let i=ids.length-1;i>0;i--){const j=r(i+1);[ids[i],ids[j]]=[ids[j],ids[i]];}
    const groups=family===1?[15,240,3840]:[273,546,1092,2184];
    return ids.slice(0,TRAIN+HOLD).map(target=>({family,target,groups}));
  }
  function objective(t,x){const d=t.target^x;if(t.family===0)return pop(d);let v=0;for(const m of t.groups){const k=pop(d&m);v+=k===0?0:pop(m)+1-k;}return v;}
  // Independent bit-by-bit score recomputation.
  function oracle(t,x){
    check(Number.isInteger(x)&&x>=0&&x<=MASK,"out-of-domain result");
    const wrong=Array.from({length:12},(_,i)=>((x>>i)&1)!==((t.target>>i)&1));
    if(t.family===0)return wrong.filter(Boolean).length;
    return t.groups.reduce((s,m)=>{const bits=wrong.filter((_,i)=>Boolean(m&(1<<i))),k=bits.filter(Boolean).length;return s+(k?bits.length+1-k:0);},0);
  }
  function search(t,genome,seed,adaptive){
    const a=normalize(genome),r=rng(seed),choice=rng(seed^0x12345678);
    let x=r(4096),score=objective(t,x);
    const count=a.map(()=>0),reward=a.map(()=>0);
    for(let k=1;k<STEPS;k++){
      let i;
      if(!adaptive)i=choice(a.length);
      else if(count.includes(0))i=count.indexOf(0);
      else {i=0;let best=-Infinity;for(let j=0;j<a.length;j++){const u=reward[j]/count[j]+Math.sqrt(2*Math.log(k)/count[j]);if(u>best){best=u;i=j;}}}
      // Consume one proposal draw per step regardless of selected operator.
      const draw=r(0x100000000),y=move(x,a[i],n=>draw%n),v=objective(t,y);
      count[i]++;reward[i]+=v<score?1:0;
      if(v<=score){x=y;score=v;}
    }
    check(oracle(t,x)===score,"oracle mismatch");
    return {x,score,evaluations:STEPS,count,reward};
  }
  function evaluate(ts,g,seed,adaptive=false){
    let solved=0,error=0,evaluations=0;
    for(let i=0;i<ts.length;i++){const z=search(ts[i],g,seed+997*i,adaptive);solved+=Number(z.score===0);error+=z.score;evaluations+=z.evaluations;}
    return {solved,error,evaluations};
  }
  function rank(a,b){return a.error-b.error||b.solved-a.solved||a.g.length-b.g.length||a.id-b.id;}
  function train(ts,mode,seed){
    const r=rng(seed),rows=[],op=Array.from({length:4},()=>({attempts:0,improved:0}));
    for(let i=0;i<TRIALS;i++){
      let g,parent=null,action=null;
      if(i<catalog.length||mode==="catalog")g=catalog[i%catalog.length];
      else if(mode==="random")g=randomGenome(r);
      else {
        const elite=rows.slice().sort(rank).slice(0,4);parent=elite[r(elite.length)];
        if(op.some(x=>x.attempts===0))action=op.findIndex(x=>x.attempts===0);
        else {action=0;let best=-Infinity;for(let j=0;j<op.length;j++){const p=op[j],u=p.improved/p.attempts+Math.sqrt(2*Math.log(i)/p.attempts);if(u>best){best=u;action=j;}}}
        g=mutate(parent.g,elite[r(elite.length)].g,r,action);
      }
      // All candidate rankings share task/proposal seeds. Fixed catalog instead
      // uses its remaining budget to estimate each arm over six seed replicates.
      const trialSeed=seed+100000+(mode==="catalog"?Math.floor(i/catalog.length)*8191:0);
      const result=evaluate(ts,g,trialSeed);
      const row={id:i,g,...result,seed:trialSeed,parent:parent?parent.id:null,mutation:action};rows.push(row);
      if(action!==null){op[action].attempts++;op[action].improved+=Number(row.error<parent.error);}
    }
    const ranked=mode==="catalog"?catalog.map((g,id)=>{
      const a=rows.filter(x=>x.id%catalog.length===id);
      return {g,id,error:a.reduce((s,x)=>s+x.error,0)/a.length,solved:a.reduce((s,x)=>s+x.solved,0)/a.length};
    }):rows;
    return {winner:ranked.slice().sort(rank)[0],rows,mutationLearning:op,evaluations:rows.reduce((s,x)=>s+x.evaluations,0)};
  }
  function benchmark(){
    const out={schema:"skell-evolutionary-discovery-r10",release_authorized:false,steps:STEPS,trainingTasks:TRAIN,holdoutTasks:HOLD,candidates:TRIALS,families:[],totals:{}};
    for(let f=0;f<3;f++){
      const ts=tasks(f,77123+f*19),training=ts.slice(0,TRAIN),held=ts.slice(TRAIN);
      check(new Set(ts.map(t=>t.target)).size===ts.length,"workload leak");
      for(const t of ts)check(oracle(t,t.target)===0&&objective(t,t.target)===0,"zero optimum");
      const fixed=train(training,"catalog",9231+f),random=train(training,"random",9231+f),evolved=train(training,"evolve",9231+f);
      const methods={};
      for(const [name,[fit,adaptive]] of Object.entries({catalog:[fixed,false],random:[random,false],evolution:[evolved,false],adaptive:[evolved,true]})){
        const result=evaluate(held,fit.winner.g,50231+f,adaptive);
        check(fit.evaluations===TRIALS*TRAIN*STEPS&&result.evaluations===HOLD*STEPS,"budget mismatch");
        methods[name]={...result,trainingEvaluations:fit.evaluations,genome:fit.winner.g,trainingError:fit.winner.error};
        const sum=out.totals[name]??={solved:0,error:0,evaluations:0,trainingEvaluations:0};
        sum.solved+=result.solved;sum.error+=result.error;sum.evaluations+=result.evaluations;sum.trainingEvaluations+=fit.evaluations;
      }
      out.families.push({family:f,trainingTargets:training.map(t=>t.target),holdoutTargets:held.map(t=>t.target),methods,mutationLearning:evolved.mutationLearning,trainingTrace:{fixed:fixed.rows,random:random.rows,evolution:evolved.rows}});
    }
    return out;
  }
  function tests(){
    let n=0;function test(ok,msg){check(ok,msg);n++;}
    test(JSON.stringify(normalize([4,-1,4,2]))==="[-1,2,4]","canonical genome");
    for(const bad of [[],[0],[4096],[-3],[1.5],Array(9).fill(1)]){let thrown=false;try{normalize(bad);}catch{thrown=true;}test(thrown,"reject invalid genome");}
    for(let m=1;m<=MASK;m++)for(const x of [0,1,2048,MASK]){const y=move(x,m,rng(7));check(y>=0&&y<=MASK&&move(y,m,rng(7))===x,"XOR involution");}
    test(true,"fixed XOR boundary/involution samples");
    for(let f=0;f<3;f++){
      const t=tasks(f,100+f)[0];
      for(let x=0;x<=MASK;x++)check(oracle(t,x)===objective(t,x),"exhaustive oracle agreement");
      test(true,"oracle exhaustive family");
      for(const adaptive of [false,true]){const z=search(t,[-1,15,240],33,adaptive);test(z.evaluations===STEPS&&z.count.reduce((a,b)=>a+b,0)===STEPS-1,"exact budget");test(JSON.stringify(z)===JSON.stringify(search(t,[-1,15,240],33,adaptive)),"replay");}
      test(JSON.stringify(search(t,[-1],33,false))===JSON.stringify(search(t,[-1],33,true)),"single arm matched proposal stream");
    }
    const r=rng(91);let a=[-1,15,240];for(let i=0;i<1000;i++)a=mutate(a,[7,31,-2],r,i%4);test(a.length<=8,"mutation bounded");
    return n;
  }
  return {benchmark,tests,normalize,search};
}
module.exports = evolutionaryDiscovery();
if (require.main === module) {
  const fs = require("node:fs");
  const api = module.exports;
  const assertions = api.tests();
  const report = api.benchmark();
  if (JSON.stringify(report) !== JSON.stringify(api.benchmark())) throw new Error("non-deterministic replay");
  if (process.argv[2]) fs.writeFileSync(process.argv[2], JSON.stringify(report,null,2)+"\n", {flag:"wx"});
  console.log(JSON.stringify({assertions, totals: report.totals}));
}
