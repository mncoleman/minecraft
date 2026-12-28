from place import *
from verify import live
from collections import Counter
w,own=load(); L=live(w); K=np.array([kind(n) for n in w.names]); isl=np.array([parse(n)[0]=="lava" for n in w.names]); W=np.array([parse(n)[0]=="water" for n in w.names])
print('design lava',int(isl[w.g].sum()),'orig lava',int(isl[w.orig].sum()),'live lava',int(isl[L].sum()))
d=isl[w.g]&~isl[L]; print('lava now missing',int(d.sum()),Counter(w.names[i] for i in L[d]).most_common(6)); q=np.argwhere(d); print(q[:3]+[X0,Y0,Z0] if len(q) else '')
n=[w.names.index(x) for x in("grass_block[snowy=false]","dirt[]" if "dirt[]" in w.names else "dirt")]
g=(w.g==n[0])&(L==n[1]); up=np.roll(w.g,-1,1)[g]; ul=np.roll(L,-1,1)[g]
print('grass->dirt',int(g.sum()),'orig grass',int((w.orig[g]==n[0]).sum()),Counter((w.names[a].split('[')[0],w.names[b].split('[')[0]) for a,b in zip(up,ul)).most_common(8)); print(Counter(tuple((p//32*32+[X0,Y0,Z0]).tolist()) for p in np.argwhere(g)).most_common(8))
c=Counter(); ex={}
for p in np.argwhere((L!=w.g)&~g):
    k=(w.names[w.g[tuple(p)]].split('[')[0],w.names[L[tuple(p)]].split('[')[0]); c[k]+=1; ex.setdefault(k,tuple(int(v) for v in p+[X0,Y0,Z0]))
for k,v in c.most_common(30): print(v,k,ex[k])
