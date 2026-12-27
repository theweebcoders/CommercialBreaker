import bisect
import os
import re
import time
from pathlib import Path, PurePosixPath


def sanitize_path_component(component: str) -> str:
    """
    Sanitize a path component to be Windows-compatible.
    Replaces invalid characters with underscores.
    """
    # Windows invalid characters: < > : " / \ | ? *
    # Also remove control characters
    invalid_chars = r'[<>:"/\\|?*\x00-\x1f]'
    sanitized = re.sub(invalid_chars, '_', component)
    # Remove trailing dots and spaces (Windows doesn't allow these)
    sanitized = sanitized.rstrip('. ')
    return sanitized


def sanitize_path(path_str: str) -> str:
    """
    Sanitize an entire path by sanitizing each component.
    Preserves path separators.
    """
    # Split by forward slash (Unix-style paths in the fixture manifest)
    parts = path_str.split('/')
    sanitized_parts = [sanitize_path_component(part) for part in parts]
    return '/'.join(sanitized_parts)


def materialize_fixture_dirs(root: Path):
    """
    Materialize every entry in anime_fixture.txt below a caller-supplied path.

    Returns ``(anime_dir, bumps_dir, working_dir)``.
    """
    print(f"\n{'='*60}")
    print("FIXTURE IS RUNNING! Starting fixture setup...")
    start_time = time.time()

    root_path = Path(root)
    root_path.mkdir(parents=True, exist_ok=True)
    print(f"Created temp root: {root_path}")

    tree_file = Path(os.environ["CB_FIXTURE_TREE"]) if os.environ.get("CB_FIXTURE_TREE") else Path(__file__).parent / "fixtures" / "anime_fixture.txt"
    print(f"Reading tree file: {tree_file}")
    print(f"Tree file exists: {tree_file.exists()}")

    # --- load & clean -------------------------------------------------------
    rel_paths: list[str] = []
    print("Loading and cleaning paths...")
    for raw in tree_file.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw == ".":
            continue
        rel = raw[2:] if raw.startswith("./") else raw
        rel_paths.append(sanitize_path(rel))

    print(f"Loaded {len(rel_paths)} paths from anime_fixture.txt")

    # --- detect which of them are directories ------------------------------
    print("Detecting directories...")

    rel_paths_set = set(rel_paths)

    print("Optimized directory detection starting...")
    unique_sorted_rel_paths = sorted(rel_paths_set)
    dir_set: set[str] = set()
    num_paths = len(unique_sorted_rel_paths)

    fixture_start_time = start_time

    for i, p_candidate in enumerate(unique_sorted_rel_paths):
        if i % 5000 == 0 and i > 0:
            elapsed_detection = time.time() - fixture_start_time
            print(
                f"  Dir detection progress: {i}/{num_paths} "
                f"({i/num_paths*100:.1f}%) - {elapsed_detection:.1f}s elapsed"
            )

        p_prefix_to_check = p_candidate + "/"
        idx = bisect.bisect_left(
            unique_sorted_rel_paths,
            p_prefix_to_check,
            lo=i + 1,
        )

        if (
            idx < num_paths
            and unique_sorted_rel_paths[idx].startswith(p_prefix_to_check)
        ):
            dir_set.add(p_candidate)

    print("Optimized directory detection finished.")
    print(f"Found {len(dir_set)} directories")
    print(f"Will create {len(rel_paths_set) - len(dir_set)} files (based on unique paths)")

    # --- materialize --------------------------------------------------------
    print("Creating directories and files...")
    dirs_created = 0
    files_created = 0

    for i, rel in enumerate(rel_paths):
        if i % 1000 == 0 and i > 0:
            elapsed = time.time() - start_time
            print(
                f"  Progress: {i}/{len(rel_paths)} "
                f"({i/len(rel_paths)*100:.1f}%) - {elapsed:.1f}s elapsed"
            )

        target = root_path / PurePosixPath(rel)

        try:
            if rel in dir_set:
                if target.exists() and not target.is_dir():
                    print(f"WARNING: {target} exists as file, can't create directory!")
                    continue
                target.mkdir(parents=True, exist_ok=True)
                dirs_created += 1
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch(exist_ok=True)
                files_created += 1
        except Exception as exc:
            print(f"ERROR creating {target}: {exc}")
            print(f"  rel: {rel}")
            print(f"  in dir_set: {rel in dir_set}")
            print(f"  target exists: {target.exists()}")
            if target.exists():
                print(f"  is_file: {target.is_file()}")
                print(f"  is_dir: {target.is_dir()}")
            raise

    elapsed = time.time() - start_time
    print("\nFixture setup complete!")
    print(f"  Directories created: {dirs_created}")
    print(f"  Files created: {files_created}")
    print(f"  Total time: {elapsed:.2f} seconds")
    print(f"  Average: {len(rel_paths)/elapsed:.0f} items/second")

    working_dir = root_path / "working"
    if working_dir.is_file():
        print(f"WARNING: '{working_dir}' exists as a file. Removing it to create a directory.")
        working_dir.unlink()
    working_dir.mkdir(exist_ok=True)

    anime_dir = root_path / "Anime"
    bumps_dir = root_path / "Bumps"
    bumps_dir.mkdir(parents=True, exist_ok=True)

    print("Returning directories:")
    print(f"  anime_dir: {anime_dir}")
    print(f"  bumps_dir: {bumps_dir}")
    print(f"  working_dir: {working_dir}")
    print(f"{'='*60}")

    return anime_dir, bumps_dir, working_dir
