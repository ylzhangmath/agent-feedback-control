const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert');
const html=fs.readFileSync('记忆下界与协作轨迹.html','utf8');
const el=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],{}]));
for(const [k,v] of Object.entries({m:'4',n:'2',q:'D',i:'GW'}))el[k].value=v;
vm.runInNewContext(html.match(/<script>([\s\S]+)<\/script>/)[1]+`
assert.equal(data['42D'].GW[1],36);assert.equal(data['42A'].GW[1],20);
for(const m of ['2','3','4'])for(const n of ['1','2'])for(const q of ['D0','team','previous','A','D'])for(const i of Object.keys(names)){
 $('m').value=m;$('n').value=n;$('q').value=q;$('i').value=i;compute();
 assert(!/undefined|NaN/.test($('bars').innerHTML+$('score').innerHTML));
}
assert.equal(Object.keys(traces).length,48);
for(const k of Object.keys(traces)){
 $('run').value=k;draw();$('toggle').onclick();
 assert.equal($('rows').innerHTML.split('<tr ').length-1,36);
 assert(!/undefined|NaN/.test($('rows').innerHTML));$('toggle').onclick();
}
for(let k of ['fp','fn','nov']){$(k).onclick();assert($('rows').innerHTML.includes('diff'))}
`,{document:{getElementById:k=>el[k]},assert});
console.log('150 configurations, 48 traces and difference filters OK');
