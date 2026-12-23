const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const page=fs.readFileSync(__dirname+'/第二十一轮实验报告.html','utf8');
const elements=Object.fromEntries(['task','when','what','tol','readout','scores'].map(k=>[k,{}]));
const options={};
for(const k of ['task','when','what','tol']){
 const raw=page.split('<select id="'+k+'">')[1].split('</select>')[0];
 options[k]=[...raw.matchAll(/value="([^"]+)"/g)].map(m=>m[1]);
 elements[k].value=options[k][0];
}
const ctx=vm.createContext({document:{getElementById:k=>elements[k]}});
vm.runInContext(page.split('<script>')[1].split('</script>')[0],ctx);
let total=0;
for(const task of options.task)for(const when of options.when)for(const what of options.what)for(const tol of options.tol){
 for(const [k,v] of Object.entries({task,when,what,tol}))elements[k].value=v;
 elements.tol.onchange();
 const body=elements.readout.innerHTML+elements.scores.innerHTML;
 assert(!/NaN|undefined|null|Infinity/.test(body));
 if(task==='A/fresh'&&when==='first'&&what==='loss')assert(body.includes('确定为零'));
 else{
  assert(body.includes('参考覆盖率')&&body.includes('selected')&&body.includes('Brier'));
  if(task.endsWith('/game'))assert(body.includes('参考覆盖率<b>0.0%'));
 }
 total++;
}
assert.equal(total,675);
console.log('Verified',total,'decision views');
