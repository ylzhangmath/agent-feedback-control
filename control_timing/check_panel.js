const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const page=fs.readFileSync(__dirname+'/同点干预与终局收益.html','utf8');
const el={};
for(const id of ['a','b','fee','price','cost','total','summary','task','info','detail','legend','graph']){
 el[id]={set innerHTML(s){
   this.html=s;
   if(s.startsWith('<option')){
    this.options=[...s.matchAll(/value="([^"]+)"/g)].map(m=>m[1]);this.value=this.options[0];
   }
 }};
}
el.fee.value='.02';el.cost.checked=true;
const ctx=vm.createContext({document:{getElementById:id=>el[id]}});
vm.runInContext(page.split('<script>')[1].split('</script>')[0],ctx);
assert.equal(el.task.options.length,72);
const file=fs.readFileSync(__dirname+'/results/comparisons.csv','utf8').trim().split('\n');
const primary=file[1].split(',')[file[0].split(',').indexOf('net')];
assert(Math.abs(Number(el.total.html.match(/num">([+0-9.\-]+)/)[1])-Number(primary))<.000006);
let n=0;
for(const a of el.a.options)for(const b of el.b.options){
 el.a.value=a;el.b.value=b;el.a.onchange();
 for(const key of el.task.options){
   el.task.value=key;el.task.onchange();
   assert(!/NaN|undefined|Infinity|null/.test([el.total.html,el.summary.html,el.info.textContent,el.detail.html,el.graph.html].join('')));
   assert(el.graph.html.includes('svg'));
   if(a===b)assert(el.info.textContent.endsWith('0.00000'));
   n++;
 }
}
el.fee.value='0';el.cost.checked=false;el.fee.oninput();
assert(!el.summary.html.includes('NaN'));
console.log('checked',n,'paired task views');
