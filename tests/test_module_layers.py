"""Keep the backend free of import cycles and the package lists complete."""
import ast
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT/'sources'
sys.path[:0] = [str(ROOT), str(SOURCES)]
import components
import ui_build


def imports():
    modules = {path.stem:path for path in SOURCES.glob('*.py')}
    graph = {}
    for name, path in modules.items():
        found = set()
        # Imports inside functions count too. They hid the previous cycle.
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Import):
                found.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add(node.module)
        graph[name] = (found & modules.keys()) - {name}
    return graph


class ModuleLayerTests(unittest.TestCase):
    def test_backend_modules_have_no_import_cycle(self):
        remaining = imports()
        while ready := [name for name, needs in remaining.items() if not needs & remaining.keys()]:
            for name in ready:
                del remaining[name]
        self.assertEqual({name:sorted(needs & remaining.keys()) for name, needs in remaining.items()}, {})

    def test_core_never_imports_another_manager_module(self):
        lower = {name for name in imports()['manager_core'] if name.startswith('manager')}
        self.assertEqual(lower, set())

    def test_only_entry_points_import_manager(self):
        users = {name for name, needs in imports().items() if 'manager' in needs}
        self.assertEqual(users, set(), 'Import the manager_* module that owns the function instead.')

    def test_every_manager_module_is_packaged_and_installed(self):
        packaged = json.loads((ROOT/'canonical_pyz_paths.json').read_text(encoding='utf-8'))
        expected = {path.name for path in SOURCES.glob('manager*.py')}
        self.assertLessEqual(expected, packaged.keys())
        self.assertLessEqual(expected, set(components.SHARED_BACKEND))
        self.assertLessEqual(set(components.SHARED_BACKEND), packaged.keys())

    def test_backend_inventory_has_unique_destinations_and_complete_sources(self):
        packaged = json.loads((ROOT/'canonical_pyz_paths.json').read_text(encoding='utf-8'))
        modules = {path.name for path in SOURCES.glob('*.py')}
        self.assertEqual(modules, {name for name in packaged.values() if name.endswith('.py') and '/' not in name})
        self.assertEqual(len(packaged), len(set(packaged.values())))
        self.assertEqual(len(components.SHARED_BACKEND), len(set(components.SHARED_BACKEND)))
        for name in components.SHARED_BACKEND:
            self.assertEqual(packaged[name], name)

    def test_extracted_helpers_are_self_contained_in_the_installed_backend(self):
        graph = imports()
        shared = {Path(path).stem for path in components.SHARED_BACKEND}
        for path in components.BACKEND_HELPERS:
            self.assertLessEqual(graph[Path(path).stem],shared,path)
        self.assertFalse(graph['wake_bt_scan_helper'])

    def test_page_sources_are_all_included(self):
        page = ui_build.assemble()
        self.assertTrue(page.startswith('<!doctype html>') or page.lower().startswith('<!doctype html>'))
        self.assertNotIn(' include scripts/', page)
        self.assertEqual(page.count('</html>'), 1)


if __name__ == '__main__':
    unittest.main()
