// Run the embedded script against a minimal, offline DOM. No network or model.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const page = fs.readFileSync('轨迹回放.html', 'utf8');
function node(tag){
  return {tag,style:{},dataset:{},children:[],classList:{toggle(){}},setAttribute(k,v){this[k]=v;},
    append(...x){this.children.push(...x);},replaceChildren(){this.children=[];},
    querySelectorAll(n){return this.children.flatMap(x=>[...(x.tag===n?[x]:[]),...x.querySelectorAll(n)]);}};
}
const ids = Object.fromEntries([...page.matchAll(/ id="(\w+)"/g)].map(x=>[x[1],node(x[1])]));
ids.dataset.textContent=page.match(/application\/json">([^<]+)<\/script>/)[1];
const tasks=JSON.parse(ids.dataset.textContent);
const document={getElementById(id){assert.ok(id in ids);return ids[id];},createElement:node};
vm.runInNewContext(page.match(/<script>([\s\S]+?)<\/script>/)[1],{document,window:{innerWidth:1200}});
const buttons=ids.rows.querySelectorAll('button');
assert.equal(buttons.length,24);
let points=0;
for(const btn of buttons){
  btn.onclick({target:btn});
  const t=tasks.find(x=>x.title===btn.children[0].textContent);
  assert.equal(ids.title.textContent,t.title);
  assert.equal(btn.querySelectorAll('i').length,t.steps.length-1);
  for(let i=0;i<t.steps.length;i++){
    ids.seek.oninput({target:{value:String(i)}});
    assert.equal(ids.offline.children[1].textContent,t.steps[i].score+' / '+t.total);
    assert.equal(ids.next.disabled,i===t.steps.length-1);
    assert.equal(ids.prev.disabled,i===0);
    points++;
  }
}
console.log('Checked',buttons.length,'tasks and',points,'timeline positions');
