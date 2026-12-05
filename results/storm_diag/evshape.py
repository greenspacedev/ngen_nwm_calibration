import json, os, numpy as np, pandas as pd
S=os.environ.get("CAL_WORKSPACE", "<workspace>") + "/agents/runs/x07-baseflow-scorecard/scratch"
pc=pd.read_csv(f"{S}/bf44/per_catchment_baseflow.csv",dtype={"gage":str})
meta=pc[(pc.arm=="t2m4")&(pc.window=="valid")].set_index(["gage","cat_id"])[["qa_ok","group"]]
def ma(a,w): 
    c=np.convolve(a,np.ones(w)/w,mode="same"); return c
rows=[]
for arm in ["t2m2","t2m4"]:
    for g in sorted(os.listdir(f"{S}/score44/{arm}")):
        sd=f"{S}/score44/{arm}/{g}/series_valid"; md=f"{S}/masks44/b080_t090/{g}"
        h=json.load(open(f"{sd}/series.json")); mh=json.load(open(f"{md}/baseflow_mask.json"))
        n=h["n_steps"]; cats=h["catchments"]
        x=np.fromfile(f"{sd}/series.f32",np.float32).reshape(len(cats),2,n).astype(float)
        m=np.fromfile(f"{md}/baseflow_mask.u8",np.uint8).reshape(len(mh["catchments"]),mh["n_steps"])[:,h["k0"]:h["k1"]+1]
        mi={c:i for i,c in enumerate(mh["catchments"])}
        for i,c in enumerate(cats):
            if not meta.get("qa_ok",{}).get((g,c),False) if False else not (g,c) in meta.index or not meta.loc[(g,c),"qa_ok"]: continue
            q,s=x[i]; mk=m[mi[c]]; ev=np.isfinite(q)&(mk==0)
            if ev.sum()<100: continue
            mu=q[np.isfinite(q)].mean()
            r=dict(arm=arm,gage=g,cat_id=c,group=meta.loc[(g,c),"group"])
            r["ev_h"]=np.abs(s-q)[ev].mean()/mu
            for w in (24,72): r[f"ev_ma{w}"]=np.abs(ma(s,w)-ma(q,w))[ev].mean()/mu
            best=(1e9,0)
            for L in range(-12,13):
                ss=np.roll(s,L); v=np.abs(ss-q)[ev][24:-24].mean()/mu
                if v<best[0]: best=(v,L)
            r["ev_bestlag"],r["lag"]=best
            # amplitude: event-hour sim/nwm ratio of std (flashiness)
            r["flash_ratio"]=np.std(np.diff(s)[ev[1:]])/max(np.std(np.diff(q)[ev[1:]]),1e-12)
            rows.append(r)
d=pd.DataFrame(rows)
d["nonarid"]=~d.group.str.startswith("arid")
print(d.groupby(["arm","nonarid"])[["ev_h","ev_ma24","ev_ma72","ev_bestlag","lag","flash_ratio"]].median().round(3).to_string())
v=d[(d.arm=="t2m4")]
print(v.groupby("group")[["ev_h","ev_ma24","ev_ma72","ev_bestlag","lag","flash_ratio"]].median().round(3).to_string())
d.to_csv("/tmp/claude-1000/s/631384370508/scratchpad/evshape.csv",index=False)
