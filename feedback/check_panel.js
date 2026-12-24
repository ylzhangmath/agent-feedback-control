// Execute the actual inline renderer with a minimal DOM for deterministic checks.
const vm=require('node:vm')
const assert=require('node:assert/strict')
const html=require('node:fs').readFileSync(__dirname+'/终局对照.html','utf8')
const elements=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],{}]))
const context=vm.createContext({document:{getElementById:id=>elements[id]}})
vm.runInContext(html.split('<script>')[1].split('</script>')[0],context)
assert.ok(elements.effect.innerHTML.includes('-0.0201'))
assert.ok(elements.snapshot.innerHTML.includes('上游修复'))
elements.win.onclick()
assert.ok(elements.snapshot.innerHTML.includes('重规划'))
elements.k.value=36
elements.k.oninput()
assert.ok(elements.snapshot.innerHTML.endsWith('8/8'))
const input=elements.item.innerHTML.match(/<option /g)
assert.equal(input.length,192)
for (const m of elements.item.innerHTML.matchAll(/value="([^"]+)"/g)) {
  elements.item.value=m[1]
  elements.item.onchange()
  assert.equal(elements.tracks.innerHTML.match(/<i /g).length,108)
  assert.ok(!elements.snapshot.innerHTML.includes('undefined'))
}
for (const m of elements.contrast.innerHTML.matchAll(/value="([^"]+)"/g)) {
  elements.contrast.value=m[1]
  elements.contrast.onchange()
  assert.doesNotMatch(elements.effect.innerHTML,/undefined|NaN/)
}
console.log('verified comparisons, example navigation and all 192 trace triplets')
