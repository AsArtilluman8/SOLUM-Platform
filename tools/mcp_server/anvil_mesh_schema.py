"""Closed input contracts shared by scene placement, recipe evaluation and editing."""


def obj(optional=(), **props):
    return dict(type='object', properties=props, additionalProperties=False,
                required=[key for key in props if key not in optional])


def array(item, low, high):
    return dict(type='array', items=item, minItems=low, maxItems=high)


def number(low, high):
    return dict(type='number', minimum=low, maximum=high)


def integer(low, high):
    return dict(type='integer', minimum=low, maximum=high)


flag = dict(type='boolean')
axis = integer(0, 2)
levels = integer(1, 4)
angle = number(1, 179)
weld = number(1e-6, 1)
length = number(1e-4, 1000)
coord = number(-1e5, 1e5)
xyz = array(coord, 3, 3)
solid = [obj(primitive=dict(const='box'), size=array(length, 3, 3), center=xyz),
         obj(primitive=dict(const='cylinder'), radius=length, height=length,
             segments=integer(3, 256), base=xyz)]
grid = obj(primitive=dict(const='grid'), size=array(length, 2, 2),
           divisions=array(integer(1, 256), 2, 2), center=xyz)
box = obj(min=xyz, max=xyz)
index = integer(0, 4294967294)
faces = dict(oneOf=[obj(indices=dict(type='array', items=index, minItems=1)), obj(box=box),
                    obj(('box', 'min_dot'), normal=xyz, min_dot=number(-1, 1), box=box)])
edges = dict(oneOf=[obj(pairs=dict(type='array', items=array(index, 2, 2), minItems=1)),
                    obj(('box',), min_angle=angle, box=box)])
ops = dict(oneOf=[obj(op=dict(const=name), **fields) for name, fields in {
    'extrude': dict(faces=faces, distance=number(-1000, 1000), individual=flag),
    'inset': dict(faces=faces, amount=number(0, 100)),
    'bevel': dict(edges=edges, width=number(0, 100), segments=integer(1, 16)),
    'loop_cut': dict(axis=axis, at=coord), 'subdivide': dict(levels=levels),
    'crease_by_angle': dict(degrees=angle), 'assign_group': dict(faces=faces, group=integer(0, 63)),
    'weld': dict(distance=weld),
    # plane dot(normal, p) = offset; keep both halves (split only) or the positive/negative side
    'bisect': dict(normal=xyz, offset=coord, keep=dict(enum=['both', 'positive', 'negative'])),
    'delete_faces': dict(faces=faces), 'fill_holes': dict(),
    # basic planar UV chart: 0/1/2 = project along X/Y/Z, -1 = back to the face's own dominant axis
    'uv_project': dict(faces=faces, axis=integer(-1, 2)),
}.items()])
modifiers = dict(oneOf=[obj(('enabled',), kind=dict(const=name), enabled=flag, **fields)
                        for name, fields in {
    'mirror': dict(axis=axis), 'array': dict(count=integer(1, 1024), offset=xyz),
    'array_path': dict(path=array(xyz, 2, 4096), count=integer(0, 4096),
                       spacing=number(0, 1000), closed=flag),
    'solidify': dict(thickness=number(-10, 10)), 'subdivide': dict(levels=levels),
    'boolean': dict(operation=dict(enum=['union', 'difference', 'intersection']), operand=dict(oneOf=solid)),
    'weld': dict(distance=weld),
}.items()])
recipe = obj(schema=dict(const='solum.anvil.mesh_recipe'), version=dict(const=1),
             base=dict(oneOf=solid + [grid]), ops=array(ops, 0, 256), modifiers=array(modifiers, 0, 32))
target = dict(enum=['ops', 'modifiers'])
actions = array(dict(oneOf=[
    obj(action=dict(const='add'), target=dict(const='ops'), index=index, value=ops),
    obj(action=dict(const='add'), target=dict(const='modifiers'), index=index, value=modifiers),
    obj(action=dict(const='enable'), target=dict(const='modifiers'), index=index, enabled=flag),
    obj(action=dict(const='move'), target=target, index=index, to=index),
    obj(action=dict(const='remove'), target=target, index=index),
    obj(action=dict(enum=['undo', 'redo'])),
]), 0, 64)

# anvil.mesh.step: one typed operation on a replayable journal (the same C++ RecipeEdits history the
# editor panel drives). `index` is optional: default appends to the end of ops / modifiers.
operand = dict(oneOf=solid)
step = dict(oneOf=[
    obj(('index',), op=dict(const='bevel'), edges=edges, width=number(0, 100), segments=integer(1, 16), index=index),
    obj(('index',), op=dict(const='uv'), faces=faces, axis=integer(-1, 2), index=index),
    obj(('index',), op=dict(const='mirror'), axis=axis, index=index),
    obj(('index',), op=dict(const='solidify'), thickness=number(-10, 10), index=index),
    obj(('index', 'enabled'), op=dict(const='boolean'), operation=dict(enum=['union', 'difference', 'intersection']),
        operand=operand, enabled=flag, index=index),
    obj(('index',), op=dict(const='array_path'), path=array(xyz, 2, 4096), count=integer(0, 4096),
        spacing=number(0, 1000), closed=flag, index=index),
    obj(op=dict(enum=['undo', 'redo', 'qa'])),
])
journal = obj(schema=dict(const='solum.anvil.mesh_journal'), version=dict(const=1), recipe=recipe, current=recipe,
              actions=array(dict(type='object'), 0, 64), revision=integer(0, 64))
