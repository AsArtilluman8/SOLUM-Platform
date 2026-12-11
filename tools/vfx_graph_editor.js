'use strict';
let graph,catalogue,revision,selected,dirty=false,busy=false,acceptedBody;
let pendingPin=null,wireDrag=null,selectedWire=null;
let viewport={x:30,y:40,scale:1};
const $=id=>document.getElementById(id),G=GraphInteractions;
const text=(tag,value)=>{const e=document.createElement(tag);e.textContent=value;return e;};
const colors={effect:'#c59bff',emitter:'#76d9bb',number:'#79baff',curve:'#f6c86c',color:'#f28ac1',texture:'#eba576',mesh:'#b2bcce',material:'#eacb92'};
const names={Root:'Исходный эффект',Emitter:'Слой',Number:'Число',Color:'Цвет',Curve:'Кривая',Texture:'Текстура',Mesh:'Меш',Size:'Размер',MeshScale:'Масштаб меша',Opacity:'Прозрачность',RibbonWidth:'Ширина следа',Tint:'Окраска',TextureBinding:'Назначить текстуру',MeshBinding:'Назначить меш',Renderer:'Способ отрисовки',Space:'Пространство',Spawn:'Рождение частиц',Channel:'Канал материала',Velocity:'Скорость',Position:'Положение',Drag:'Сопротивление',AtAge:'Событие по времени',OnCollision:'Событие столкновения',Output:'Готовый эффект'};
const units={unitless:'без единиц',metres:'м',seconds:'с',metres_per_second:'м/с',metres_per_second_squared:'м/с²',radians:'рад',per_second:'1/с'};
const pins={effect:'Эффект',emitter:'Слой',value:'Значение',texture:'Текстура',mesh:'Меш',strength:'Сила',target:'Целевой слой',seconds:'Время',layers:'Слои',out:'Выход',x:'X',y:'Y',z:'Z'};
names.MaterialInstance='Экземпляр материала';names.MaterialBinding='Назначить материал';pins.material='Материал';
const reasons={PIN_MISSING:'Выберите выход и вход узла.',TYPE_MISMATCH:'Эти пины передают разные типы данных.',UNIT_MISMATCH:'Не совпадают единицы: проверьте м, с или м/с.',CYCLE:'Соединение создаёт замкнутую цепь.',ALREADY_CONNECTED:'Эти пины уже соединены.'};
async function request(path,data){const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const body=await r.json();if(!r.ok)throw new Error(body.receipt?.REASON_CODE||body.error||'Ошибка запроса');return body;}
function info(message){$('receipt').textContent=message;}
function panel(name){document.querySelector('main').dataset.panel=name;document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('chosen',b.dataset.panel===name));requestAnimationFrame(drawWires);}
function mark(){dirty=true;$('status').textContent='DRAFT · Изменения ещё не применены';$('preview').replaceChildren();$('native-controls').hidden=true;$('preview-status').textContent='Черновик: прежний native снимок скрыт до применения.';}
function options(id,values){const prior=$(id).value;$(id).replaceChildren(...values.map(([v,t])=>{const e=text('option',t);e.value=v;return e;}));if(values.some(v=>v[0]===prior))$(id).value=prior;}
function meta(kind){return catalogue.nodes.find(n=>n.kind===kind);}
function nodeId(pin){return G.endpoint(pin)[0];}
function position(node,i){return graph.ui?.positions?.[node.id]||[40+(i%4)*260,70+Math.floor(i/4)*380];}
function select(id){selected=id;inspector();document.querySelectorAll('.node').forEach(e=>e.classList.toggle('active',e.dataset.id===id));}
function parameterChanged(n,key,value){n.params??={};n.params[key]=value;$('params').value=JSON.stringify(n.params,null,2);mark();highlightPins();drawWires();}
function field(n,key,label,config={}){
  const wrap=text('label',label),input=document.createElement(config.options?'select':'input');input.dataset.param=key;
  if(config.options)config.options.forEach(v=>{const opt=text('option',units[v]||v);opt.value=v;input.append(opt);});
  else input.type=typeof n.params[key]==='boolean'?'checkbox':(typeof n.params[key]==='number'?'number':'text');
  if(input.type==='number'){input.step=config.step||'any';if(config.min!==undefined)input.min=config.min;if(config.max!==undefined)input.max=config.max;}
  if(input.type==='checkbox')input.checked=n.params[key];else input.value=typeof n.params[key]==='number'?Number(n.params[key].toPrecision(12)):(n.params[key]??'');
  input.disabled=n.kind==='Root';
  input.onchange=()=>{let value=input.type==='checkbox'?input.checked:input.value;
    if(input.type==='number'){value=Number(input.value);if(!input.value.trim()||!Number.isFinite(value)||!input.checkValidity()){info('Введите допустимое конечное число.');input.value=n.params[key];return;}}
    parameterChanged(n,key,value);};
  wrap.append(input);if(config.hint)wrap.append(text('small',config.hint));$('fields').append(wrap);
}
function curveFields(n){
  const rows=document.createElement('div');rows.className='curve-keys';
  n.params.x.forEach((x,i)=>{const row=document.createElement('div');row.className='curve-row';
    for(const [axis,values] of [['x',n.params.x],['y',n.params.y]]){
      const input=document.createElement('input');input.type='number';input.min=0;input.max=1;input.step=.01;input.value=values[i];input.setAttribute('aria-label',(axis==='x'?'Время':'Значение')+' точки '+(i+1));
      input.onchange=()=>{const value=Number(input.value);if(!input.value||!Number.isFinite(value)||value<0||value>1||(axis==='x'&&((i===0&&value!==0)||(i===values.length-1&&value!==1)||(i>0&&value<=values[i-1])||(i+1<values.length&&value>=values[i+1])))){info('Время точек: от 0 до 1, строго по порядку; первая 0, последняя 1.');input.value=values[i];return;}values[i]=value;parameterChanged(n,axis,[...values]);};
      row.append(input);
    }
    const remove=text('button','×');remove.setAttribute('aria-label','Удалить точку '+(i+1));remove.disabled=i===0||i===n.params.x.length-1;
    remove.onclick=()=>{n.params.x.splice(i,1);n.params.y.splice(i,1);mark();inspector();};row.append(remove);rows.append(row);
  });$('fields').append(text('p','Точки: нормализованное время / значение'),rows);
  const add=text('button','＋ Точка кривой');add.disabled=n.params.x.length>=256;add.onclick=()=>{let at=1;for(let i=2;i<n.params.x.length;i++)if(n.params.x[i]-n.params.x[i-1]>n.params.x[at]-n.params.x[at-1])at=i;n.params.x.splice(at,0,(n.params.x[at]+n.params.x[at-1])/2);n.params.y.splice(at,0,(n.params.y[at]+n.params.y[at-1])/2);mark();inspector();};$('fields').append(add);
}
function materialFields(n){
  const descriptor=acceptedBody?.materials?.[n.id]||catalogue.material_library?.find(m=>m.master_sha256===n.params.sha256);
  if(!descriptor||descriptor.master_sha256!==n.params.sha256){
    $('fields').append(text('p','Выберите проверенный master материала в параметрах источника. После применения здесь появятся его настройки.'));return;
  }
  const heading=text('h4',descriptor.label);heading.className='material-title';
  $('fields').append(heading,text('p',descriptor.description));
  const unitNames={uv_per_second:'UV/с',seconds:'с',linear_hdr:'линейный HDR',unitless:'',resource_id:'ресурс',boolean:''};
  for(const p of descriptor.parameters){
    const overrides=n.params.overrides||{},explicit=Object.hasOwn(overrides,p.id),value=explicit?overrides[p.id]:p.default;
    const block=document.createElement('div');block.className='material-parameter';
    const label=text('label',p.label+(unitNames[p.unit]?' · '+unitNames[p.unit]:''));
    if(p.type==='curve')label.append(text('p','Кривая по доле жизни частицы. В этом техническом прототипе редактируется через исходные параметры; обычный текстовый ввод отключён.'));
    if(p.type==='color'){
      const group=document.createElement('div');group.className='vector';
      value.forEach((v,i)=>{const channel=text('label',['R','G','B','A'][i]),control=document.createElement('input');
        control.type='number';control.min=0;control.max=i===3?1:64;control.step=.01;control.value=v;
        control.setAttribute('aria-label',p.label+' '+['R','G','B','A'][i]);
        control.onchange=()=>{const next=Number(control.value);if(!control.value.trim()||!Number.isFinite(next)||!control.checkValidity()){info('Цвет: RGB 0–64, прозрачность 0–1.');return;}
          const rgba=[...value];rgba[i]=next;parameterChanged(n,'overrides',{...n.params.overrides,[p.id]:rgba});inspector();};
        channel.append(control);group.append(channel);});label.append(group);
    }
    const input=document.createElement('input');input.dataset.materialParam=p.id;
    input.type=p.type==='boolean'?'checkbox':p.type==='number'?'number':'text';
    if(p.type==='boolean')input.checked=value;else input.value=value;
    if(p.type==='number'){input.min=p.min;input.max=p.max;input.step='any';}
    const change=()=>{
      let next=input.type==='checkbox'?input.checked:input.value;
      if(p.type==='number'){
        next=Number(input.value);
        if(!input.value.trim()||!Number.isFinite(next)||!input.checkValidity()){info('Допустимый диапазон: '+p.min+'–'+p.max);return;}
      }
      parameterChanged(n,'overrides',{...n.params.overrides,[p.id]:next});inspector();
    };input.onchange=change;if(!['color','curve'].includes(p.type))label.append(input);label.append(text('small',p.description));block.append(label);
    const origin=text('span',explicit?'Изменено в этом эффекте':'Из исходного материала');origin.className='parameter-origin';block.append(origin);
    if(explicit){const reset=text('button','Вернуть исходное');reset.type='button';reset.dataset.resetMaterial=p.id;
      reset.onclick=()=>{const next={...n.params.overrides};delete next[p.id];parameterChanged(n,'overrides',next);inspector();};block.append(reset);}
    $('fields').append(block);
  }
}
function inspector(){
  const n=graph.nodes.find(n=>n.id===selected);if(!n)return;$('selected').value=n.id;$('label').value=n.label||'';$('enabled').checked=n.enabled!==false;$('params').value=JSON.stringify(n.params||{},null,2);$('fields').replaceChildren();
  $('inspector-panel').classList.toggle('material-mode',n.kind==='MaterialInstance');
  const labels={value:'Значение',unit:'Единицы',layer:'ID слоя',create:'Создать новый слой',resource:'ID ресурса',renderer:'Способ отрисовки',space:'Пространство',shape:'Форма рождения',budget:'Число частиц',lifetime:'Время жизни · с',radius:'Радиус рождения · м',columns:'Столбцы атласа',rows:'Строки атласа',channel:'Канал',emission_mode:'Цвет свечения',flow_speed_u:'Течение U · UV/с',flow_speed_v:'Течение V · UV/с',min:'Минимум',max:'Максимум',domain:'Ось кривой',keep_selected:'Оставить выбранные слои'};
  if(n.kind==='Root')$('fields').append(text('p','Исходный ресурс проверяется по хешу. Его ссылки доступны в дополнительной диагностике.'));
  else if(n.kind==='MaterialInstance')materialFields(n);
  else for(const [key,value] of Object.entries(n.params||{})){
    if(key==='rgba'&&Array.isArray(value)){const group=document.createElement('div');group.className='vector';
      value.forEach((v,i)=>{const label=text('label',['R','G','B','A'][i]),input=document.createElement('input');input.type='number';input.min=0;input.max=1;input.step=.01;input.value=v;input.setAttribute('aria-label',['Красный','Зелёный','Синий','Непрозрачность'][i]);input.onchange=()=>{const number=Number(input.value);if(!input.value||!Number.isFinite(number)||number<0||number>1){input.value=value[i];info('Компонента цвета: 0–1 в линейном пространстве.');return;}value[i]=number;parameterChanged(n,key,[...value]);};label.append(input);group.append(label);});$('fields').append(text('p','Линейный цвет RGBA · 0–1'),group);
    }else if(['x','y'].includes(key)&&n.kind==='Curve')continue;
    else if(typeof value!=='object')field(n,key,labels[key]||key,key==='unit'?{options:catalogue.units}:key==='domain'?{options:['NORMALIZED_LIFETIME','NORMALIZED_PATH']}:['budget','columns','rows'].includes(key)?{min:1,step:1}:{});
  }
  if(n.kind==='Curve')curveFields(n);
}
function pinButton(n,name,type,output,unit){
  const b=document.createElement('button');b.type='button';b.className='pin'+(output?' out':'')+(unit?' unit':'');b.dataset.pin=n.id+'.'+name;b.dataset.output=String(output);b.style.setProperty('--pin-color',colors[type.split('|')[0]]||'#aaa');
  const dot=text('span','');dot.className='pin-dot';const label=(pins[name]||name)+' · '+type+(unit?' · '+(units[unit]||unit):'');b.append(dot,text('span',label));b.setAttribute('aria-label',(output?'Выход ':'Вход ')+n.id+' '+label);
  b.onpointerdown=e=>{if(busy)return;e.stopPropagation();wireDrag={pin:b.dataset.pin,x:e.clientX,y:e.clientY,moved:false};};
  b.onclick=e=>{e.stopPropagation();if(wireDrag?.suppressClick){wireDrag=null;return;}tapPin(b.dataset.pin);};return b;
}
function highlightPins(){document.querySelectorAll('.pin').forEach(b=>{b.classList.toggle('pending',pendingPin===b.dataset.pin);b.classList.remove('compatible','incompatible');if(pendingPin&&b.dataset.output==='false'){const verdict=G.connection(graph,catalogue,pendingPin,b.dataset.pin);b.classList.add(verdict.ok?'compatible':'incompatible');}});}
function tapPin(pin){
  const data=G.pinType(graph,catalogue,pin);if(!data)return;
  if(data.output){pendingPin=pendingPin===pin?null:pin;highlightPins();info(pendingPin?'Выберите подсвеченный вход. Esc — отмена.':'Подключение отменено.');}
  else if(pendingPin)finishConnection(pendingPin,pin);
  else info('Сначала выберите цветной выход. Для удаления связи нажмите на провод.');
}
function finishConnection(from,to){
  const verdict=G.connection(graph,catalogue,from,to);
  if(!verdict.ok){info(reasons[verdict.reason]||verdict.reason);return;}
  graph=G.connect(graph,catalogue,from,to);pendingPin=null;selectedWire=null;mark();draw();info(verdict.replaces?'Вход переподключён. Примените изменения.':'Соединено. Включите новые узлы и примените изменения.');
}
function draw(){
  $('nodes').replaceChildren();$('wires').replaceChildren();
  options('selected',graph.nodes.map(n=>[n.id,(n.label||names[n.kind]||n.kind)+' · '+n.id]));
  options('from',graph.nodes.filter(n=>meta(n.kind).output).map(n=>[n.id+'.out',n.id+' · '+meta(n.kind).output]));
  options('to',graph.nodes.flatMap(n=>meta(n.kind).inputs.map(p=>[n.id+'.'+p.pin,n.id+' · '+(pins[p.pin]||p.pin)])));
  graph.nodes.forEach((n,i)=>{
    const [x,y]=position(n,i),el=document.createElement('article');el.dataset.id=n.id;el.className='node'+(n.enabled===false?' disabled':'')+(n.id===selected?' active':'');el.style.left=x+'px';el.style.top=y+'px';
    const title=text('h4',n.label||names[n.kind]||n.kind);title.tabIndex=0;el.append(title,text('p',n.id));el.lastChild.className='node-id';
    meta(n.kind).inputs.forEach(p=>el.append(pinButton(n,p.pin,p.types.join('|'),false,p.unit)));
    if(meta(n.kind).output)el.append(pinButton(n,'out',meta(n.kind).output,true,['Number','Curve'].includes(n.kind)?n.params.unit:null));
    el.onclick=()=>select(n.id);title.ondblclick=()=>{select(n.id);panel('inspector');};
    title.onpointerdown=e=>{if(busy)return;e.stopPropagation();select(n.id);const sx=e.clientX,sy=e.clientY;let moved=false;title.setPointerCapture(e.pointerId);
      title.onpointermove=m=>{const dx=(m.clientX-sx)/viewport.scale,dy=(m.clientY-sy)/viewport.scale;if(!moved&&Math.hypot(dx,dy)<3)return;moved=true;graph.ui??={positions:{}};graph.ui.positions??={};graph.ui.positions[n.id]=[Math.max(0,Math.min(9000,x+dx)),Math.max(0,Math.min(9000,y+dy))];mark();el.style.left=graph.ui.positions[n.id][0]+'px';el.style.top=graph.ui.positions[n.id][1]+'px';drawWires();};
      const end=()=>{title.onpointermove=null;title.onpointerup=null;title.onpointercancel=null;};title.onpointerup=end;title.onpointercancel=end;};
    $('nodes').append(el);
  });
  $('links').replaceChildren();graph.links.forEach((edge,i)=>{const button=text('button',edge.from+' → '+edge.to+' ×');button.onclick=()=>removeWire(i);$('links').append(button);});
  inspector();highlightPins();applyViewport();requestAnimationFrame(drawWires);
}
function removeWire(i){if(busy)return;graph.links.splice(i,1);selectedWire=null;mark();draw();}
function pinCenter(pin){const button=[...document.querySelectorAll('.pin')].find(b=>b.dataset.pin===pin);if(!button)return null;const dot=button.querySelector('.pin-dot').getBoundingClientRect(),rect=$('workspace').getBoundingClientRect();return G.worldPoint(viewport,dot.x+dot.width/2-rect.x,dot.y+dot.height/2-rect.y);}
function wirePath(a,b){const span=Math.max(50,Math.abs(b.x-a.x)*.45);return 'M'+a.x+','+a.y+' C'+(a.x+span)+','+a.y+' '+(b.x-span)+','+b.y+' '+b.x+','+b.y;}
function drawWires(){
  if(!graph)return;$('wires').replaceChildren();$('delete-wire').hidden=selectedWire===null;
  graph.links.forEach((edge,i)=>{const a=pinCenter(edge.from),b=pinCenter(edge.to);if(!a||!b)return;
    const path=document.createElementNS('http://www.w3.org/2000/svg','path');path.setAttribute('d',wirePath(a,b));path.setAttribute('fill','none');path.setAttribute('stroke',colors[G.pinType(graph,catalogue,edge.from)?.type]||'#aaa');path.setAttribute('stroke-width',selectedWire===i?'5':'3');path.style.pointerEvents='none';$('wires').append(path);
    const hit=path.cloneNode();hit.classList.add('wire-hit');hit.style.pointerEvents='stroke';hit.onpointerdown=e=>e.stopPropagation();hit.onclick=e=>{e.stopPropagation();selectedWire=i;drawWires();info('Выбрана связь. Кнопка удаления — внизу холста.');};$('wires').append(hit);
  });
  if(wireDrag?.moved){const start=pinCenter(wireDrag.pin),rect=$('workspace').getBoundingClientRect();if(start){const end=G.worldPoint(viewport,wireDrag.currentX-rect.x,wireDrag.currentY-rect.y),ghost=document.createElementNS('http://www.w3.org/2000/svg','path');ghost.setAttribute('d',wirePath(start,end));ghost.setAttribute('fill','none');ghost.setAttribute('stroke','#eef9ff');ghost.setAttribute('stroke-width','3');ghost.setAttribute('stroke-dasharray','6 5');ghost.style.pointerEvents='none';$('wires').append(ghost);}}
}
function applyViewport(){$('canvas').style.transform='translate('+viewport.x+'px,'+viewport.y+'px) scale('+viewport.scale+')';$('zoom-label').textContent=Math.round(viewport.scale*100)+'%';}
function fit(){
  if(!graph)return;const points=graph.nodes.map(position),minX=Math.min(...points.map(p=>p[0])),minY=Math.min(...points.map(p=>p[1])),maxX=Math.max(...points.map(p=>p[0]+210));
  const heights=graph.nodes.map((n,i)=>position(n,i)[1]+100+44*(meta(n.kind).inputs.length+(meta(n.kind).output?1:0)));
  const maxY=Math.max(...heights);
  const w=$('workspace').clientWidth,h=$('workspace').clientHeight,scale=Math.max(.35,Math.min(1,(w-40)/(maxX-minX),(h-90)/(maxY-minY)));viewport={scale,x:20-minX*scale,y:40-minY*scale};applyViewport();drawWires();
}
function focusSelected(){const i=graph.nodes.findIndex(n=>n.id===selected),p=position(graph.nodes[i],i);panel('graph');viewport={scale:1,x:Math.max(15,($('workspace').clientWidth-202)/2)-p[0],y:70-p[1]};applyViewport();drawWires();}
function accept(body){
  // Drafts must never alias the last accepted graph: Discard and failed Apply
  // preserve an independent canonical snapshot, not the same mutable object.
  acceptedBody=JSON.parse(JSON.stringify(body));graph=JSON.parse(JSON.stringify(body.graph));revision=body.state.revision;dirty=false;pendingPin=null;selectedWire=null;selected=graph.nodes.some(n=>n.id===selected)?selected:graph.nodes[0].id;draw();$('inspection').textContent=JSON.stringify(body.inspection,null,2);
  const preview=body.preview;$('status').textContent='COMPILED · revision '+revision+' · '+preview.status;$('preview').replaceChildren();
  const warm=preview.status==='WARM_NATIVE_FRAME_MATCH';$('native-controls').hidden=!warm;
  $('preview-status').textContent=warm?'Filament · native кадр после правки/шага · '+preview.age_seconds.toFixed(3)+' с. НЕ непрерывный live.':preview.status==='NATIVE_SNAPSHOT_MATCH'?'Filament · проверенный снимок, НЕ live. Качество пока не принято.':preview.status+' · Соответствующего native кадра нет.';
  if(warm||preview.status==='NATIVE_SNAPSHOT_MATCH')preview.views.forEach(view=>{const figure=document.createElement('figure'),img=document.createElement('img');img.alt='Filament '+view+' native frame';img.src='/api/preview/'+view+'?doc='+preview.document_sha256+(warm?'&frame='+preview.frame:'');figure.append(img,text('figcaption',view+(warm?' · кадр '+preview.frame:'')));$('preview').append(figure);});
  info('Accepted graph '+body.state.graph_sha256.slice(0,12)+' · Undo '+body.state.undo_depth+' / Redo '+body.state.redo_depth);
}
async function action(name,extra={}){
  if(busy)return;if(dirty&&name!=='apply'){info('Примените изменения или отмените черновик.');return;}busy=true;document.querySelectorAll('button').forEach(b=>b.disabled=true);
  try{accept(await request('/api/'+name,{revision,...extra}));}catch(e){info(e.message);$('status').textContent='REJECTED · Последний принятый эффект сохранён; черновик оставлен.';}
  finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false);inspector();}
}
$('selected').onchange=()=>{selected=$('selected').value;draw();};
$('label').onchange=()=>{graph.nodes.find(n=>n.id===selected).label=$('label').value;mark();draw();};
$('enabled').onchange=()=>{graph.nodes.find(n=>n.id===selected).enabled=$('enabled').checked;mark();draw();};
$('update').onclick=()=>{try{const n=graph.nodes.find(n=>n.id===selected),params=JSON.parse($('params').value);if(!params||Array.isArray(params)||typeof params!=='object')throw new Error('Нужен объект параметров.');n.params=params;n.enabled=$('enabled').checked;n.label=$('label').value;mark();draw();}catch(e){info(e.message);}};
function defaults(kind,id){return ({Number:{value:1,unit:'unitless'},Color:{rgba:[1,1,1,1]},Curve:{x:[0,1],y:[0,1],min:0,max:1,unit:'unitless',domain:'NORMALIZED_LIFETIME'},Emitter:{layer:id,create:true},Texture:{resource:''},Mesh:{resource:''},TextureBinding:{columns:1,rows:1},Renderer:{renderer:'SPRITE'},Space:{space:'WORLD'},Spawn:{shape:'POINT',budget:32,lifetime:1,radius:0},Channel:{channel:'FLOW'}})[kind]||{};}
$('kind').onchange=()=>{$('material-choice').hidden=$('kind').value!=='MaterialInstance';};
$('add').onclick=async()=>{
  if(busy)return;let i=1;while(graph.nodes.some(n=>n.id==='node'+i))i++;
  const id='node'+i,kind=$('kind').value,n={id,kind,params:defaults(kind,id),enabled:false};
  if(kind==='MaterialInstance'){
    const source=catalogue.material_library?.find(m=>m.name===$('material-master').value);
    if(!source){info('В библиотеке пока нет доступного исходного материала.');return;}
    busy=true;
    try{const result=await request('/api/material/import',{revision,name:source.name,sha256:source.master_sha256});n.params=result.material;}
    catch(e){info(e.message);return;}finally{busy=false;}
  }
  graph.nodes.push(n);const point=G.worldPoint(viewport,80,100);graph.ui??={positions:{}};graph.ui.positions??={};graph.ui.positions[id]=[Math.max(0,point.x),Math.max(0,point.y)];selected=id;mark();draw();panel('inspector');
};
$('remove').onclick=()=>{const n=graph.nodes.find(n=>n.id===selected);if(['Root','Output'].includes(n.kind)){info('Исходный эффект и выход нельзя удалить.');return;}graph.nodes=graph.nodes.filter(n=>n.id!==selected);graph.links=graph.links.filter(e=>nodeId(e.from)!==selected&&nodeId(e.to)!==selected);if(graph.ui?.positions)delete graph.ui.positions[selected];pendingPin=null;wireDrag=null;selectedWire=null;selected=graph.nodes[0].id;mark();draw();};
$('connect').onclick=()=>finishConnection($('from').value,$('to').value);
$('apply').onclick=()=>action('apply',{graph});['undo','redo'].forEach(name=>$(name).onclick=()=>action(name));['save','load'].forEach(name=>$(name).onclick=()=>action(name,{path:$('path').value}));
for(const operation of ['step','restart'])$('preview-'+operation).onclick=()=>action('playback',{action:operation});
$('discard').onclick=()=>{if(!busy)accept(JSON.parse(JSON.stringify(acceptedBody)));};
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>panel(b.dataset.panel));
$('fit').onclick=fit;
$('delete-wire').onclick=()=>{if(selectedWire!==null)removeWire(selectedWire);};
$('reveal-node').onclick=focusSelected;
for(const [id,factor] of [['zoom-in',1.2],['zoom-out',1/1.2]])$(id).onclick=()=>{viewport=G.zoomAt(viewport,factor,$('workspace').clientWidth/2,$('workspace').clientHeight/2);applyViewport();};
const touches=new Map();let longPress=null;
function cancelLongPress(){if(longPress)clearTimeout(longPress);longPress=null;}
$('workspace').onpointerdown=e=>{
  if(e.target.closest('.node,button,path')||busy)return;pendingPin=null;highlightPins();touches.set(e.pointerId,{x:e.clientX,y:e.clientY});$('workspace').setPointerCapture(e.pointerId);cancelLongPress();
  if(touches.size===1)longPress=setTimeout(()=>{longPress=null;touches.clear();panel('library');info('Выберите узел для добавления.');},550);
};
$('workspace').onpointermove=e=>{
  if(!touches.has(e.pointerId))return;const before=[...touches.values()];const prior=touches.get(e.pointerId);touches.set(e.pointerId,{x:e.clientX,y:e.clientY});if(touches.size>1||Math.hypot(e.clientX-prior.x,e.clientY-prior.y)>2)cancelLongPress();
  if(touches.size===1){viewport.x+=e.clientX-prior.x;viewport.y+=e.clientY-prior.y;}
  else if(touches.size===2){const after=[...touches.values()],dist=p=>Math.hypot(p[0].x-p[1].x,p[0].y-p[1].y),rect=$('workspace').getBoundingClientRect(),oldMid={x:(before[0].x+before[1].x)/2,y:(before[0].y+before[1].y)/2},newMid={x:(after[0].x+after[1].x)/2,y:(after[0].y+after[1].y)/2};viewport=G.zoomAt(viewport,dist(after)/Math.max(1,dist(before)),oldMid.x-rect.x,oldMid.y-rect.y);viewport.x+=newMid.x-oldMid.x;viewport.y+=newMid.y-oldMid.y;}
  applyViewport();
};
const endTouch=e=>{cancelLongPress();touches.delete(e.pointerId);};
$('workspace').onpointerup=endTouch;$('workspace').onpointercancel=endTouch;
$('workspace').onwheel=e=>{e.preventDefault();const r=$('workspace').getBoundingClientRect();viewport=G.zoomAt(viewport,Math.exp(-e.deltaY*.002),e.clientX-r.x,e.clientY-r.y);applyViewport();};
document.addEventListener('pointermove',e=>{if(wireDrag?.pin&&Math.hypot(e.clientX-wireDrag.x,e.clientY-wireDrag.y)>5){wireDrag.moved=true;wireDrag.currentX=e.clientX;wireDrag.currentY=e.clientY;if(G.pinType(graph,catalogue,wireDrag.pin)?.output){pendingPin=wireDrag.pin;highlightPins();}drawWires();}});
document.addEventListener('pointerup',e=>{if(!wireDrag)return;const drag=wireDrag;if(!drag.moved){wireDrag=null;return;}wireDrag={suppressClick:true};const target=document.elementFromPoint(e.clientX,e.clientY)?.closest('.pin');if(target){const start=G.pinType(graph,catalogue,drag.pin);finishConnection(start.output?drag.pin:target.dataset.pin,start.output?target.dataset.pin:drag.pin);}else info('Провод не подключён: отпустите на цветном пине.');drawWires();setTimeout(()=>{wireDrag=null;},0);});
document.addEventListener('pointercancel',()=>{wireDrag=null;drawWires();});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){pendingPin=null;selectedWire=null;wireDrag=null;highlightPins();drawWires();}});
window.addEventListener('resize',()=>requestAnimationFrame(drawWires));
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
(async()=>{try{catalogue=await request('/api/catalogue');options('kind',catalogue.nodes.filter(n=>!['Root','Output'].includes(n.kind)).map(n=>[n.kind,names[n.kind]||n.kind]));options('material-master',(catalogue.material_library||[]).map(m=>[m.name,m.label]));accept(await request('/api/state'));if(window.innerWidth<=750)focusSelected();else fit();}catch(e){info(e.message);}})();
