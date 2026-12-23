const fs = require('node:fs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const page=fs.readFileSync(__dirname+'/状态度量框架-v2.0-rc1.html','utf8');
const ids=['group','metric','definition','which','channel','step','position','snapshot'];
const nodes=Object.fromEntries(ids.map(id=>[id,{value:'',innerHTML:''}]));
nodes.group.value='全部';
nodes.which.value='C';
const context=vm.createContext({document:{getElementById:k=>nodes[k]}});
vm.runInContext(page.split('<script>')[1].split('</script>')[0],context);
assert.match(nodes.snapshot.innerHTML,/1–3 项/);
assert.match(nodes.snapshot.innerHTML,/2\/8/);
const {items,runs,profiles}=vm.runInContext('records',context);
assert.equal(items.length,46);
for (const row of items) {
  nodes.group.value=row['分层'];
  nodes.group.onchange();
  assert(nodes.metric.innerHTML.includes(row['名称']));
  nodes.metric.value=row['编号'];
  nodes.metric.onchange();
  assert(nodes.definition.innerHTML.includes(row['名称']));
}
let total=0;
for(const part of Object.keys(runs)){
  nodes.which.value=part;
  nodes.which.onchange();
  assert.equal(nodes.channel.disabled,part!=='C');
  for(const key of part==='C'?Object.keys(profiles):['ordered']){
    nodes.channel.value=key;
    nodes.channel.onchange();
    for(const z of runs[part]){
      nodes.step.value=z.k;
      nodes.step.oninput();
      assert(!/undefined|NaN|null/.test(nodes.snapshot.innerHTML));
      assert(nodes.position.textContent.startsWith('第 '+z.k+' / '));
      total++;
    }
  }
}
console.log('Checked',items.length,'metrics and',total,'step views');
