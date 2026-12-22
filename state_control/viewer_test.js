// Offline interface test. Uses a small DOM substitute, no graphical browser required.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/控制决策与六步回放.html','utf8');
const nodes=Object.fromEntries(Array.from(html.matchAll(/ id="(\w+)"/g),a=>[a[1],{style:{}}]));
const context=vm.createContext({document:{getElementById(id){assert.ok(nodes[id],id);return nodes[id]}},assert,console});
vm.runInContext(html.split('<script>')[1].split('</script>')[0],context);
vm.runInContext(`
assert.equal(read().row[4].join(''),'11');
assert.equal(read().path[0][1],'?0.');
el('insufficient').onclick();
assert.equal(read().path[0][3],'U13');el('next').onclick();
assert.equal(read().path[step][3],'plan/30011210');
el('cost').onclick();assert.equal(read().path[0][3],'A1');
el('showfork').onclick();assert.match(el('note').textContent,/协作者/);
let n=0,checked=0;
for(const [name,series] of Object.entries(curves)){el('chart').value=name;chart();assert.equal(series.length,7)}
for(const rule of Object.keys(budgets)){
 const counts=Array(11).fill(0);
 for(const id of Object.keys(points)){
  for(let i=1;i<=36;i++){
   jump(id,i,rule,10);
   const {row,path}=read();
   const price=path[0][2];
   for(let b=0;b<=10;b++){
    el('range').value=String(b);
    assert.equal(read().ready,b>=price);
    counts[b]+=Number(read().ready);
    checked++;
   }
   if(price>0){
    el('range').value=String(price-1);el('range').oninput();el('next').onclick();assert.equal(step,0);
   }
   el('range').value='10';el('range').oninput();
   if(price<=10){
    while(!read().done){const prev=step;el('next').onclick();assert.equal(step,prev+1)}
    assert.match(el('advice').textContent,/验收通过/);
    assert.ok(path.reduce((s,x)=>s+x[4],0)<=price);
    if(row[8])assert.match(el('fork').innerHTML,/class="chosen"/);
   }
   n++;
  }
 }
 assert.equal(counts.join(','),budgets[rule].join(','));
}
assert.equal(n,10368);console.log(n,'paths',checked,'budget checks');
`,context);
