import sys, time, importlib, numpy as np
from world import *
from kit import finish
from walk import reach, can
S=SCRATCH
def touched(mod):
    w=World(); mod.build(w); return (w.g!=w.orig)
if __name__=='__main__':
    import interiors, tower
    a=World(); interiors.build(a); ma=a.g!=a.orig
    b=World(); tower.build(b); mb=b.g!=b.orig
    o=np.argwhere(ma&mb); print('overlap lodge/tower',len(o), (o.min(0)+[X0,Y0,Z0],o.max(0)+[X0,Y0,Z0]) if len(o) else '')
    w=World(); interiors.build(w); tower.build(w); finish(w)
    s=reach(w,(126,143,104),(90,60,48,230,245,300))
    print('bridge mid',can(s,187,151,190),'tower br',can(s,187,143,250),'rimW',can(s,173,133,262),'rimE',can(s,201,133,262),'garden',can(s,187,73,250),len(s))
    shot(w,(100,175,215),(180,150,190),S+'/t1.png',W=1400,H=900,fov=80)
    shot(w,(187,146,140),(187,150,200),S+'/t2.png',W=1300,H=820,fov=75)
    shot(w,(215,100,190),(187,130,262),S+'/t3.png',W=1100,H=1100,fov=85)
    shot(w,(128,180,40),(126,162,75),S+'/t4.png',W=1300,H=820,fov=60)
