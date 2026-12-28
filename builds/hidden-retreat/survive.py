"""Ask a real server whether each fitting in the design can hold on where it is."""
from rstest import *
from assemble import load
from place import kind, HANG
from concurrent.futures import ThreadPoolExecutor
SKIP=("tripwire","redstone_wire","piston","comparator","repeater","bubble_column","kelp","pale_hanging_moss")
D6=((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))
def run(w,verbose=True):
    new=w.g!=w.orig
    ids=[i for i,n in enumerate(w.names) if kind(n) in (2,3) and not parse(n)[0] in("water","lava") and not any(s in n for s in SKIP) or parse(n)[0] in ("cave_vines_plant",)]
    q=np.argwhere(new&np.isin(w.g,ids)); ctx={}
    for p in q:
        s=w.names[w.g[tuple(p)]]; nb=tuple(w.names[w.g[tuple(p+np.array(d))]] for d in D6)
        n,pr=parse(s)
        keep=[2,3]+([0,1,4,5] if ("wall" in n or n in("lever","ladder","stone_button","amethyst_cluster","campfire") or "_door" in n or "_bed" in n or "bud" in n) else [])
        k=(s,tuple(nb[i] if i in keep else "air" for i in range(6))); ctx.setdefault(k,[]).append(tuple(int(v) for v in p+[X0,Y0,Z0]))
    L=list(ctx); print(len(q),'fittings',len(L),'contexts')
    n=62; rcon([f"forceload add {a} {b} {a+127} {b+127}" for a in(1000,1128) for b in(1000,1128)]); time.sleep(4)
    pos=[(1002+4*(i%n),100+(i//(n*n))*5,1002+4*((i//n)%n)) for i in range(len(L))]
    c1=[];c2=[];c3=[]
    for (s,nb),(x,y,z) in zip(L,pos):
        wet="waterlogged=true" in s or parse(s)[0] in("seagrass","lily_pad","sea_pickle")
        
        for d,b in zip(D6,nb):
            if parse(b)[0] in("water","lava") and not wet: b="air"
            if parse(b)[0] in ("sand","gravel"): b="dirt"
            c1.append(f"setblock {x+d[0]} {y+d[1]} {z+d[2]} {b} strict")
        c1.append(f"setblock {x} {y} {z} {s} strict")
        for d,b in zip(D6,nb):
            if parse(b)[0] in("water","lava") and not wet: b="air"
            if parse(b)[0] in ("sand","gravel"): b="dirt"
            if parse(b)[0]==parse(s)[0] and "lantern" not in s: continue
            a=(x+d[0],y+d[1],z+d[2]); c2+=["setblock %d %d %d %s strict"%(*a,"dirt" if b!="dirt" else "stone"),"setblock %d %d %d %s"%(*a,b)]
        c3.append(f"execute if block {x} {y} {z} {parse(s)[0]}")
    def par(c):
        ch=[c[i:i+3000] for i in range(0,len(c),3000)]
        with ThreadPoolExecutor(3) as e: return list(e.map(rcon,ch))
    par(c1); par(c2); time.sleep(1)
    res=[]
    with ThreadPoolExecutor(3) as e:
        for o in e.map(lambda i:rcon(c3[i:i+500]),range(0,len(c3),500)): res+=[('passed' in l) for l in o.replace("Test passed","\nTest passed\n").replace("Test failed","\nTest failed\n").splitlines() if 'Test ' in l]
    print('answers',len(res)); bad={}
    for k,ok in zip(L,res):
        if not ok: bad[k]=ctx[k]
    return bad
if __name__=='__main__':
    w,own=load(); bad=run(w); g={}
    for (s,nb),ps in bad.items():
        g.setdefault((parse(s)[0],"hanging" if "hanging=true" in s else "",'above '+nb[2].split('[')[0],'below '+nb[3].split('[')[0]),[]).extend(ps)
    print('fail',sum(map(len,g.values())))
    for k,v in sorted(g.items(),key=lambda t:-len(t[1])): print(len(v),k,v[:4])
