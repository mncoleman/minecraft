import sys, math, json, collections
sys.path.insert(0, "/Users/matthewcoleman/Code/personal-repos/minecraft/builds/minas-tirith")
import mtapi
def rx(z): return 2800 + 110*math.sin((z-1830)/260)
hm = mtapi.heightmap(2743, 1560, 2994, 1820)
inplot = {k:v for k,v in hm.items() if rx(k[1])+38 <= k[0] <= rx(k[1])+198}
ys = collections.Counter(v[0] for v in inplot.values()); bl = collections.Counter(v[1] for v in inplot.values())
print(len(inplot), sorted(ys.items()), bl.most_common(15))
json.dump({f"{k[0]},{k[1]}":v for k,v in inplot.items()}, open("hm.json","w"))
