const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const page=fs.readFileSync(__dirname+'/预警与纠偏窗口.html','utf8');
const el={};
for(const id of ['p','e','method','cases','stats','quality','chart','outcome','list','next']){
 el[id]={set innerHTML(s){
   this.html=s;
   if(s.startsWith('<option')){this.options=[...s.matchAll(/value="([^"]+)"/g)].map(m=>m[1]);this.value=this.options[0];}
 }};
}
el.p.value='B';el.method.value='joint';
const ctx=vm.createContext({document:{getElementById:id=>el[id]}});
vm.runInContext(page.split('<script>')[1].split('</script>')[0],ctx);
let count=0;
for(const p of 'ABC'){
 el.p.value=p;el.p.onchange();
 for(const e of el.e.options)for(const method of ['rule','simple','now','history','trend','joint']){
  el.e.value=e;el.method.value=method;el.method.onchange();
  for(const rid of el.cases.options){
   el.cases.value=rid;el.cases.onchange();
   assert(!/NaN|undefined|Infinity|null/.test([el.stats.html,el.chart.html,el.list.html,el.quality.textContent].join('')));
   assert(el.chart.html.includes('svg'));
   count++;
  }
 }
}
console.log(count,'timeline views checked');
