"""Run from the repository root. A nonzero exit means there are unresolved cases."""
import platform
import sys
import unittest
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Results(unittest.TextTestResult):
    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test)

    def __init__(self, *args):
        super().__init__(*args)
        self.passed = []


if __name__ == "__main__":
    print(datetime.now(timezone.utc).isoformat(), platform.system(), "Python", platform.python_version())
    for package in ("numpy", "pypdf", "reportlab"):
        print(package, version(package))
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2, resultclass=Results).run(suite)
    print(f"Executed {result.testsRun}, passed {len(result.passed)}, failed {len(result.failures)}, "
          f"errors {len(result.errors)}, skipped {len(result.skipped)}")
    sys.exit(0 if result.wasSuccessful() and result.testsRun else 1)
