"""Cold sprite lowering to the existing typed C++/GPU consumer,not a runtime."""
import copy
def billboard_projection(document,center,base_field='Mesh.Base',local=True,scale=None):
    result=copy.deepcopy(document);stage=result['stages']['UPDATE'];code=stage['instructions']
    if not 0<=center<len(code) or code[center]['kind']!='float' or code[center]['width']!=3:raise ValueError('SPRITE_CENTER_FLOAT3_REQUIRED')
    if result['attributes'][base_field]['width']!=3:raise ValueError('SPRITE_QUAD_BASE_FLOAT3_REQUIRED')
    def emit(op,width=1,args=(),**fields):
        code.append(dict(op=op,kind='float',width=width,args=list(args),**fields));return len(code)-1
    suffix='Local' if local else 'World'
    for axis in ('Right','Up'):
        result.setdefault('frame_inputs',{})['sprite'+axis]=dict(kind='float',width=3,units='SCALAR',keys=['SOLUM.View.'+axis+suffix+'.'+c for c in 'XYZ'])
    base=emit('CURRENT_PARTICLE_FIELD',3,source_field=base_field)
    x=emit('COMPONENT',args=[base],component=0);y=emit('COMPONENT',args=[base],component=1)
    if scale is not None:
        if not 0<=scale<len(code) or code[scale]['kind']!='float' or code[scale]['width']!=1:raise ValueError('SPRITE_SCALE_FLOAT_REQUIRED')
        x=emit('Numeric::Mul',args=[x,scale]);y=emit('Numeric::Mul',args=[y,scale])
    right=emit('FRAME_INPUT',3,source_field='spriteRight');up=emit('FRAME_INPUT',3,source_field='spriteUp')
    rx=emit('Numeric::Mul',3,[right,x]);uy=emit('Numeric::Mul',3,[up,y]);offset=emit('Numeric::Add',3,[rx,uy])
    stage['fields']['Particles.Position']=emit('Numeric::Add',3,[center,offset]);return result
