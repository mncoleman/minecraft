from rstest import *
from assemble import load
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
w,own=load()
new=w.g!=w.orig
def cells(pred): 
    ids=[i for i,n in enumerate(w.names) if pred(n)]; q=np.argwhere(new&np.isin(w.g,ids)); return [tuple(int(v) for v in p+[X0,Y0,Z0]) for p in q]
nb=cells(lambda n:n.startswith("note_block")); pl=cells(lambda n:"pressure_plate" in n); tw=cells(lambda n:n.startswith("tripwire[") or n=="tripwire")
def groups(c,r=6):
    g=[]
    for p in c:
        h=[k for k in g if any(max(abs(p[i]-q[i]) for i in range(3))<=r for q in k)]
        for k in h: g.remove(k)
        g.append(sum(h,[])+[p])
    return g
G=groups(nb+tw); print([(len(g),np.min(g,0).tolist(),np.max(g,0).tolist()) for g in G])
for g in G:
    a,b=np.min(g,0),np.max(g,0); trig=[p for p in pl+tw if all(a[i]-3<=p[i]<=b[i]+3 for i in range(3))]
    if not trig: print('no trigger',a.tolist(),len(g)); continue
    if np.prod(b-a+5)>12000: print('big',a,b); 
    put(w,(*(a-3).tolist(),*(b+3).tolist()))
    # settle, then step on every trigger once
    ok={}
    rcon([f"setblock {x} {y-2} {z} {w.get(x,y-2,z)}" for x,y,z in trig[:1]])
    for t in trig:
        rcon([f"summon armor_stand {t[0]+.5} {t[1]+.1} {t[2]+.5} {{Tags:[\"t\"]}}"]); time.sleep(.9)
        near=[n for n in nb if max(abs(n[i]-t[i]) for i in range(3))<=8]
        out=rcon([f"execute if block {n[0]} {n[1]} {n[2]} note_block[powered=true]" for n in near]); ok[t]=out.count("passed")
        rcon(["kill @e[tag=t]"]); time.sleep(.5)
    print('group',a.tolist(),b.tolist(),'triggers',len(trig),'note blocks rung per trigger',list(ok.values()))
