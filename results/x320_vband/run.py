import sys
sys.path.insert(0, "/home/will/code/BYU Hydroinformatics/ngen_nwm_calibration/.claude/worktrees/methodology/scripts/experiments/X3.17")
import pingpong as p
for arm in ("V05", "V3"):
    p.ITERS[arm] = [500]; p.FREE[arm] = [None]; p.MASK[arm] = [None]
sys.exit(p.main())
