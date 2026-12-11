import os
import shutil
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def node_available():
    return shutil.which("node") is not None


def temp_projects_dir():
    d = tempfile.mkdtemp(prefix="mha_test_")
    os.environ["MHA_PROJECTS"] = d
    from mha import store
    store.PROJECTS = d
    return d
