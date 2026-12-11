'use strict';
const assert=require('node:assert/strict');
const ui=require('./vfx_graph_interactions.js');
const catalogue={nodes:[
  {kind:'Number',output:'number',inputs:[]},
  {kind:'Color',output:'color',inputs:[]},
  {kind:'Size',output:'emitter',inputs:[{pin:'value',types:['number','curve'],unit:'metres'}]},
  {kind:'Output',output:null,inputs:[{pin:'layers',types:['emitter'],multiple:true}]}
]};
const graph={nodes:[{id:'n.dot',kind:'Number',params:{unit:'metres'}},
  {id:'c',kind:'Color',params:{}},{id:'size',kind:'Size',params:{}},
  {id:'other',kind:'Size',params:{}},{id:'out',kind:'Output',params:{}}],links:[]};
assert.equal(ui.connection(graph,catalogue,'n.dot.out','size.value').ok,true);
assert.equal(ui.connection(graph,catalogue,'c.out','size.value').reason,'TYPE_MISMATCH');
assert.equal(ui.connection(graph,catalogue,'n.dot.out','missing.value').reason,'PIN_MISSING');
const wrong=structuredClone(graph);wrong.nodes[0].params.unit='seconds';
assert.equal(ui.connection(wrong,catalogue,'n.dot.out','size.value').reason,'UNIT_MISMATCH');
const connected=ui.connect(graph,catalogue,'n.dot.out','size.value');
assert.equal(graph.links.length,0);assert.equal(connected.links.length,1);
assert.equal(ui.connection(connected,catalogue,'n.dot.out','size.value').reason,'ALREADY_CONNECTED');
const replacement=structuredClone(connected);replacement.nodes.push({id:'n2',kind:'Number',params:{unit:'metres'}});
assert.equal(ui.connect(replacement,catalogue,'n2.out','size.value').links[0].from,'n2.out');
let multi=ui.connect(graph,catalogue,'size.out','out.layers');
multi=ui.connect(multi,catalogue,'other.out','out.layers');assert.equal(multi.links.length,2);
const cycle=structuredClone(graph);cycle.links=[{from:'size.out',to:'other.value'}];
// Cycle rejection is structural and precedes type hints; canonical compiler remains final authority.
assert.equal(ui.connection(cycle,catalogue,'other.out','size.value').reason,'CYCLE');
assert.deepEqual(ui.zoomAt({x:10,y:20,scale:1},2,110,120),{x:-90,y:-80,scale:2});
assert.equal(ui.zoomAt({x:0,y:0,scale:1},100,0,0).scale,2.5);
assert.deepEqual(ui.worldPoint({x:20,y:30,scale:.5},70,80),{x:100,y:100});
assert.equal(ui.pinType(graph,catalogue,'n.dot.out').type,'number');
const omitted=structuredClone(graph);delete omitted.nodes[2].params;
assert.equal(ui.pinType(omitted,catalogue,'size.out').type,'emitter');
console.log('PASS graph interactions: typed/unit checks, replacement/multiple, cycle, dotted IDs, zoom anchoring');
