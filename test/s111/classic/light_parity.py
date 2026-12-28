# SPDX-License-Identifier: Apache-2.0
"""Run with private hython in a fresh session. Writes to a new temporary directory."""
from pathlib import Path
import tempfile
import hou, sys
import OpenImageIO as oiio
import numpy as np
from cycles_classic import rop
root=Path(tempfile.mkdtemp(prefix='classic-parity-'))
print('output', root, 'package', rop.__file__, flush=True)
obj=hou.node('/obj')
cam=obj.createNode('cam','cam1')
cam.parm('tz').set(4)
geo=obj.createNode('geo','box_test')
box=geo.createNode('box')
box.setDisplayFlag(True)
box.setRenderFlag(True)
light=obj.createNode('hlight','key')
light.parmTuple('t').set((1.,2.,3.))
light.parm('light_intensity').set(30.)
driver=hou.node('/out').createNode('cycles_classic')
for shape in (sys.argv[1:] or ['point']):
    light.parm('light_type').set(shape)
    assert light.parm('light_type').evalAsString()==shape
    print('shape',shape,flush=True)
    means=[]
    for backend in ('hydra','standalone'):
        target=root/(shape+'_'+backend+'.exr')
        driver.setParms(dict(backend=backend,camera=cam.path(),width=64,height=48,device='CPU',threads=3,samples=8,output=target.as_posix(),passes='depth,normal'))
        print('start',backend,flush=True)
        path=rop.render_frame(driver)
        f=oiio.ImageInput.open(str(path))
        assert f,oiio.geterror()
        a=f.read_image(format=oiio.FLOAT)
        names=f.spec().channelnames
        print(backend,a.shape,names,flush=True)
        channels=list(names)
        i=1
        while f.seek_subimage(i,0):
            channels.extend(f.spec().channelnames)
            values=f.read_image(format=oiio.FLOAT)
            print("part",i,f.spec().channelnames,values.min(),values.max(),flush=True)
            assert np.isfinite(values).all()
            i+=1
        f.close()
        assert a.shape[:2]==(48,64)
        rgb=a[:,:,[names.index(c) for c in ('R','G','B')]]
        print('rgb',rgb.min(),rgb.max(),rgb.mean(),flush=True)
        assert np.isfinite(rgb).all() and np.ptp(rgb)>.005
        if backend=='hydra':assert all(any(n.lower().startswith(c) for n in channels) for c in ('depth','normal'))
        means.append(float(rgb.mean()))
    ratio=means[0]/means[1]
    print('Hydra/standalone mean',ratio,flush=True)
    # Different sample sequences and edge coverage cause small changes.
    assert .95 < ratio < 1.05, (shape, means)
