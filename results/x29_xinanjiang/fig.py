import json, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
O="/tmp/claude-1000/s/631384370508/scratchpad/x29scored"
pc=pd.read_csv("/tmp/claude-1000/s/631384370508/scratchpad/x29an/per_catchment.csv.gz",dtype={"gage":str})
def ser(arm,g):
    sd=f"{O}/{arm}/{g}/series_valid"; h=json.load(open(f"{sd}/series.json"))
    x=np.fromfile(f"{sd}/series.f32",np.float32).reshape(len(h["catchments"]),2,h["n_steps"]); return h,x
fig,axs=plt.subplots(3,1,figsize=(11,10))
for ax,(g,lab) in zip(axs,[("02014000","rain"),("08378500","mixed snow/rain"),("06853800","arid rain-fed")]):
    s=pc[(pc.gage==g)&(pc.arm=="S")].sort_values("nmae"); c=s.cat_id.iloc[len(s)//2]
    hS,xS=ser("S",g); hX,xX=ser("X",g); i=hS["catchments"].index(c); j=hX["catchments"].index(c)
    q=xS[i,0]; k=int(np.nanargmax(q)); a,b=max(k-24*10,0),min(k+24*20,len(q))
    t=np.arange(a,b)/24
    ax.plot(t,q[a:b],"k",lw=1.6,label="NWM target"); ax.plot(t,xS[i,1,a:b],color="#c0504d",lw=1,label="Schaake (M4)"); ax.plot(t,xX[j,1,a:b],color="#4f81bd",lw=1,label="Xinanjiang")
    ax.set_title(f"{g} ({lab}), {c}, held-out, around the largest NWM peak"); ax.set_ylabel("m³/s"); ax.set_xlabel("days into WY2020")
axs[0].legend()
plt.tight_layout(); plt.savefig("/tmp/claude-1000/s/631384370508/scratchpad/x29an/hydrographs.png",dpi=110)
