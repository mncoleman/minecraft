from rstest import *
import tower
from kit import finish
w=World();tower.build(w);finish(w)
O=["bookshelf","air","piston_head","moving_piston"]
def upd(*ps): rcon([c for p in ps for c in (f"setblock {p[0]} {p[1]} {p[2]} glass",f"setblock {p[0]} {p[1]} {p[2]} {w.get(*p)}")])
T=(184,133,269);P1=(185,133,269);P2=(185,134,269)
def st(t):
    time.sleep(1); print(t,what(187,133,270,O),what(187,134,270,O),what(184,133,270,["redstone_wall_torch[lit=true]","redstone_wall_torch[lit=false]"]))
upd(P1,P2);st('closed?')
for s in('true','false'):
    rcon(f"setblock 183 133 269 lever[face=wall,facing=north,powered={s}]");upd(T);st('lever '+s)
rcon("setblock 183 133 271 stone_button[face=wall,facing=south,powered=true]");upd(T);st('button on')
rcon("setblock 183 133 271 stone_button[face=wall,facing=south,powered=false]");upd(T);st('button off')
