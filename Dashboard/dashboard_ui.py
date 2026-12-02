"""Legacy Streamlit entry point for the shared banking dashboard."""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent / 'AI_Banking_Agent_1120.ver1' / 'Dashboard' / 'dashboard_ui.py'
MODULE = 'banking_dashboard_1120'

# Keep the original domain functions importable for standalone callers.
if MODULE not in sys.modules:
    spec = importlib.util.spec_from_file_location(MODULE, APP)
    workspace = importlib.util.module_from_spec(spec)
    sys.modules[MODULE] = workspace
    try:
        spec.loader.exec_module(workspace)
    except Exception:
        del sys.modules[MODULE]
        raise
else:
    workspace = sys.modules[MODULE]


def __getattr__(name):
    return getattr(workspace, name)


def main():
    workspace.main(start_classic=True, session_dir=HERE / '.sessions')


if __name__ == '__main__':
    main()
