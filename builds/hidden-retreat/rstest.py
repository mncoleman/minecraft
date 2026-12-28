"""Copy small boxes of the design into the local test server and work the redstone there."""
import subprocess, sys, time
from world import *
C="mcart32"
def rcon(cmds):
    if isinstance(cmds,str): cmds=[cmds]
    r=subprocess.run(["docker","exec","-i",C,"rcon-cli"],input="\n".join(cmds)+"\n",capture_output=True,text=True)
    return r.stdout
OFF=(0,0,0)
def put(w,box):
    x0,y0,z0,x1,y1,z1=box
    rcon([f"forceload add {x0-16} {z0-16} {x1+16} {z1+16}"]); time.sleep(2)
    c=[]
    for y in range(y0,y1+1):
        for x in range(x0,x1+1):
            for z in range(z0,z1+1):
                b=w.get(x,y,z); c.append(f"setblock {x} {y} {z} {b} strict")
    out=rcon(c); bad=[l for l in out.splitlines() if 'nknown' in l or 'nvalid' in l or 'xpected' in l]
    print(len(c),'set; bad',bad[:5]); time.sleep(1)
def poke(x,y,z,was="air"): rcon([f"setblock {x} {y} {z} glass",f"setblock {x} {y} {z} {was}"])
def isb(x,y,z,b): return 'passed' in rcon(f"execute if block {x} {y} {z} {b}")
def what(x,y,z,opts):
    return next((o for o in opts if isb(x,y,z,o)),'other')
