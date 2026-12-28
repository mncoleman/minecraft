import time
from extras import rcon, tool, W
E=f"execute in minecraft:{W} "
print(rcon([E+"run forceload add 160 100 185 125",E+"run forceload add 30 -20 45 20"])[:200]); time.sleep(4)
import interiors
def door(): return rcon([E+f"if block 174 {y} 117 bookshelf" for y in (143,144)]).replace("\n"," ")
print("slots", rcon([E+"run data get block 175 143 118 Items"])[:300])
for s in (5,2,5,0):
    rcon([E+f"run item replace block 175 143 118 container.{s} with air"]); time.sleep(.4); rcon([E+f"run item replace block 175 143 118 container.{s} with book"]); time.sleep(2); print("slot",s+1,door())
print(rcon([E+"run forceload remove 160 100 185 125",E+"run forceload remove 30 -20 45 20"])[:200])
print(tool("lift",action="list",world=W)[1][:1500])
