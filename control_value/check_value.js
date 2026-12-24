const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/同点干预价值与可识别性.html','utf8');
const fields={};
for(const k of ['anchor','scheme','key','cards','proposal','verdict','plot','trial','split','pred','aggregate','policies']){
 fields[k]={set innerHTML(v){
  this.content=v;
  if(v.startsWith('<option')){
   this.options=[...v.matchAll(/value="([^"]+)"/g)].map(m=>m[1]);
   this.value=this.options[0];
  }
 }};
}
fields.anchor.value='now';
fields.scheme.value='fold';
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document:{getElementById:id=>fields[id]}});
let count=0;
for(const [anchor,n] of [['now',64],['rule',62],['last',50]]){
 fields.anchor.value=anchor;
 fields.anchor.onchange();
 assert.equal(fields.key.options.length,n);
 for(const fold of ['fold','kind']){
  fields.scheme.value=fold;
  fields.scheme.onchange();
  for(const key of fields.key.options){
   fields.key.value=key;
   fields.key.onchange();
   assert(!/NaN|Infinity|null|undefined/.test(Object.values(fields).map(v=>v.content||v.textContent||'').join(',')));
   assert(fields.plot.content.includes('svg'));
   assert.equal((fields.policies.content.match(/<tr /g)||[]).length,8);
   if(anchor==='last')assert(fields.verdict.content.includes('已求完整概率'));
   count++;
  }
 }
}
console.log('viewer checked',count,'views');
