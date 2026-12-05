import json, os, numpy as np, pandas as pd
S=os.environ.get("CAL_WORKSPACE", "<workspace>") + "/agents/runs/x07-baseflow-scorecard/scratch"
pc=pd.read_csv(f"{S}/bf44/per_catchment_baseflow.csv",dtype={"gage":str})
meta=pc[(pc.arm=="t2m4")&(pc.window=="valid")].set_index(["gage","cat_id"])[["qa_ok","group"]]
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
            if (g,c) not in meta.index or not meta.loc[(g,c),"qa_ok"]: continue
            q,s=x[i]; ev=(m[mi[c]]==0)&np.isfinite(q)
            e=np.flatnonzero(np.diff(np.r_[0,ev.astype(np.int8),0])); segs=[(a,b) for a,b in zip(e[::2],e[1::2]) if b-a>=12]
            if len(segs)<8: continue
            vq=np.array([q[a:b].sum() for a,b in segs]); vs=np.array([s[a:b].sum() for a,b in segs])
            # log-space: how well does sim reproduce storm-to-storm variation in volume
            lq,ls=np.log(vq),np.log(np.maximum(vs,1e-9))
            slope=np.polyfit(lq,ls,1)[0]
            rows.append(dict(arm=arm,group=meta.loc[(g,c),"group"],n_ev=len(segs),r_log=np.corrcoef(lq,ls)[0,1],slope_log=slope,
                             vol_ratio_big=vs[vq>=np.quantile(vq,0.75)].sum()/vq[vq>=np.quantile(vq,0.75)].sum(),
                             vol_ratio_small=vs[vq<=np.quantile(vq,0.5)].sum()/vq[vq<=np.quantile(vq,0.5)].sum()))
d=pd.DataFrame(rows); d["nonarid"]=~d.group.str.startswith("arid")
c=["n_ev","r_log","slope_log","vol_ratio_big","vol_ratio_small"]
print(d.groupby(["arm","nonarid"])[c].median().round(3).to_string())
print(d[d.arm=="t2m4"].groupby("group")[c].median().round(3).to_string())
