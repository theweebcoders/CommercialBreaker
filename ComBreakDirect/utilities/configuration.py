"""Utilities for resolving ComBreakDirect runtime paths."""

from __future__ import annotations

import os
from pathlib import Path

import config


_DOCKER_ROOT = Path('/app/working/combreak_direct')
_LEGACY_ROOT = Path('/app/combreak_direct_data')


def in_docker() -> bool:
    # Only main.py takes --docker. The image sets the marker for every process.
    from API.utils.FlagManager import FlagManager

    return FlagManager.docker or os.environ.get('CBDIRECT_DOCKER') == '1'


def storage_exists(path: Path) -> bool:
    # Don't mistake an inaccessible mount for a fresh installation.
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _docker_root() -> Path:
    if storage_exists(_LEGACY_ROOT / 'channels.json'):
        if storage_exists(_DOCKER_ROOT / 'channels.json') and not _DOCKER_ROOT.samefile(_LEGACY_ROOT):
            raise RuntimeError(
                f'Found channels.json in both {_DOCKER_ROOT} and {_LEGACY_ROOT}. '
                'Back up both files and set CBDIRECT_STORAGE_PATH to the lineup to use.'
            )
        return _LEGACY_ROOT
    return _DOCKER_ROOT


def resolve_data_root() -> Path:
    root = os.environ.get('CBDIRECT_DATA_ROOT')
    if not root:
        root = getattr(config, 'CBDIRECT_DATA_ROOT', None)
        if in_docker():
            # A mounted config.py can supply a custom path. Its stock native
            # default next to config.py isn't an explicit choice of legacy data.
            if not root or Path(root) == Path(config.__file__).parent / 'combreak_direct_data':
                root = _docker_root()
        elif not root:
            root = Path(__file__).resolve().parents[1] / 'combreak_direct_data'
    path = Path(root)
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_commercial_folder() -> Path:
    if in_docker():
        folder = os.environ.get('COMMERCIAL_FOLDER', '/app/commercials')
    else:
        folder = os.environ.get('COMMERCIAL_FOLDER')
        if not folder:
            folder = getattr(config, 'COMMERCIAL_FOLDER', None)
        if not folder:
            folder = resolve_data_root() / 'commercials'
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_storage_path() -> Path:
    storage = os.environ.get('CBDIRECT_STORAGE_PATH')
    if not storage:
        storage = getattr(config, 'CBDIRECT_STORAGE_PATH', None)
        root = getattr(config, 'CBDIRECT_DATA_ROOT', None)
        # example-config.py derives this value at import time. Re-derive it
        # from the actual Docker root, but keep custom filenames verbatim.
        if in_docker() and root and storage and Path(storage) == Path(root) / 'channels.json':
            storage = None
    path = Path(storage) if storage else resolve_data_root() / 'channels.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
