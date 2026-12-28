# SPDX-License-Identifier: Apache-2.0
"""Read Houdini VOP snapshots and Karma MaterialX graphs without a host."""
from dataclasses import replace
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate

_WHITE = (1., 1., 1.)
_COMMON = """
base_color specular_color specular_roughness transmission_color transmission_depth
transmission_scatter transmission_scatter_anisotropy subsurface_color subsurface_radius
coat_color coat_roughness thin_film_thickness emission_color
"""
_STANDARD = (_COMMON + """
base diffuse_roughness metalness specular specular_IOR specular_anisotropy specular_rotation
transmission transmission_dispersion transmission_extra_roughness subsurface subsurface_scale
subsurface_anisotropy sheen sheen_color sheen_roughness coat coat_anisotropy coat_rotation
coat_IOR coat_normal coat_affect_color coat_affect_roughness thin_film_IOR emission opacity
thin_walled normal tangent
""").split()
_OPEN = (_COMMON + """
base_weight base_diffuse_roughness base_metalness specular_weight specular_ior
specular_roughness_anisotropy transmission_weight transmission_dispersion_scale
transmission_dispersion_abbe_number subsurface_weight subsurface_radius_scale
subsurface_scatter_anisotropy fuzz_weight fuzz_color fuzz_roughness coat_weight
coat_roughness_anisotropy coat_ior coat_darkening thin_film_weight thin_film_ior
emission_luminance geometry_opacity geometry_thin_walled geometry_normal geometry_coat_normal
geometry_tangent geometry_coat_tangent
""").split()
_LOBE = {'v_plastic', 'v_glass', 'v_metal', 'v_clay', 'v_constant',
         'pbrdiffuse', 'pbrmetallic', 'pbrnonmetallic', 'pbrspecular', 'pbremission'}
_VEX = _LOBE | {'surfacemodel','principledshader', 'principledshadercore', 'classicshader', 'classicshadercore',
        'mantrasurface', 'karmaprincipledshader'}
_BUILDERS = {'surfacematerial', 'karmamaterialbuilder', 'karmamaterial',
             'kma_material', 'kma_materialbuilder', 'usdmaterialbuilder', 'materialbuilder'}
_SURFACES = {'standard_surface', 'open_pbr_surface'}
_PORTS = {
    'surface': ('surfaceshader', 'surface', 'surface_shader', 'shader', 'surface1'),
    'displacement': ('displacementshader', 'displacement', 'displace'),
    'volume': ('volumeshader', 'volume'),
}


def _op(name):
    name = re.sub(r'^(?:opdef:/)?(?:vop|shop)/', '', name.lower().split('?')[0])
    name = re.sub(r'::[0-9.]+$', '', name).removeprefix('mantra::')
    for prefix in ('karma::', 'karma:', 'materialx::', 'mtlx:', 'houdini::', 'sidefx::'):
        name = name.removeprefix(prefix)
    if name.startswith('nd_'):
        name = re.sub(r'_\d+$', '', name[3:])
        name = re.sub(r'_(?:surfaceshader|displacementshader|material|float|color[34]|vector[234])(?:fa)?$', '', name)
    else:
        name = name.removeprefix('mtlx').lstrip('_') if name.startswith('mtlx') else name
    return {'kma_standard_surface': 'standard_surface', 'kma_open_pbr_surface': 'open_pbr_surface',
            'karmastandardsurface': 'standard_surface', 'karmaopenpbrsurface': 'open_pbr_surface',
            'openpbr_surface': 'open_pbr_surface'}.get(name, name)


def matches(op: str) -> bool:
    return _op(op) in _VEX | _BUILDERS | _SURFACES


def _select(values, names):
    return {name: v for name in names if (v := pick(values, name)) is not None}


def _mtlx(key, node, values, out):
    op = _op(node.op)
    sig = str(values.get('signature', '')).lower()
    if not sig and node.op.lower().startswith('nd_'):
        sig = node.op.lower().rsplit('_', 1)[-1]
    # Active signature parameters supply defaults. A wired socket always wins.
    data = dict(values)
    for name, value in values.items():
        if sig and name.lower().endswith('_' + sig):
            port = name[:-len(sig)-1]
            if not isinstance(values.get(port), Link):
                data[port] = value
    if op in _SURFACES:
        ports = _OPEN if op == 'open_pbr_surface' else _STANDARD
        inputs = _select(data, ports)
        if node.op.lower() == 'nd_standard_surface_surfaceshader_100':
            inputs.setdefault('base', .8)
            inputs.setdefault('base_color', _WHITE)
        for port, value in data.items():
            if isinstance(value, Link) and value not in inputs.values():
                out.note('unsupported', key, f'Unmapped surface input {port}')
        return Node(op, inputs, 'surface')
    kind = node.kind
    if sig in ('float', 'default'):
        kind = 'float'
    elif sig.startswith('vector'):
        kind = 'vector'
    elif sig.startswith('color'):
        kind = 'color'
    if op == 'bind' and data.get('name') == 'uv':
        return Node('texcoord', {'index': 0}, 'vector')
    if op in ('image', 'tiledimage', 'texture', 'texturemap', 'kma_texture'):
        inputs = _select(data, ('default',))
        inputs['file'] = pick(data, 'file', 'map', 'filename', 'texture', 'texmap', default='')
        if op in ('texture', 'texturemap') and isinstance(inputs['file'], Link):
            source = out.nodes[inputs['file'].node]
            inputs['file'] = source.inputs.get('value') if source.op == 'constant' else ''
            if not isinstance(inputs['file'], str):
                inputs['file'] = ''
        if not inputs['file']:
            out.note('unsupported', key, 'Image has no file')
        uv = pick(data, 'texcoord', 'uv', 'uvw', 'st')
        if uv is None and op in ('texture', 'texturemap'):
            if any(isinstance(data.get(axis), Link) for axis in ('s', 't')):
                uv = out.add(key+'__st', 'combine3', {'in1': data.get('s', 0.),
                             'in2': data.get('t', 0.), 'in3': 0.}, 'vector')
                if not all(axis in data for axis in ('s', 't')):
                    out.note('approximated', key, 'Missing texture coordinate component uses zero')
        if uv is not None:
            inputs['texcoord'] = uv
        if op == 'tiledimage':
            out.note('approximated', key, 'Tiled image uses untransformed texture coordinates')
        meta = {f'wrap_{a}': pick(data, a+'addressmode', 'wrap', default=node.meta.get('wrap_'+a, 'periodic'))
                for a in 'uv'}
        meta['colorspace'] = pick(data, 'filecolorspace', 'srccolorspace', 'colorspace',
                                  default=node.meta.get('colorspace', 'raw' if kind != 'color' else ''))
        if op in ('texture', 'texturemap'):
            for axis in ('wrap_u', 'wrap_v'):
                meta[axis] = {'repeat': 'periodic', 'streak': 'clamp', 'decal': 'black'}.get(meta[axis], meta[axis])
            meta['colorspace'] = {'linear': 'raw', 'auto': ''}.get(meta['colorspace'], meta['colorspace'])
        return Node('image', inputs, 'float' if kind == 'float' else 'color', meta)
    if op in ('separate3c', 'separate3v', 'separate3', 'vectofloat'):
        # Channel selection happens per outgoing wire in translate.resolve.
        source = pick(data, 'in', 'vec', 'vector')
        if isinstance(source, Link):
            return source
        if isinstance(source, tuple):
            return Node('constant', {'value': source}, 'color')
        return None
    if op in ('null', 'dot', 'subnetconnector', 'suboutput'):
        return next((v for v in data.values() if isinstance(v, Link)), None)
    if op in ('multiply', 'add', 'subtract', 'divide', 'power'):
        a = pick(data, 'in1', 'input1', 'val1', 'base')
        b = pick(data, 'in2', 'input2', 'val2', 'exponent')
        if a is not None and b is not None:
            return Node(op, {'in1': a, 'in2': b}, kind)
    if op == 'mix' and (kind == 'surface' or sig == 'surfaceshader'):
        return Node('mix_shader', _select(data, ('fg', 'bg', 'mix')), 'surface')
    ports = {'constant': 'value', 'texcoord': 'index', 'mix': 'fg bg mix', 'invert': 'in',
             'clamp': 'in low high', 'extract': 'in index', 'combine3': 'in1 in2 in3',
             'normalmap': 'in scale normal', 'bump': 'height scale normal',
             'noise3d': 'position amplitude pivot', 'displacement': 'displacement scale'}
    if op in ports:
        inputs = _select(data, ports[op].split())
        if op == 'invert' and data.get('amount', 1) != 1:
            return Node('subtract', {'in1': data['amount'], 'in2': inputs.get('in', 0)}, kind)
        if op in ('texcoord', 'normalmap', 'bump'):
            kind = 'vector'
        elif op == 'displacement':
            meta = {'vector_displacement': True} if kind == 'vector' else {}
            return Node(op, inputs, 'displacement', meta)
        elif op == 'extract':
            kind = 'float'
        return Node(op, inputs, kind)
    return None


def _vex(key, node, data, out):
    shader = _op(node.op)
    classic = shader in ('classicshader', 'classicshadercore', 'mantrasurface', 'surfacemodel')
    out.note('approximated', key, 'VEX lobes, energy response and tint approximated by Standard Surface')
    used = set()
    aliases = {name.lower().replace('_', ''): name for name in data}
    consumed = set()

    def get(*names, default=0.):
        # Snapshots can carry both a spare parameter and a live socket alias.
        sources = []
        for name in names:
            source = name if name in data else aliases.get(name.lower().replace('_', ''))
            if source is not None:
                sources.append(source)
        if sources:
            source = next((s for s in sources if isinstance(data[s], Link)), sources[0])
            consumed.add(source)
            return data[source]
        return default

    def add(label, op, inputs, kind='float'):
        return out.add(key + '__' + label, op, inputs, kind)

    def mul(label, a, b, kind='float'):
        if b == 1 or b == _WHITE:
            return a
        if a == 1 or a == _WHITE:
            return b
        if isinstance(a, Link) or isinstance(b, Link):
            return add(label, 'multiply', {'in1': a, 'in2': b}, kind)
        if isinstance(a, tuple) and isinstance(b, tuple):
            return tuple(x*y for x, y in zip(a, b))
        if isinstance(b, tuple):
            a, b = b, a
        if isinstance(a, tuple):
            return tuple(x * b for x in a)
        return a * b

    def texture_parm(prefix, field):
        # Classic appends the layer number after the parameter name.
        return prefix[:-1]+field+'2' if prefix.endswith('2') else prefix+field

    def image(prefix, file, color=False):
        if isinstance(file, Link):
            source = out.nodes[file.node]
            if source.kind in ('float', 'color', 'vector') and not isinstance(source.inputs.get('value'), str):
                return file
            file = source.inputs.get('value') if source.op == 'constant' else None
        if not isinstance(file, str) or not file:
            out.note('unsupported', key, f'No file for {prefix}')
            return None
        wrap = get(texture_parm(prefix, 'textureWrap'), prefix+'wrap', default='periodic')
        wrap = {'repeat': 'periodic', 'streak': 'clamp', 'decal': 'black'}.get(wrap, wrap)
        space = get(texture_parm(prefix, 'textureColorSpace'), prefix+'colorSpace', default='' if color else 'raw')
        embedded.add(key+'__'+prefix+'_image')
        return out.add(key+'__'+prefix+'_image', 'image', {'file': file}, 'color',
                       {'colorspace': {'linear': 'raw', 'auto': ''}.get(space, space),
                        'wrap_u': wrap, 'wrap_v': wrap})

    def channel(prefix, tex, index):
        if isinstance(index, str) and index in ('0', '1', '2', '3', '4'):
            index = int(index)
        source = out.nodes[tex.node]
        if tex.output == 'alpha' or source.kind == 'float':
            return tex
        if index in (1, 2, 3):
            return add(prefix+'_channel', 'extract', {'in': tex, 'index': index-1})
        if index == 4 and source.op == 'image':
            return Link(tex.node, 'alpha')
        if tex.node not in embedded:
            out.note('approximated', key, f'{prefix} scalar input uses the red channel')
            return add(prefix+'_red', 'extract', {'in': tex, 'index': 0})
        source.kind = 'float'
        out.note('approximated', key, f'{prefix} luminance uses scalar texture sampling')
        return tex

    embedded = set()
    alpha = None

    def mapped(name, default, *aliases, prefix=None):
        nonlocal alpha
        value = get(name, *aliases, default=default)
        prefix = prefix or name
        toggle = texture_parm(prefix, 'useTexture')
        field = texture_parm(prefix, 'texture')
        wired = isinstance(pick(data, field), Link)
        if not get(toggle, default=wired):
            return value
        used.add(toggle.replace('_', '').lower())
        color = isinstance(default, tuple)
        tex = image(prefix, get(field, default=''), color)
        if tex is None:
            return value
        if color:
            if get(prefix+'useTextureAlpha', prefix+'textureUseAlpha'):
                if out.nodes[tex.node].op == 'image':
                    alpha = Link(tex.node, 'alpha')
                else:
                    out.note('unsupported', key, f'{prefix} has no image alpha')
            intensity = get(texture_parm(prefix, 'textureIntensity'), default=1.)
            if isinstance(intensity, (int, float)) and intensity < 1:
                tex = add(prefix+'_mix', 'mix', {'fg': tex, 'bg': _WHITE, 'mix': max(0, intensity)}, 'color')
            else:
                tex = mul(prefix+'_intensity', tex, intensity, 'color')
        else:
            tex = channel(prefix, tex, get(texture_parm(prefix, 'monoChannel')))
        return mul(prefix+'_factor', value, tex, 'color' if color else 'float')

    if shader in _LOBE:
        opacity = get('opac', 'opacity', 'Of', default=_WHITE)
        if shader in ('v_constant', 'pbremission'):
            inputs = dict(base=0., specular=0., emission=get('intensity', default=1.),
                          emission_color=get('clr', 'color', 'Cf', default=_WHITE))
            if get('alpha', default=1.) != 1:
                out.note('unsupported', key, 'Separate VEX coverage alpha')
        elif shader in ('v_clay', 'pbrdiffuse'):
            inputs = dict(base=1., base_color=get('diff', 'color', default=_WHITE),
                          diffuse_roughness=get('drough', 'rough'), specular=0.)
        else:
            metal = shader in ('v_metal', 'pbrmetallic')
            glass = shader in ('v_glass', 'pbrnonmetallic')
            inputs = dict(base=float(metal or shader == 'v_plastic'), metalness=float(metal),
                          base_color=get('Fzero', 'refl', 'spec', default=_WHITE) if metal else
                                     get('diff', default=_WHITE),
                          specular=get('reflect', default=1.),
                          specular_color=get('spec', 'color', 'Fzero', default=_WHITE) if not metal else _WHITE,
                          specular_roughness=get('rough', default=.2),
                          specular_IOR=get('ior', 'eta', default=1.5),
                          specular_anisotropy=get('aniso'), specular_rotation=get('anisodir', 'aniso_angle'))
            if glass:
                inputs.update(transmission=get('refract', default=1.),
                              transmission_color=get('transmit', 'transcolor', default=_WHITE),
                              transmission_depth=get('transdist'), transmission_dispersion=get('dispersion'),
                              thin_walled=get('thinfilm'))
                if shader == 'pbrnonmetallic':
                    inputs['transmission_color'] = mul('trans_tint', inputs['transmission_color'],
                                                       inputs['specular_color'], 'color')
            if get('envmap', default=''):
                out.note('unsupported', key, 'Local VEX environment map')
    elif classic:
        reflect = get('refl_enable', default=1)
        metal = mapped('spec_metallic', 0., prefix='refl_metallic') if reflect else 0.
        base = mapped('diff_color', (.2,)*3, 'diff_clr', 'basecolor')
        spec = mapped('spec_color', _WHITE, 'spec_clr', 'refl_color', 'refl_clr', prefix='refl_color')
        if metal == 1:
            base = spec
        elif metal:
            base = add('metal_color', 'mix', {'fg': spec, 'bg': base, 'mix': metal}, 'color')
        inputs = dict(base=get('diff_int', default=1.) if get('diff_enable', default=1) or metal else 0.,
                      base_color=base, metalness=metal, diffuse_roughness=get('diff_rough'),
                      specular=mapped('spec_int', 1., prefix='refl_mask') if reflect else 0.,
                      specular_color=spec, specular_IOR=get('ior_in', 'ior', default=1.33),
                      specular_roughness=mapped('spec_rough', .3, 'refl_rough', prefix='refl_rough'),
                      specular_anisotropy=get('spec_aniso'), specular_rotation=get('spec_anisodir'),
                      coat=mapped('spec_int2', 1., prefix='refl_mask2') if get('refl_enable2') else 0.,
                      coat_roughness=mapped('spec_rough2', 0., 'refl_rough2', prefix='refl_rough2'),
                      coat_color=mapped('spec_color2', _WHITE, 'spec_clr2', 'refl_color2', 'refl_clr2', prefix='refl_color2'),
                      coat_anisotropy=get('spec_aniso2'), coat_rotation=get('spec_anisodir2'),
                      transmission=mapped('refr_int', 1., prefix='refr_mask') if get('refr_enable') else 0.,
                      transmission_color=mul('trans_color', mapped('refr_color', _WHITE, 'refr_clr', 'refr_colorBaseColor'),
                                             get('refr_transcolor', 'transcolor', default=_WHITE), 'color'),
                      transmission_extra_roughness=mapped('refr_rough', 0.),
                      transmission_dispersion=get('refr_disp'),
                      transmission_depth=get('refr_transdist', 'transdist', default=.1), thin_walled=get('refr_thin'),
                      subsurface=get('sss_int', default=1.) if get('sss_enable') else 0.,
                      subsurface_color=mapped('sss_color', _WHITE, 'sss_clr'), subsurface_scale=get('sss_dist', default=.1),
                      emission=get('emit_int', default=1.) if get('emit_enable') else 0.,
                      emission_color=mapped('emission_color', _WHITE, 'emit_clr', 'emit_color', prefix='emission'))
        opacity = mul('opacity', mapped('opacity_color', _WHITE, 'opac_clr', 'opac_color'), get('opac_int', default=1.), 'color')
    else:
        rough = mapped('rough', .3, 'roughness')
        inputs = dict(base=get('albedomult', default=1.), base_color=mapped('basecolor', (.2,)*3),
                      metalness=mapped('metallic', 0., 'metalness'), specular=mapped('reflect', 1., 'specular'),
                      specular_roughness=rough, diffuse_roughness=rough, specular_IOR=mapped('ior', 1.5),
                      specular_anisotropy=mapped('aniso', 0.), specular_rotation=mapped('anisodir', 0.),
                      coat=mapped('coat', 0.), coat_roughness=mapped('coatrough', 0.),
                      transmission=mapped('transparency', 0., 'transmission'),
                      transmission_color=mapped('transcolor', _WHITE), transmission_depth=mapped('transdist', .1),
                      transmission_dispersion=mapped('dispersion', 0.), subsurface=mapped('sss', 0.),
                      subsurface_radius=mapped('ssscolor', _WHITE), subsurface_scale=mapped('sssdist', .1),
                      subsurface_anisotropy=get('sssphase'), sheen=mapped('sheen', 0.),
                      emission=get('emitint', 'emission'), emission_color=mapped('emitcolor', _WHITE))
        opacity = mul('opacity', mapped('opaccolor', _WHITE), get('opac', 'opacity', default=1.), 'color')
    if get('alphablendmode') == 'opaque':
        opacity = _WHITE
    elif alpha:
        opacity = mul('alpha', opacity, alpha, 'color')
    inputs['opacity'] = opacity if isinstance(opacity, (tuple, Link)) else (opacity,)*3
    for layer, port in [('base', 'normal'), ('coat', 'coat_normal')]:
        if layer == 'coat' and not get('separateCoatNormals'):
            continue
        normal = get(port, 'N' if layer == 'base' else 'coatN', default=None)
        if get(layer+'BumpAndNormal_enable', default=layer == 'coat'):
            bump = get(layer+'BumpAndNormal_type', default='normal') == 'bump'
            prefix = layer + ('Bump' if bump else 'Normal')
            tex = image(prefix, get(texture_parm(prefix, 'texture'), prefix+'bumpTexture', default=''))
            if tex and bump:
                normal = add(prefix, 'bump', {'height': channel(prefix, tex, get(prefix+'channel')),
                                               'scale': get(prefix+'bumpScale', prefix+'scale', default=.05)}, 'vector')
            elif tex:
                if get(prefix+'flipX') or get(prefix+'flipY') or get(prefix+'vectorSpace', default='uvtangent') != 'uvtangent':
                    out.note('approximated', key, 'Using unflipped tangent-space normal map')
                normal = add(prefix, 'normalmap', {'in': tex, 'scale': get(prefix+'scale', default=1.)}, 'vector')
        if normal is not None:
            inputs[port] = normal
    if get('dispTex_enable') and 'displacement' not in out.outputs:
        if get('dispTex_type', default='disp') != 'disp':
            out.note('unsupported', key, 'Vector displacement texture')
        elif (tex := image('dispTex', get('dispTex_texture', default=''))):
            height = channel('dispTex', tex, get('dispTex_channel'))
            height = add('offset', 'add', {'in1': height, 'in2': get('dispTex_offset', default=-.5)})
            out.outputs['displacement'] = add('disp', 'displacement',
                {'displacement': height, 'scale': get('dispTex_scale', default=.05)}, 'displacement')
    for name, value in data.items():
        clean = name.lower().replace('_', '')
        if value and clean.endswith(('usetexture', 'usetexture2')) and clean not in used:
            out.note('unsupported', key, f'Unmapped texture toggle {name}')
        if value and (clean.endswith('usepointcolor') or clean in ('opacpointalpha', 'dispnoiseenable')):
            out.note('unsupported', key, f'Ignored {name}')
        if isinstance(value, Link) and name not in consumed:
            out.note('unsupported', key, f'Unmapped VEX input {name}')
    if get('alphablendmode') == 'mask':
        out.note('approximated', key, 'Alpha cutoff replaced by continuous opacity')
    if get('uvrot') or get('uvtrans', default=(0., 0.)) != (0., 0.) or get('uvscale', default=(1., 1.)) != (1., 1.):
        out.note('unsupported', key, 'Embedded VEX texture UV transform')
    return Node('standard_surface', inputs, 'surface')


def _map(key, node, values, out):
    if _op(node.op) in _VEX:
        return _vex(key, node, values, out)
    return _mtlx(key, node, values, out)


def convert(raw: Graph) -> Graph:
    raw.validate()
    outputs = dict(raw.outputs)
    notes = list(raw.notes)
    pending = list(outputs)
    while pending:
        terminal = pending.pop()
        link = outputs[terminal]
        builder = raw.nodes[link.node]
        if _op(builder.op) not in _BUILDERS | {'suboutput', 'collect'}:
            continue
        outputs.pop(terminal)
        for port, names in _PORTS.items():
            source = pick(builder.inputs, *names)
            if isinstance(source, Link) and port not in outputs:
                outputs[port] = source
                pending.append(port)
        if terminal not in outputs:
            notes.append(('unsupported', link.node, f'Builder has no wired {terminal} terminal'))

    def normalize_socket(value):
        if isinstance(value, Link) and _op(raw.nodes[value.node].op) in ('separate3c', 'separate3v', 'separate3', 'vectofloat'):
            socket = value.output.lower()
            if socket in ('fval1', 'fval2', 'fval3'):
                return Link(value.node, 'rgb'[int(socket[-1])-1])
            if socket in ('x', 'y', 'z', 'outx', 'outy', 'outz'):
                return Link(value.node, 'rgb'['xyz'.index(socket[-1])])
        return value

    nodes = {k: replace(n, inputs={p: normalize_socket(v) for p, v in n.inputs.items()})
             for k, n in raw.nodes.items()}
    return translate(replace(raw, nodes=nodes, outputs=outputs, notes=notes), _map)


def sample() -> Graph:
    raw = Graph('Karma painted metal')
    uv = raw.add('uv', 'mtlxtexcoord', {'index': 0}, 'vector')
    paint = raw.add('paint', 'mtlximage::2.0', {'file': 'paint.<UDIM>.exr', 'texcoord': uv,
                                                'signature': 'color3', 'filecolorspace': 'acescg'})
    surface = raw.add('painted', 'mtlxstandard_surface', {'base_color': paint, 'metalness': .7,
                                                          'specular_roughness': .35}, 'surface')
    raw.outputs['surface'] = raw.add('material', 'mtlxsurfacematerial', {'surfaceshader': surface}, 'surface')
    return raw
