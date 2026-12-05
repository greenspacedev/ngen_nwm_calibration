import json, os, numpy as np, pandas as pd
S=os.environ.get("CAL_WORKSPACE", "<workspace>") + "/agents/runs/x07-baseflow-scorecard/scratch"
pc=pd.read_csv(f"{S}/bf44/per_catchment_baseflow.csv",dtype={"gage":str})
meta=pc[(pc.arm=="t2m4")&(pc.window=="valid")].set_index(["gage","cat_id"])[["qa_ok","group"]]
rows=[]
for arm in ["t2m2","t2m4","uncalibrated-T2"]:
  for win in ["calib","valid"]:
    for g in sorted(os.listdir(f"{S}/score44/{arm}")):
        sd=f"{S}/score44/{arm}/{g}/series_{win}"; md=f"{S}/masks44/b080_t090/{g}"
        if not os.path.exists(f"{sd}/series.json"): continue
        h=json.load(open(f"{sd}/series.json")); mh=json.load(open(f"{md}/baseflow_mask.json"))
        n=h["n_steps"]; cats=h["catchments"]
        x=np.fromfile(f"{sd}/series.f32",np.float32).reshape(len(cats),2,n).astype(float)
        m=np.fromfile(f"{md}/baseflow_mask.u8",np.uint8).reshape(len(mh["catchments"]),mh["n_steps"])[:,h["k0"]:h["k1"]+1]
        mi={c:i for i,c in enumerate(mh["catchments"])}
        sc=pd.read_csv(f"{S}/score44/{arm}/{g}/score_{win}.csv").set_index("cat_id")
        for i,c in enumerate(cats):
            q,s=x[i]; mk=m[mi[c]]; ok=np.isfinite(q)&(mk!=255); bf=ok&(mk==1); ev=ok&(mk==0)
            T=q[ok].sum()
            if T<=0: continue
            rows.append(dict(arm=arm,win=win,gage=g,cat_id=c,
              d_tot=(s[ok].sum()-T)/T, d_ev=(s[ev].sum()-q[ev].sum())/T, d_bf=(s[bf].sum()-q[bf].sum())/T,
              ev_share_nwm=q[ev].sum()/T, ev_share_sim=s[ev].sum()/max(s[ok].sum(),1e-12),
              # peaks: top 1% hours of target
              d_top1=(s[ok][q[ok]>=np.quantile(q[ok],0.99)].sum()-q[ok][q[ok]>=np.quantile(q[ok],0.99)].sum())/T,
              et_ratio=sc.loc[c,"et_ratio_cfe"] if c in sc.index else np.nan))
d=pd.DataFrame(rows).join(meta,on=["gage","cat_id"])
d=d[d.qa_ok==True]
d.to_csv("/tmp/claude-1000/s/631384370508/scratchpad/voldec.csv",index=False)
cols=["d_tot","d_ev","d_bf","d_top1","ev_share_nwm","ev_share_sim","et_ratio"]
print(d.groupby(["win","arm"])[cols].median().round(3).to_string())
v=d[(d.arm=="t2m4")&(d.win=="valid")]
print("\nM4 held-out by class (median):"); print(v.groupby("group")[cols].median().round(3).to_string())
print("\ncorr(d_ev,d_bf) M4 valid: %.2f; share of catchments with d_ev<0 & d_bf>0: %.2f; d_ev<0 & d_bf<=0: %.2f"%(v.d_ev.corr(v.d_bf),((v.d_ev<0)&(v.d_bf>0)).mean(),((v.d_ev<0)&(v.d_bf<=0)).mean()))
print("n",len(v))
