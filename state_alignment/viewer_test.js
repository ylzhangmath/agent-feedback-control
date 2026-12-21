// Exercise the offline viewer's state, all SVG columns and the keyboard range without networking.
const fs=require('node:fs'),assert=require('node:assert'),vm=require('node:vm');
const html=fs.readFileSync('执行轨迹.html','utf8');
const elements=Object.fromEntries(Array.from(html.matchAll(/\bid="([^"]+)"/g),m=>[m[1],{}]));
const ctx={document:{getElementById:k=>elements[k]},assert};
vm.runInNewContext(html.match(/<script>([\s\S]+)<\/script>/)[1]+`
assert.equal(run.k,'software06');assert.equal(curr,13);
assert.equal(run.s[13][8],1);assert.equal(run.s[13][7],0);assert.equal(run.s[16][7],1);assert.equal(run.s[16][8],0);
assert.equal(data.length,48);
for(const r of data){
 select.value=r.k;select.onchange();assert.equal(run.k,r.k);
 for(let j=1;j<=r.s.length;j++){
  slider.value=j;slider.oninput();assert.equal(curr,j-1);
  let svg=el('chart').innerHTML;
  assert.equal(svg.split('data-step=').length-1,r.s.length);
  assert(!/NaN|undefined|Infinity/.test(svg+el('detail').innerHTML));
 }
 el('next').onclick();assert.equal(curr,r.s.length-1);
 el('prev').onclick();assert.equal(curr,r.s.length-2);
}
`,ctx);
console.log('48 traces, 1045 chart selections passed')
