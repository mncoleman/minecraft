import sys
from assemble import *
from walk import *
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
P=dict(plaza=(95,128,123),deckS=(170,143,130),bridgeN=(187,143,134),pav=(187,151,190),bridgeS=(187,143,247),rimW=(174,133,262),rimE=(200,133,262),eastgate=(202,143,120),rimWmid=(106,136,170),rimEmid=(274,136,190),cave_in=(230,87,243),cave_out=(301,87,234),foot=(329,71,234),towergarden=(187,73,252),moongate=(131,75,147),lobby=(125,69,93),lakegate=(102,69,58),tree=(167,65,178),bath=(140,68,190),pavilion=(207,71,199),hall=(126,143,104),stage=(143,79,57),box1=(135,84,54),box3=(125,94,54),window=(118,96,50),lookout=(150,144,23))
P.update({f't{y}':(187,y+1,(268 if (y-72)%20==0 else 256)) for y in (132,142,152,162,172,182,192)})
def run():
    w,own=load(); B=(-200,56,-190,376,205,376)
    s=reach(w,(126,143,104),B)
    print(len(s),'missing',[k for k,p in P.items() if not can(s,*p,r=2)])
    for k in ('lobby','foot','lakegate'):
        if not can(s,*P[k],r=2):
            s2=reach(w,P[k],B);print('from',k,len(s2),[q for q,p in P.items() if can(s2,*p,r=2)]); s|=s2
    d=dark(w,s,B); path=[c for c in d if own[c[0]-X0,int(math.ceil(c[1]-.01))-1-Y0,c[2]-Z0]>0]
    print('dark reachable',len(d),'on built blocks',len(path),path[:15])
    return w,own,s
if __name__=='__main__':
    w,own,s=run()
    S=SCRATCH
    shot(w,(255,205,330),(175,95,150),S+'/a1.png',W=1500,H=950,fov=70)
    shot(w,(165,140,250),(182,133,262),S+'/a2.png',W=1000,H=650,fov=75)
    shot(w,(212,150,132),(200,142,120),S+'/a3.png',W=1000,H=650,fov=75)
    shot(w,(90,140,136),(99,128,126),S+'/a4.png',W=1000,H=650,fov=80)
    shot(w,(150,100,170),(145,115,122),S+'/a5.png',W=1000,H=850,fov=75)
