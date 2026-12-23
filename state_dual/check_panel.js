// Exercise every control using the actual embedded script and rendered options.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname,'第十六轮实验报告.html'),'utf8');
const elements = {};
const selectors = [...html.matchAll(/<select id="(\w+)">([\s\S]*?)<\/select>/g)];
for (const [,id,options] of selectors) {
  const values=[...options.matchAll(/<option value="([^"]+)"/g)].map(m=>m[1]);
  elements[id]={value:values[0],values,addEventListener(e,fn){assert.equal(e,'change');this.change=fn}};
}
for (const key of ['units','bars','gap','counts']) elements[key]={};
const document={getElementById(id){assert.ok(elements[id]);return elements[id]}};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document});
const {subset,split,level,units,bars,gap,counts}=elements;
assert.ok(units.textContent.includes('3404') && units.textContent.includes('2204'));
assert.ok(bars.innerHTML.includes('0.553') && counts.innerHTML.includes('23 / 150'));
assert.ok(gap.textContent.includes('-0.031'));
let n=0;
for(const a of subset.values) for(const b of split.values) for(const c of level.values){
  subset.value=a;
  split.value=b;
  level.value=c;
  [subset,split,level][n%3].change();
  assert.equal(counts.innerHTML.match(/<tr>/g).length,c==='fine'?4:3);
  assert.equal(bars.innerHTML.match(/<output>/g).length,8);
  assert.equal(gap.textContent.includes('缺少推进'),a==='research'&&c==='fine');
  assert.ok(!/NaN|undefined|null|Infinity/.test(bars.innerHTML+counts.innerHTML+units.textContent+gap.textContent));
  if(a==='20+'&&b==='domain'&&c==='fine') assert.ok(bars.innerHTML.includes('0.385'));
  n++;
}
assert.equal(n,28);
console.log('Checked',n,'views');
