"""Serve the same bundled assets from source directories and Python ZIP apps."""
import zipfile
from pathlib import Path

archive = getattr(__loader__, "archive", None)
ROOT = zipfile.Path(archive) if archive else Path(__file__).resolve().parent
