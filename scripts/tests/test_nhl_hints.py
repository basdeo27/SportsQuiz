import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('hints', Path(__file__).resolve().parents[1] / 'add_nhl_hints.py')
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)


class HintTests(unittest.TestCase):
    def test_saved_clues(self):
        hints = json.loads(h.OUTPUT.read_text())
        sources = json.loads(h.SOURCES.read_text())
        used = set()
        for path in [h.FACES / 'nhl.json', h.FACES / '2026/nhl.json']:
            for player in json.loads(path.read_text()):
                key = player['id']
                if key in hints:
                    self.assertEqual(set(hints[key]), {'EASY', 'MEDIUM', 'HARD'})
                    self.assertEqual(player['name'], sources[key]['name'])
                    h.validate(player, [group[0] for group in hints[key].values()], set())
        for entry in hints.values():
            for clue, in entry.values():
                self.assertNotIn(h.normalize(clue), used)
                used.add(h.normalize(clue))

    def test_interruption_and_resume(self):
        with TemporaryDirectory() as temp, patch.object(h, 'OUTPUT', Path(temp)/'out.json'), \
             patch.object(h, 'SOURCES', Path(temp)/'sources.json'), patch.object(h.sys, 'argv', ['test']):
            line = '4968|First clue|Second clue|Third clue|https://example.org'
            with patch.object(h.sys, 'stdin', io.StringIO(line + '\ninvalid')), self.assertRaises(ValueError):
                h.main()
            with patch.object(h.sys, 'stdin', io.StringIO(line.replace('First', 'Changed'))):
                h.main()
            self.assertEqual(json.loads(h.OUTPUT.read_text())['4968']['EASY'], ['First clue'])

    def test_only_returned_search_sources_are_accepted(self):
        url = 'https://example.org/article'
        data = {key: dict(text=key, source=url) for key in ['EASY', 'MEDIUM', 'HARD']}
        content = [SimpleNamespace(type='text', text='<clues>'+json.dumps(data)+'</clues>')]
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: SimpleNamespace(content=content)))
        player = dict(name='Example', team='Team')
        with self.assertRaises(ValueError):
            h.generate(client, player, [])
        content.append(SimpleNamespace(type='web_search_tool_result', content=[SimpleNamespace(url=url)]))
        self.assertEqual(h.generate(client, player, [])[0], list(data))
