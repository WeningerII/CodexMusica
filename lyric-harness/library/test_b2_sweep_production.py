"""Register B2 integration with the existing verify-shard discovery."""
from pathlib import Path
import subprocess
import unittest


class B2SweepProductionProof(unittest.TestCase):
    def test_real_save_boundary_and_native_connector(self):
        root = Path(__file__).resolve().parents[2]
        subprocess.run(
            ["node", "--test", "--test-concurrency=1", "mcp/test_sweep_pass.mjs"],
            cwd=root, check=True, timeout=360)
