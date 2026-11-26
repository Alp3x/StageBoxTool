import subprocess
import sys


def test_stage_colour_is_stable_between_runs():
    code = "from stagebox.core.event import stage_color, default_event; print(stage_color(default_event(), 'Tent'))"
    runs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env={"PYTHONHASHSEED": str(seed), "PATH": ""}).stdout for seed in (1, 2, 3)}
    assert len(runs) == 1 and runs.pop().startswith("#")
