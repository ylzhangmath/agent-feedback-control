const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'第十四轮实验报告.html'),'utf8');
const script=html.split('<script>')[1].split('</script>')[0];
const nodes={};
for(const key of ['cohort','ask','count','bars','bill']) {
  nodes[key]={addEventListener(event,fn){this[event]=fn;}};
}
nodes.cohort.value='all';
nodes.ask.value='M1';
const ctx=vm.createContext({document:{getElementById:id=>nodes[id]}});
vm.runInContext(script,ctx);
assert.match(nodes.bill.textContent,/1860 次/);
const data=vm.runInContext('cohorts',ctx);
assert.equal(Object.keys(data).length,13);
for (const [k,row] of Object.entries(data)) {
  nodes.cohort.value=k;
  nodes.cohort.change();
  assert.ok(nodes.count.textContent.startsWith(String(row.n)+' 个点'));
  for(const m of ['M1','M2','M3','all']){
    nodes.ask.value=m;
    nodes.ask.change();
    const count=m==='all'?row.steps_ask:row.n-row[m+'_known'];
    assert.ok(nodes.bill.textContent.startsWith('需补查 '+count+' 次'));
    assert.equal((nodes.bars.innerHTML.match(/class="fill"/g)||[]).length,3);
    assert.ok(!nodes.bars.innerHTML.includes('NaN'));
  }
}
console.log('52 cohort and metric combinations passed');
