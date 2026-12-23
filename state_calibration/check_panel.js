const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=Object.fromEntries(['env','method','event','report','curve','run','source','at','pos','detail'].map(id=>[id,{}]));
for(const [k,v] of Object.entries({env:'C',method:'bias',event:'terminal',run:'C',source:'bias'}))nodes[k].value=v;
const page=fs.readFileSync(__dirname+'/第二十轮实验报告.html','utf8');
const context=vm.createContext({document:{getElementById:id=>nodes[id]}});
vm.runInContext(page.split('<script>')[1].split('</script>')[0],context);
let views=0;
for(const env of 'ABCMOSX') for(const method of ['simple','joint','temp','bias','repair','history'])
for(const event of ['terminal','ever','transient','gain','hold','loss','by3','by10','by20']){
  nodes.env.value=env; nodes.method.value=method; nodes.event.value=event; nodes.env.onchange();
  assert(!/NaN|undefined|null/.test(nodes.report.innerHTML+nodes.curve.innerHTML));
  assert(nodes.curve.innerHTML.includes('<circle'));
  views++;
}
let steps=0;
for(const run of 'ABCM')for(const source of ['joint','temp','bias','repair','history']){
  nodes.run.value=run;nodes.source.value=source;nodes.run.onchange();
  for(let j=0;j<=nodes.at.max;j++){
    nodes.at.value=j;nodes.at.oninput();
    assert(!/NaN|undefined|null/.test(nodes.detail.innerHTML));
    assert(nodes.detail.innerHTML.includes('实测趋势'));
    steps++;
  }
}
console.log('Checked',views,'calibration views and',steps,'trajectory views');
