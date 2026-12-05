"""X3.17: how close a laptop rerun of t2m4 seed N is to the Mac's (best_params.csv), per basin.
    compare_mac.py <laptop best_params dir pattern with {gage}> <t2m4 runs dir> <seed> <gage>...
Prints: catchments, how many have every value identical, max |relative diff| in parameters, max |diff| in the
calibration objective (kge column), and the median objective on each machine."""
import sys
import numpy as np
import pandas as pd

pat, t2, seed, gages = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
print("gage,n_cat,n_identical,max_rel_param_diff,max_abs_obj_diff,median_obj_laptop,median_obj_mac")
for g in gages:
    a = pd.read_csv(pat.format(gage=g) + "/best_params.csv").set_index("cat_id")
    b = pd.read_csv(f"{t2}/t2m4-{g}/calibrate/seed{seed}/best_params.csv").set_index("cat_id").loc[a.index]
    cols = [c for c in a.columns if c.startswith("CFE.")]
    rel = (np.abs(a[cols] - b[cols]) / np.abs(b[cols]).clip(lower=1e-300)).to_numpy()
    same = ((a[cols + ["kge"]] == b[cols + ["kge"]]).all(axis=1)).sum()
    print(f"{g},{len(a)},{same},{np.nanmax(rel):.3g},{np.nanmax(np.abs(a.kge - b.kge)):.3g},{a.kge.median():.6f},{b.kge.median():.6f}")
