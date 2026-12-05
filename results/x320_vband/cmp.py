import json, os, ast, numpy as np, pandas as pd
SC={"M4r":os.environ.get("CAL_WORKSPACE", "<workspace>") + "/agents/runs/x317-pingpong/scratch/scored/M4r",
    "M4rb":os.environ.get("CAL_WORKSPACE", "<workspace>") + "/agents/runs/x317-pingpong/scratch/scored/M4rb",
    "V05":"/tmp/claude-1000/s/631384370508/scratchpad/vband/scored/V05",
    "V3":"/tmp/claude-1000/s/631384370508/scratchpad/vband/scored/V3"}
MK=os.environ.get("CAL_WORKSPACE", "<workspace>") + "/agents/runs/x07-baseflow-scorecard/scratch/masks44/b080_t090"
gs=sorted(os.listdir(SC["V05"]))
rows=[]
for arm,root in SC.items():
    for g in gs:
        info=json.load(open(f"{SC['M4r']}/{g}/info.json")); qa=info["qa_flag"]; qa=ast.literal_eval(qa) if isinstance(qa,str) else qa
        sv=pd.read_csv(f"{root}/{g}/score_valid.csv").set_index("cat_id"); sc=pd.read_csv(f"{root}/{g}/score_calib.csv").set_index("cat_id")
        sd=f"{root}/{g}/series_valid"; h=json.load(open(f"{sd}/series.json")); mh=json.load(open(f"{MK}/{g}/baseflow_mask.json"))
        n=h["n_steps"]; cats=h["catchments"]
        x=np.fromfile(f"{sd}/series.f32",np.float32).reshape(len(cats),2,n).astype(float)
        m=np.fromfile(f"{MK}/{g}/baseflow_mask.u8",np.uint8).reshape(len(mh["catchments"]),mh["n_steps"])[:,h["k0"]:h["k1"]+1]
        mi={c:i for i,c in enumerate(mh["catchments"])}
        for i,c in enumerate(cats):
            if qa.get(c,False): continue
            q,s=x[i]; mk=m[mi[c]]; ok=np.isfinite(q)&(mk!=255); ev=ok&(mk==0); T=q[ok].sum()
            e=np.flatnonzero(np.diff(np.r_[0,ev.astype(np.int8),0])); segs=[(a,b) for a,b in zip(e[::2],e[1::2]) if b-a>=12]
            big=np.nan
            if len(segs)>=8:
                vq=np.array([q[a:b].sum() for a,b in segs]); vs=np.array([s[a:b].sum() for a,b in segs]); t=vq>=np.quantile(vq,0.75)
                big=vs[t].sum()/vq[t].sum()
            rows.append(dict(arm=arm,gage=g,cat_id=c,nmae=sv.loc[c,"nmae"],kge=sv.loc[c,"kge"],log_nse=sv.loc[c,"log_nse"],
                 vol_calib=sc.loc[c,"vol_ratio"]-1,d_tot=(s[ok].sum()-T)/T,d_ev=(s[ev].sum()-q[ev].sum())/T,big=big,
                 nmae_ev=np.abs(s-q)[ev].mean()/q[ok].mean()))
d=pd.DataFrame(rows)
print(d.groupby("arm")[["nmae","kge","log_nse","vol_calib","d_tot","d_ev","big","nmae_ev"]].median().round(3).to_string())
ref=d[d.arm=="M4r"].set_index(["gage","cat_id"])
rng=np.random.default_rng(0)
for arm in ["M4rb","V05","V3"]:
    a=d[d.arm==arm].set_index(["gage","cat_id"])
    out=[]
    for col in ["nmae","kge","log_nse","d_ev","big"]:
        diff=(a[col]-ref[col].reindex(a.index)).dropna()
        bm=diff.groupby(level=0).median()
        boots=[np.median(rng.choice(bm.values,len(bm))) for _ in range(2000)]
        out.append(f"{col} {np.median(bm):+.3f} [{np.quantile(boots,.05):+.3f},{np.quantile(boots,.95):+.3f}]")
    print(arm,"vs M4r:"," | ".join(out))
