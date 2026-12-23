"""Debug: hillshaded top view of the height grid."""
import numpy as np, sys
from PIL import Image
from layout import *
G=grid(); H=G['H']
gz,gx=np.gradient(H,0.5)
n=np.stack([-gx,np.ones_like(H),gz],-1); n/=np.linalg.norm(n,axis=-1,keepdims=True)
s=np.clip(n@np.array([-.5,.7,-.5])/1.0,0,1)
t=np.clip((H+130)/115,0,1)[...,None]
col=np.array([40,50,110])*(1-t)+np.array([230,220,160])*t
col=col*(0.35+0.75*s[...,None])
col[...,1]+=G['L']*60
im=Image.fromarray(np.clip(col,0,255).astype(np.uint8))
im.save(os.path.join(CACHE,'hill.png'))
