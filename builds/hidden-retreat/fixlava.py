from place import *
from verify import live
w,own=load(); L=live(w); isl=np.array([parse(n)[0]=="lava" for n in w.names]); q=np.argwhere(isl[w.g]&~isl[L]); assert (w.g[tuple(q.T)]==w.orig[tuple(q.T)]).all()
send(w,"Hidden Retreat put back natural lava flows",q)
