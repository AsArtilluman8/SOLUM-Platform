/* Cold UI hints only. The canonical compiler/API validates every accepted edit. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.GraphInteractions=api;})(typeof globalThis!=='undefined'?globalThis:this,()=>{
  'use strict';
  const endpoint=pin=>{const i=typeof pin==='string'?pin.lastIndexOf('.'):-1;return i>0?[pin.slice(0,i),pin.slice(i+1)]:[];};
  function pinType(graph,catalogue,pin){
    const [id,name]=endpoint(pin),node=graph.nodes.find(n=>n.id===id);
    const meta=node&&catalogue.nodes.find(n=>n.kind===node.kind);
    if(!meta)return null;
    if(name==='out')return meta.output?{node,id,name,output:true,type:meta.output,unit:node.params?.unit||'unitless'}:null;
    const input=meta.inputs.find(p=>p.pin===name);
    return input?{...input,node,id,name,output:false,type:input.types[0]}:null;
  }
  function connection(graph,catalogue,from,to){
    const source=pinType(graph,catalogue,from),target=pinType(graph,catalogue,to);
    const reject=reason=>({ok:false,reason});
    if(!source||!target||!source.output||target.output)return reject('PIN_MISSING');
    if(graph.links.some(e=>e.from===from&&e.to===to))return reject('ALREADY_CONNECTED');
    // Reconnection replaces only this single-producer input, never other fan-out links.
    const links=graph.links.filter(e=>target.multiple||e.to!==to);
    const reaches=(id,goal,seen=new Set())=>{
      if(id===goal)return true;if(seen.has(id))return false;seen.add(id);
      return links.filter(e=>endpoint(e.from)[0]===id).some(e=>reaches(endpoint(e.to)[0],goal,seen));
    };
    if(reaches(target.id,source.id))return reject('CYCLE');
    if(!target.types.includes(source.type))return reject('TYPE_MISMATCH');
    if(target.unit&&source.unit!==target.unit)return reject('UNIT_MISMATCH');
    return {ok:true,reason:'COMPATIBLE',replaces:!target.multiple&&graph.links.some(e=>e.to===to)};
  }
  function connect(graph,catalogue,from,to){
    const verdict=connection(graph,catalogue,from,to);if(!verdict.ok)throw new Error(verdict.reason);
    const target=pinType(graph,catalogue,to),copy=JSON.parse(JSON.stringify(graph));
    copy.links=copy.links.filter(e=>target.multiple||e.to!==to);copy.links.push({from,to});return copy;
  }
  function worldPoint(view,x,y){return {x:(x-view.x)/view.scale,y:(y-view.y)/view.scale};}
  function zoomAt(view,factor,x,y){
    if(!Number.isFinite(factor)||factor<=0)return {...view};
    const point=worldPoint(view,x,y),scale=Math.min(2.5,Math.max(.35,view.scale*factor));
    return {x:x-point.x*scale,y:y-point.y*scale,scale};
  }
  return {endpoint,pinType,connection,connect,worldPoint,zoomAt};
});
