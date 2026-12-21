"""Fail if anything outside the Day 2 paths differs from the backup."""
import subprocess
import sys

ALLOWED_DIRS = ("day2/", "contracts/")
ALLOWED_FILES = {
    ".github/workflows/day-2.yml",      # Day 2 CI
    "tests/test_day2_editorial_release.py",  # old Day 2 test
    "scripts/check_scope.py",           # this guard
}

def git(*args):
    return subprocess.run(("git", *args), check=True, capture_output=True, text=True).stdout.split("\0")

def main():
    base = sys.argv[1] if len(sys.argv) > 1 else "origin/HEAD"
    changed = git("diff", "--name-only", "--no-renames", "-z", base)
    changed += git("ls-files", "--others", "--exclude-standard", "-z")
    bad = sorted({p for p in changed if p and not p.startswith(ALLOWED_DIRS) and p not in ALLOWED_FILES})
    if bad:
        print("FAIL: out of scope:", *bad, sep="\n  ")
        return 1
    print("PASS: all changes are inside Day 2 scope")
    return 0

if __name__ == "__main__":
    sys.exit(main())
