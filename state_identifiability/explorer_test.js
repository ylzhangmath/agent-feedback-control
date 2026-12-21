// Exercise the self-contained viewer without running a browser or reading any other logs.
const fs=require('node:fs'),assert=require('node:assert'),vm=require('node:vm');
const src=fs.readFileSync('观测与反例.html','utf8').match(/<script>([\s\S]+)<\/script>/)[1];
const el={view:{value:'13'}};
vm.runInNewContext(src+`
assert.equal(Object.keys(traces).length,64);
for(let i=0;i<128;i++){
 const key=[...fields].filter((_,b)=>i&(1<<b)).join('');
 preset(key);$('choices').onchange();
 assert(!/NaN|undefined/.test($('bars').innerHTML));
 assert.equal($('bars').innerHTML.split('class="metric"').length-1,6);
}
assert.equal(grid.DOR.GPQK,186);
assert.equal(grid.DOR.GPQKLH,0);assert.equal(grid.DOR.GQKLAH,0);
for(const k of Object.keys(traces))for(const j of [13,14,15]){
 $('run').value=k;$('view').value=String(j);$('run').onchange();
 assert.equal($('rows').innerHTML.split('<tr ').length-1,32);
 assert(!/NaN|undefined/.test($('rows').innerHTML));
 $('only').onclick();$('only').onclick();
}
assert.equal(traces.software03[17][12].slice(2),'101');
`,{document:{getElementById:id=>el[id]??(el[id]={})},assert});
console.log('128 views, 64 episodes, 3 comparisons and row filters OK')
