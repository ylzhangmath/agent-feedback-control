const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'第十五轮实验报告.html'),'utf8');
const script=html.split('<script>')[1].split('</script>')[0];
const mock=()=>({addEventListener(name,fn){this[name]=fn;}});
const nodes=Object.fromEntries(['domain','method','metricbars','step','state','detail'].map(k=>[k,mock()]));
const buttons=[26,30,33,35].map(jump=>({...mock(),dataset:{jump}}));
nodes.domain.value='all';
nodes.method.value='joint';
nodes.step.value=33;
const ctx=vm.createContext({document:{getElementById:k=>nodes[k],querySelectorAll:()=>buttons}});
vm.runInContext(script,ctx);
assert.match(nodes.metricbars.innerHTML,/0.599/);
assert.match(nodes.metricbars.innerHTML,/0.462/);
const stats=vm.runInContext('stats',ctx);
let n=0;
for(const g of Object.keys(stats)){
  nodes.domain.value=g;
  nodes.domain.change();
  for(const key of Object.keys(stats[g])){
    nodes.method.value=key;
    nodes.method.change();
    assert.ok(!nodes.metricbars.innerHTML.match(/NaN|undefined/));
    for(const s of ['fold','group']){
      const x=stats[g][key][s];
      assert.ok(nodes.metricbars.innerHTML.includes(x.macro.toFixed(3)));
    }
    n++;
  }
}
for(const [i,b] of buttons.entries()){
  b.click();
  assert.ok(nodes.state.textContent.includes('当前 '+(i%2?0:1)+' / 2'));
}
for(let i=1;i<=vm.runInContext('replay.slots.length',ctx);i++){
  nodes.step.value=i;
  nodes.step.input();
  assert.match(nodes.state.textContent,/当前 [012] \/ 2/);
}
assert.equal(n,42);
console.log('42 comparisons, four jumps and all replay positions passed');
