from interiors import *;from view import *
w=World();build(w);finish(w)
s=reach(w,(126,143,104),(90,60,48,210,175,155))
T=dict(living=(125,143,86),music=(126,143,69),dining=(158,143,125),library=(172,143,125),turret=(187,143,125),study=(174,143,115),bridge=(187,143,133),eastgate=(200,143,120),deckA=(116,143,70),deckN=(126,143,55),deckL=(145,143,125),baths=(127,136,80),grotto=(126,136,117),cellar=(126,136,61),gallery=(126,150,95),master=(126,150,67),cherry=(122,150,86),bath=(131,150,84),galL=(145,150,118),forest=(157,150,122),star=(164,150,126),moonS=(174,150,121),moon=(187,150,116),kitchen=(158,136,118),workshop=(172,136,125),alchemy=(184,136,120),balW=(116,150,80),balS=(164,150,130),plaza=(95,128,123),forecourt=(146,143,76),lakegate=(102,69,58),moongate=(127,75,146),lobby=(125,69,93))
print('main',{k:'x' for k,p in T.items() if not can(s,*p,r=1)},len(s))
s2=reach(w,(125,69,91),(90,60,48,210,85,155));print('low',can(s2,102,69,58),can(s2,127,75,146),len(s2))
b=(90,60,45,210,190,155);d=dark(w,s|s2,b)
from collections import Counter
print('dark',len(d),Counter((x//8*8,int(h)//7*7,z//8*8) for x,h,z in d).most_common(30))
if __name__=='__main__':
    shot(w,(70,158,150),(125,140,105),SCRATCH+'/x1.png',W=1300,H=820,fov=75)
    shot(w,(150,95,185),(145,128,118),SCRATCH+'/x2.png',W=1300,H=820,fov=75)
    shot(w,(185,170,60),(140,145,95),SCRATCH+'/x3.png',W=1300,H=820,fov=75)
    inside(w,(174.5,147.3,113.8),(174.5,144,121),'i_study') 
    inside(w,(127.5,70.7,64),(127.5,70,100),'i_tun')
