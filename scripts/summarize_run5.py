"""Run 5 summary: regionalization variants (runs/run5) vs run 3 ref at Susie Ck. Prints mean over seeds."""
import glob, re, pandas as pd, numpy as np
rows=[]
dirs=sorted(glob.glob("runs/run5/run5_*_10321590"))+sorted(glob.glob("runs/run3_mac/run3_ref_s*_10321590"))
for d in dirs:
    try: c=pd.read_csv(f"{d}/eval_run3.csv")
    except FileNotFoundError: continue
    g=pd.read_csv(f"{d}/eval_run3_group.csv"); b=pd.read_csv(f"{d}/eval_run3_basin.csv")
    name=d.split("/")[-1]; v=name.split("_")[1]; s=name.split("_")[2]
    if name.startswith("run3"): v="ref(run3)"
    if v=="ref" : continue
    cv=c[c.window=="validation"]; cc=c[c.window=="calibration"]; gv=g[g.window=="validation"]
    bv=b[(b.window=="validation")]
    q=lambda step,pair,col="kge": float(bv[(bv.step==step)&(bv.pair==pair)][col].iloc[0])
    rows.append(dict(v=v,s=s,cat_val=cv.flow_kge.median(),cat_w1819=cc.flow_kge.median(),pos=(cv.flow_kge>0).mean(),
        vol=cv.vol_ratio.median(),et=cv.et_ratio.median(),clus_d=gv.flow_kge_daily.median(),clus_vol=gv.vol_ratio.median(),
        bas_d_usgs=q("daily","sim_vs_usgs"),bas_m_usgs=q("monthly","sim_vs_usgs"),bas_vol_usgs=q("monthly","sim_vs_usgs","vol_ratio"),
        bas_m_nwm=q("monthly","sim_vs_nwm"),nwm_m_usgs=q("monthly","nwm_vs_usgs")))
df=pd.DataFrame(rows)
pd.set_option("display.width",250)
print(df.drop(columns="s").groupby("v").mean().round(2).T)
print(df.groupby("v")[["cat_val","bas_m_usgs"]].agg(["min","max"]).round(2))
