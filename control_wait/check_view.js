const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/等待成本与最后纠偏窗口.html','utf8');
const fields={};
for(const key of 'group fee read pick population delta policy track trials point last end value summary'.split(' ')){
 fields[key]={innerHTML:'',textContent:'',value:''};
}
fields.group.value='large';fields.fee.value='0.02';fields.read.value='0.00001';
const ctx=vm.createContext({document:{getElementById:k=>fields[k]}});
vm.runInContext(html.split('<script>')[1].split('</script>')[0],ctx);
function ids(k){return [...fields[k].innerHTML.matchAll(/value="([^"]+)"/g)].map(v=>v[1]);}
function check(){
 assert(!/NaN|Infinity|undefined|null/.test(Object.values(fields).map(v=>v.innerHTML+v.textContent).join('')));
}
const values=vm.runInContext('data',ctx);
let comparisons=0,trials=0;
for(const k of ['large','now','middle','all72']){
 fields.group.value=k;
 fields.group.onchange();
 const entries=ids('pick');
 assert(entries.length>0);
 for(const key of entries){
  fields.pick.value=key;fields.pick.onchange();
  assert.equal((fields.trials.innerHTML.match(/<tr>/g)||[]).length,5);
  check();
  trials++;
 }
 for(const f of [0,.02,.05,.10])for(const r of [0,.00001,.0001,.001,.005]){
  fields.fee.value=String(f);fields.read.value=String(r);fields.fee.onchange();
  check();
  const actual=values.rates.filter(v=>v.group===k);
  const net=a=>{
    const z=actual.find(v=>v.policy===a);
    return z.rate-z.pay_rate*f-z.read_avg*r-z.prefix_fee;
  };
  for(const pair of ['DC','DI','HD']){
   const q=values.prices.find(x=>x.group===k&&x.pair===pair&&+x.fee===f&&+x.read===r);
   assert(Math.abs(q.gain-net(pair[0])+net(pair[1]))<1e-8);
  }
  comparisons++;
 }
}
const ends=ids('last');
for(const k of ends){
 fields.last.value=k;fields.last.onchange();check();
}
console.log('checked',comparisons,'cost settings,',trials,'entry views,',ends.length,'boundaries');
