import ast
import importlib
import sys
import types
import unittest
from pathlib import Path

from API.utils.ProcessManager import _descendants_leaf_first
from API.utils.TextUtils import ascii_fold


ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_IMPORTS = {
    "flask", "werkzeug", "psutil", "sv_ttk", "unidecode", "pystray", "PIL",
    "m3u8", "objectrest", "curses",
}


def _production_python_files():
    # Only the project's own sources count. Anything under a dot-directory
    # (.git, .gitea, .venv, ...) or an installed-packages tree belongs to
    # tooling: a contributor who makes a venv inside the checkout gets
    # pytest -> pygments, whose optional `from PIL import` would otherwise
    # fail this test for a dependency the app never touches.
    excluded = {"ExtraTools", "tests", "venv", "env", "site-packages", "__pycache__"}
    for path in ROOT.rglob("*.py"):
        parts = path.relative_to(ROOT).parts[:-1]
        if excluded.intersection(parts) or any(p.startswith(".") for p in parts):
            continue
        yield path


class DependencyReplacementTests(unittest.TestCase):
    def test_production_sources_have_no_removed_package_imports(self):
        findings = []
        for path in _production_python_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".", 1)[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module.split(".", 1)[0]]
                for name in names:
                    if name in FORBIDDEN_IMPORTS:
                        findings.append(f"{path.relative_to(ROOT)}:{node.lineno}: {name}")
        self.assertEqual(findings, [])

    def test_production_requirement_files_declare_no_packages(self):
        for relative in ("requirements.txt", "requirements/pre_deps.txt", "requirements/runtime.txt"):
            declarations = [
                line for line in (ROOT / relative).read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.lstrip().startswith("#")
            ]
            self.assertEqual(declarations, [], f"{relative} still declares {declarations}")

    def test_ascii_fold_preserves_matching_contract_for_common_titles(self):
        self.assertEqual(ascii_fold("Pokémon"), "Pokemon")
        self.assertEqual(ascii_fold("Æon Flux"), "AEon Flux")
        self.assertEqual(ascii_fold("Straße"), "Strasse")
        self.assertEqual(ascii_fold("Łódź"), "Lodz")
        self.assertEqual(ascii_fold("œuvre"), "oeuvre")
        self.assertEqual(ascii_fold("Cowboy—Bebop…"), "Cowboy-Bebop...")
        self.assertEqual(ascii_fold("Москва"), "Moskva")
        self.assertEqual(ascii_fold("Αθήνα"), "Athina")
        encoded_japanese = "zzunicode65e5zzzunicode672czzzunicode8a9ez"
        self.assertEqual(ascii_fold("日本語"), encoded_japanese)
        self.assertNotEqual(ascii_fold("日本語"), ascii_fold("中文"))
        self.assertNotEqual(ascii_fold("日本語"), ascii_fold(encoded_japanese))
        self.assertNotEqual(ascii_fold("日").lower(), ascii_fold("ZZUNICODE65E5Z").lower())
        self.assertNotEqual(ascii_fold("が"), ascii_fold("か"))
        self.assertNotEqual(ascii_fold("ば"), ascii_fold("ぱ"))

    def test_show_name_mapper_modes_keep_non_latin_titles_distinct(self):
        fake_config = types.ModuleType("config")
        fake_config.show_name_mapping = {}
        fake_config.show_name_mapping_2 = {}
        fake_config.show_name_mapping_3 = {}
        previous_config = sys.modules.get("config")
        sys.modules["config"] = fake_config
        try:
            module = importlib.import_module("ToonamiTools.utils.ShowNameMapper")
            mapper = module.ShowNameMapper()
            for mode in ("standard", "matching", "fuzzy"):
                self.assertTrue(mapper.clean("日本語", mode=mode))
                self.assertNotEqual(
                    mapper.clean("日本語", mode=mode),
                    mapper.clean("中文", mode=mode),
                )
            self.assertNotEqual(
                mapper.clean("が", mode="matching"),
                mapper.clean("か", mode="matching"),
            )
        finally:
            if previous_config is None:
                sys.modules.pop("config", None)
            else:
                sys.modules["config"] = previous_config

    def test_descendant_order_is_deepest_first_and_excludes_root(self):
        parent_map = {
            10: 1,
            11: 10,
            12: 10,
            13: 11,
            14: 13,
            99: 1,
        }
        self.assertEqual(_descendants_leaf_first(10, parent_map), [14, 13, 11, 12])


if __name__ == "__main__":
    unittest.main()
