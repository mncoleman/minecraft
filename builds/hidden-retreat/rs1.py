from rstest import *
import interiors,tower
from kit import finish
w=World();interiors.build(w);tower.build(w);finish(w)
b=(169,141,112,178,150,120);put(w,b)
O=["bookshelf","air","piston_head","moving_piston"]
def st(t): time.sleep(1.2);print(t,'door',what(174,143,117,O),what(174,144,117,O),'| comparator wire',[p for p in range(16) if isb(175,143,116,f"redstone_wire[power={p}]")],[p for p in range(16) if isb(172,143,114,f"redstone_wire[power={p}]")],'torch',what(172,143,116,["redstone_wall_torch[lit=true]","redstone_wall_torch[lit=false]"]))
st('start')
for s in (0,5,2,5,4):
    rcon([f"item replace block 175 143 118 container.{s} with air",f"item replace block 175 143 118 container.{s} with book"]);st(f'slot {s+1}')
b=(180,130,266,192,143,276);put(w,b)
P=(187,133,270);
def st2(t,d=1.2): time.sleep(d);print(t,'vault',what(187,133,270,O),what(187,134,270,O),'torch',what(184,133,270,["redstone_wall_torch[lit=true]","redstone_wall_torch[lit=false]"]))
st2('start');poke(184,133,269,w.get(184,133,269));st2('after update')
rcon("setblock 183 133 269 lever[face=wall,facing=north,powered=true]");poke(183,133,268,w.get(183,133,268));poke(183,132,270,w.get(183,132,270));st2('lever on')
rcon("setblock 183 133 269 lever[face=wall,facing=north,powered=false]");poke(183,132,270,w.get(183,132,270));st2('lever off')
