const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=Object.fromEntries(['pop','goal','numbers','bars','limits','tick','values','model'].map(id=>[id,{}]));
nodes.pop.value='C'; nodes.goal.value='P10'; nodes.model.value='full';
const page=fs.readFileSync(__dirname+'/第十九轮实验报告.html','utf8');
const context=vm.createContext({document:{getElementById:id=>nodes[id]}});
vm.runInContext(page.split('<script>')[1].split('</script>')[0],context);
assert.match(nodes.values.innerHTML,/第 20 步/);
assert.match(nodes.numbers.innerHTML,/\+0.0128/);
let count=0;
for(const pop of 'ABCMOSX') for(const target of ['P10','R10','T']){
  nodes.pop.value=pop; nodes.goal.value=target; nodes.goal.onchange();
  assert(!/NaN|undefined|null/.test(nodes.numbers.innerHTML+nodes.bars.innerHTML));
  assert(nodes.bars.innerHTML.includes('增十步摘要'));
  count++;
}
let steps=0;
for(const model of ['simple','core','full','hist'])for(let j=0;j<=nodes.tick.max;j++){
  nodes.model.value=model; nodes.tick.value=j; nodes.tick.oninput();
  assert(!/NaN|undefined|null/.test(nodes.values.innerHTML));
  assert(nodes.values.innerHTML.includes('混合'));
  steps++;
}
assert.equal(steps,140);
console.log('Checked',count,'paired views and',steps,'trace views');
