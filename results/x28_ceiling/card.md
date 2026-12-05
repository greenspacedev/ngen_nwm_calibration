# X2.8 ceiling card (T2, B-dev)

Held-out WY2020-21 nMAE vs the T2 target, split per catchment: structure (oracle C1o on its own years), transfer (ceiling C1 minus oracle), search (M4 minus ceiling). Medians per class; shares are of the summed gaps. QA-passing catchments only. 1 - KGE split in `card.csv`.

| class | catchments | nmae catchments | basins | nmae total (M4) | nmae structure | nmae transfer | nmae search | nmae structure share | nmae transfer share | nmae search share | nmae calib window: M4 / ceiling | log NSE M4 / ceiling / oracle | params at C1 bounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 858 | 858 | 24 | 0.543 | 0.458 | 0.077 | 0.019 | 0.682 | 0.250 | 0.067 | 0.471 / 0.433 | 0.17 / 0.29 / 0.52 | 0.105 |
| arid (rain-fed) | 149 | 149 | 5 | 0.998 | 0.632 | 0.196 | 0.037 | 0.558 | 0.312 | 0.130 | 0.874 / 0.809 | -0.74 / -0.19 / 0.31 | 0.122 |
| arid (snowmelt) | 72 | 72 | 2 | 1.070 | 0.808 | 0.207 | 0.017 | 0.662 | 0.306 | 0.032 | 0.773 / 0.678 | -2.24 / -1.51 / -0.04 | 0.077 |
| arid-like | 56 | 56 | 1 | 0.501 | 0.317 | 0.139 | -0.009 | 0.604 | 0.270 | 0.127 | 0.314 / 0.265 | -1.54 / -1.40 / 0.09 | 0.056 |
| mixed snow/rain | 74 | 74 | 3 | 0.332 | 0.280 | 0.045 | 0.014 | 0.800 | 0.211 | -0.011 | 0.313 / 0.306 | 0.46 / 0.53 / 0.69 | 0.106 |
| rain | 288 | 288 | 8 | 0.517 | 0.494 | 0.040 | 0.020 | 0.839 | 0.147 | 0.013 | 0.446 / 0.427 | 0.39 / 0.44 / 0.53 | 0.105 |
| snow | 219 | 219 | 5 | 0.418 | 0.283 | 0.065 | 0.016 | 0.676 | 0.261 | 0.063 | 0.354 / 0.297 | 0.49 / 0.56 / 0.77 | 0.118 |

Search gap below -0.02 (M4 beats the ceiling held-out; ceiling overfits WY2018-19) in 21% of catchments.
