from place import *
from verify import live, fetch
w,own=load(); L=live(w); K=np.array([kind(n) for n in w.names]); W=np.array([parse(n)[0]=="water" for n in w.names])
m=(K[w.g]==9)&~W[L]&~np.isin(L,[i for i,n in enumerate(w.names) if is_air(parse(n)[0])]); q=np.argwhere(m); print('blocked cells',len(q),q.min(0)+[X0,Y0,Z0],q.max(0)+[X0,Y0,Z0])
b=w.g.copy(); w.g[m]=w.id("air"); send(w,"Hidden Retreat water channels",q); w.g=b
# wake the springs beside the gaps
gap=(K[w.g]==9)&~W[L]; near=np.zeros_like(gap)
for ax in range(3):
    for d in(-1,1): near|=np.roll(gap,d,ax)
src=near&(K[w.g]==3)&W[w.g]; s=np.argwhere(src); print('springs',len(s))
if len(s): send(w,"Hidden Retreat springs",s)
