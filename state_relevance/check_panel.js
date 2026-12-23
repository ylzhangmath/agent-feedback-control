// Check the delivered script against the static results, without network or a browser.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'第十七轮实验报告.html'),'utf8');
const el={};
for(const [,id,options] of html.matchAll(/<select id="(\w+)">([\s\S]*?)<\/select>/g)){
 const raw=[...options.matchAll(/<option(?: value="([^"]+)")?( selected)?>([^<]+)<\/option>/g)];
 const values=raw.map(m=>m[1]||m[3]);
 el[id]={values,value:values[Math.max(0,raw.findIndex(m=>m[2]))]};
}
for(const key of ['truth','extra','bars','reason','probe','answer','memo']){
 el[key]={setAttribute(k,v){this[k]=v}};
}
const document={getElementById(k){assert.ok(el[k]);return el[k]}};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document});
assert.equal(el.case.value,'C25');
assert.ok(el.bars.innerHTML.includes('50.0%'));
let follow=0;
for(const id of el.case.values){
 el.case.value=id;
 el.case.onchange();
 assert.ok(el.reason.textContent.includes('首次判读'));
 assert.equal(el.answer.textContent+el.probe.textContent,'');
 if(!el.extra.disabled){
   el.extra.onclick(); follow++;
   assert.ok(el.probe.textContent.includes('补证后'));
   if(id==='C25')assert.ok(el.probe.textContent.includes('排除'));
 }
 el.truth.onclick();
 assert.ok(el.answer.textContent.includes('专家原始意见'));
 if(id==='C31')assert.ok(el.answer.textContent.includes('有贡献'));
 el.truth.onclick();assert.equal(el.answer.textContent,'');
}
assert.equal(el.case.values.length,60);assert.equal(follow,24);
let views=0;
for(const a of el.domain.values)for(const b of el.split.values)for(const r of el.rate.values){
 el.domain.value=a;el.split.value=b;el.rate.value=r;
 el[['domain','split','rate'][views%3]].onchange();
 assert.equal(el.memo.textContent.split('\n').length,3);
 assert.ok(!/NaN|undefined|Infinity/.test(el.bars.innerHTML+el.memo.textContent));
 if(a==='all'&&b==='question'&&r==='50%')assert.ok(el.memo.textContent.includes('分歧 59'));
 views++;
}
assert.equal(views,72);
console.log('Checked 60 cases, 24 probes and 72 coverage views');
