"""run_script.py - run one analysis script unchanged, with a quiet font fallback.

Some scripts ask matplotlib for Arial. When Arial is not installed (most Linux machines),
matplotlib already falls back to its bundled DejaVu Sans but logs a findfont warning for
every text element. This launcher prints one line instead and runs the script as-is, so
the script file itself stays unmodified. Tables are unaffected; figure bytes differ.

Usage: python src/reproduce/run_script.py <script.py> [script arguments...]
"""
import logging
import runpy
import sys

from matplotlib import font_manager

script, *args = sys.argv[1:]
if not any(f.name == "Arial" for f in font_manager.fontManager.ttflist):
    print("Arial is not installed: matplotlib uses DejaVu Sans for this script's figures.", flush=True)
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
sys.argv = [script, *args]
runpy.run_path(script, run_name="__main__")
