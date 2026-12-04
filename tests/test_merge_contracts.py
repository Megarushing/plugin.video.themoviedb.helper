"""Contracts our mega changes depend on after merging upstream 6.20.x (provider split)."""
import ast
import re
import unittest
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
STRINGS = ROOT / 'resources/language/resource.language.en_gb/strings.po'
SETTINGS = ROOT / 'resources/settings.xml'
CONSTS = ROOT / 'resources/tmdbhelper/lib/addon/consts.py'
LISTS_STANDARD = ROOT / 'resources/tmdbhelper/lib/items/directories/sync/lists_standard.py'
LISTS_RANDOM = ROOT / 'resources/tmdbhelper/lib/items/directories/sync/lists_random.py'


def strings():
    return re.findall(r'msgctxt "#(\d+)"\nmsgid "(.*)"', STRINGS.read_text())


class StringIds(unittest.TestCase):
    def test_no_duplicate_string_ids(self):
        ids = [i for i, _ in strings()]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        self.assertEqual(dupes, [])

    def test_every_settings_label_exists(self):
        known = {i for i, _ in strings()}
        root = ElementTree.parse(SETTINGS).getroot()
        used = set()
        for el in root.iter():
            for attr in ('label', 'help'):
                v = el.get(attr, '')
                if v.isdigit() and 32000 <= int(v) < 33000:
                    used.add(v)
            if el.tag == 'heading' and (el.text or '').isdigit() and 32000 <= int(el.text) < 33000:
                used.add(el.text)
        self.assertEqual(sorted(used - known), [])

    def test_provider_region_setting_uses_its_own_strings(self):
        texts = dict(strings())
        setting = next(s for s in ElementTree.parse(SETTINGS).getroot().iter('setting') if s.get('id') == 'provider_region')
        self.assertEqual(texts[setting.get('label')], 'Provider region')
        self.assertTrue(texts[setting.get('help')].startswith('Two-letter country code'))
        self.assertEqual(setting.find('control/heading').text, setting.get('label'))


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse(CONSTS.read_text())
        cls.src = CONSTS.read_text()
        cls.noid = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                        and getattr(n.targets[0], 'id', '') == 'ROUTE_NOID')

    def test_sync_activity_route(self):
        route = ast.literal_eval(self.noid)['sync_activity']['route']
        self.assertEqual(route['module_name'], 'tmdbhelper.lib.items.directories.sync.lists_standard')
        self.assertEqual(route['import_attr'], 'ListActivity')
        classes = {n.name for n in ast.parse(LISTS_STANDARD.read_text()).body if isinstance(n, ast.ClassDef)}
        self.assertIn('ListActivity', classes)

    def test_trakt_activity_alias_for_the_skin(self):
        self.assertIn("'trakt_activity': ROUTE_NOID['sync_activity']", self.src)


class BecauseYouWatchedStablePick(unittest.TestCase):
    def test_uses_stable_daily_pick(self):
        src = LISTS_RANDOM.read_text()
        self.assertIn('rng = stable_random(self.paramstring)', src)
        self.assertIn('first = rng.choice(watched_items)', src)
        self.assertNotIn('random.randint', src)

    def test_falls_back_when_pick_has_no_recommendations(self):
        src = LISTS_RANDOM.read_text()
        # every recent title is tried until one has recommendations (empty row seen 2026-12-04)
        self.assertIn('for item in [first] + rest:', src)
        self.assertIn('if items:\n                break', src)
        # list_properties caches the first title's request url: it must be reset per retry
        self.assertIn("self.__dict__.pop('list_properties', None)", src)


if __name__ == '__main__':
    unittest.main()


class ProviderRegionEverywhere(unittest.TestCase):
    def test_no_watch_provider_lookup_uses_the_language_country(self):
        offenders = []
        for path in (ROOT / 'resources/tmdbhelper').rglob('*.py'):
            for n, line in enumerate(path.read_text().splitlines(), 1):
                if 'tmdb_api.iso_country' in line and ('get_watch_providers(' in line or 'ProviderArtwork' in path.name):
                    offenders.append(f'{path.relative_to(ROOT)}:{n}')
        self.assertEqual(offenders, [])
        art = (ROOT / 'resources/tmdbhelper/lib/script/method/image_functions.py').read_text()
        self.assertIn('self.iso_country = self.query_database.tmdb_api.iso_watch_region', art)


class UniqueIds(unittest.TestCase):
    def get_unique_ids(self, item):
        src = (ROOT / 'resources/tmdbhelper/lib/items/itemlist.py').read_text()
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'get_unique_ids')
        ns = {}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'itemlist', 'exec'), ns)
        return ns['get_unique_ids'](type('S', (), {'item': item})())

    def test_missing_imdb_id_is_not_set(self):
        self.assertEqual(self.get_unique_ids({'id': 5, 'imdb_id': None}), {'tmdb': 5})
        self.assertEqual(self.get_unique_ids({'id': 5, 'imdb_id': 'tt1'}), {'tmdb': 5, 'imdb': 'tt1'})
