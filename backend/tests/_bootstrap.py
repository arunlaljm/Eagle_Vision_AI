from pathlib import Path
import sys


BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent

for project_root in (BACKEND_ROOT, REPO_ROOT):
    root_string = str(project_root)
    if root_string not in sys.path:
        sys.path.insert(0, root_string)
