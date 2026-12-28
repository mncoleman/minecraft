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
    inside(w,(124.5,145.2,92.5),(126,144.2,76),'i_living');inside(w,(121.5,146,96.5),(128,148,112),'i_hall')
    inside(w,(152,145.5,126),(163,143,116),'i_dining');inside(w,(167,145.5,126.5),(175,144,115),'i_lib')
    inside(w,(127.5,138.5,85.5),(121,135.5,68),'i_bath');inside(w,(121,152.5,60),(128,150,73),'i_master')
    inside(w,(120,152.3,92.5),(122,150.4,78),'i_cherry');inside(w,(157.5,152.3,127),(152,150,119),'i_forest')
    inside(w,(161,152,127),(168,150,120),'i_star');inside(w,(180.5,152.3,120.5),(191,150.5,120.5),'i_moon')
    inside(w,(163.5,138.3,126),(153,136,117),'i_kitchen');inside(w,(114.5,138.5,112),(128,137,106),'i_grotto')
    ims=[Image.open(f'{SCRATCH}/i_{n}.png').resize((800,507)) for n in ('living','hall','dining','lib','bath','master','cherry','forest','star','moon','kitchen','grotto')]
    for k in range(3):
        M=Image.new('RGB',(1600,1014))
        for i,im in enumerate(ims[k*4:k*4+4]):M.paste(im,(i%2*800,i//2*507))
        M.save(f'{SCRATCH}/m{k}.png')
