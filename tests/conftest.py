import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "token-diet")
BENCH = os.path.join(SKILL, "scripts", "bench")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")

sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "bench-independent"))
