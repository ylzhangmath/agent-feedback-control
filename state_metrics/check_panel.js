const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/度量系统候选指标.html','utf8');
const nodes=Object.fromEntries(Array.from(html.matchAll(/ id="([a-z]+)"/g),m=>[m[1],{}]));
const ctx=vm.createContext({document:{getElementById(k){assert.ok(nodes[k],k);return nodes[k]}},assert});
vm.runInContext(html.split('<script>')[1].split('</script>')[0],ctx);
vm.runInContext(`
assert.equal(cards.length,12);
assert.match(get('source').textContent,/第 16 步/);
get('next').onclick();assert.match(get('source').textContent,/第 17 步/);
get('back').onclick();assert.match(get('source').textContent,/第 16 步/);
for(let i=0;i<cards.length;i++){
  pick.value=String(i);pick.onchange();
  assert.deepEqual(JSON.parse(get('raw').textContent),cards[i]);
  assert.equal(get('back').disabled,i===0);
  assert.equal(get('next').disabled,i===cards.length-1);
  assert.equal((get('items').innerHTML.match(/<span/g)||[]).length,8);
  assert.equal((get('fields').innerHTML.match(/<b>/g)||[]).length,4);
  assert.ok(!get('fields').innerHTML.includes('undefined'));
  assert.ok(get('source').textContent.includes(cards[i].case));
}
assert.match(get('fields').innerHTML,/未知/);
assert.match(get('reading').textContent,/已确认 6 . 8/);
`,ctx);
console.log("12 checkpoint views and navigation passed");
