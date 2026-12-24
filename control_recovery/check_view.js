const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/改完这一步还做得完吗.html','utf8');
const fields={};
for(const id of 'anchor key title proposal projection bounds remark streams detail policies effect parts'.split(' ')){
 fields[id]={innerHTML:'',textContent:''};
}
fields.anchor.value='now';
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document:{getElementById:k=>fields[k]}});
let count=0;
for(const [a,n] of [['now',64],['rule',62],['last',50]]){
 fields.anchor.value=a;
 fields.anchor.onchange();
 assert.equal((fields.policies.innerHTML.match(/<tr>/g)||[]).length,9);
 assert.equal((fields.parts.innerHTML.match(/<tr>/g)||[]).length,3);
 const keys=[...fields.key.innerHTML.matchAll(/value="([^"]+)"/g)].map(m=>m[1]);
 assert.equal(keys.length,n);
 for(const k of keys){
  fields.key.value=k;
  fields.key.onchange();
  assert(fields.title.textContent.includes(k));
  assert.equal((fields.streams.innerHTML.match(/<span /g)||[]).length,64);
  assert.equal((fields.bounds.innerHTML.match(/<tr>/g)||[]).length,5);
  assert(!/NaN|undefined|Infinity|null/.test(Object.values(fields).map(v=>v.innerHTML+v.textContent).join('')));
  count++;
 }
}
console.log('verified',count,'checkpoint views');
