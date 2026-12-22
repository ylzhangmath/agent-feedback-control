// Offline integration test. The DOM stub exercises page logic, not browser rendering.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/观测决策与轨迹.html','utf8');
const nodes=Object.fromEntries(Array.from(html.matchAll(/ id="(\w+)"/g),a=>[a[1],{}]));
const context=vm.createContext({document:{getElementById(id){assert.ok(nodes[id],id);return nodes[id]}},assert,console});
vm.runInContext(html.split('<script>')[1].split('</script>')[0],context);
vm.runInContext(`
assert.match(el('title').textContent,/planning07/);
assert.equal(state().node[2],'???');
assert.equal(state().node[3],4);
take(1);assert.equal(state().node[2],'00?');
take(2);assert.equal(state().node[2],'001');
assert.equal(spent,4);
el('benign').onclick();assert.equal(state().node[0],384);
assert.equal(state().node[2],'01.');
el('memory').onclick();assert.equal(k,26);
el('prior').onclick();assert.equal(k,23);
el('reset').onclick();assert.equal(spent,0);
let count=0;
for(const key of Object.keys(records)){
  el('task').value=key;
  for(let w=0;w<3;w++){
    el('wait').value=String(w);
    for(let i=1;i<=36;i++){
      for(let b=0;b<=5;b++){
        el('budget').value=String(b);
        jump(i);
        const guaranteed=state().node[3]<=b;
        const truth=state().row[0];
        let visited=0;
        while(true){
          const {node,graph}=state();
          assert.ok(spent<=b);
          assert.ok(node[1].includes(truth));
          assert.ok([...node[2]].every((x,i)=>x==='?'||x===truth[i]));
          const a=node[4][b-spent];
          if(a<0)break;
          assert.ok(graph[1][a]<=b-spent);
          const old=at;take(a);
          assert.notEqual(old,at);
          assert.ok(++visited<=5);
        }
        if(guaranteed)assert.equal(state().node[2],truth);
        count++;
      }
    }
  }
}
assert.equal(count,31104);
console.log(count,'recommended paths checked');
`,context);
