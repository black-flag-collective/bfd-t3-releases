import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('build_theme', Path(__file__).with_name('build-theme.py'))
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class PackTests(unittest.TestCase):
    def test_comments_and_layout_go_but_strings_stay_whole(self):
        packed = build.pack('/* note */\na > b {\n  content: "a  {b} /* c */" ;\n  color: red;\n}\n')
        self.assertEqual(packed, 'a>b{content: "a  {b} /* c */";color: red}')

    def test_placeholders_become_selectors(self):
        packed = build.pack('li:is(/*FACTORY*/){x:1}/*FACES*//*CLIENTS*/a:not(/*SOFT*/,/*ONLY*/,/*RUN*/,/*LIVE*/,/*SORTED*/,/*NEWS*/){y:2}')
        self.assertNotIn('/*', packed)
        self.assertIn('[data-thread-item*=":mcp:launch:"]', packed)
        self.assertIn('--bfd-who:var(--bfd-av-eli)', packed)
        self.assertIn('--bfd-client-icon:var(--mark-HSW)', packed)

    def test_every_person_and_client_has_a_rule(self):
        faces = build.faces()
        for person in build.PEOPLE:
            self.assertIn(f'--bfd-av-{person.lower()})', faces)
        # A name is matched with and without its accent.
        self.assertIn('Mat\\ED as', faces)
        clients = build.clients()
        for code, names in build.CLIENTS:
            self.assertIn(f'var(--mark-{code})', clients)
            self.assertIn(f'[aria-label*="{names[0]}" i]', clients)


class SubjectTests(unittest.TestCase):
    def test_a_thread_sits_under_the_first_subject_it_matches(self):
        rules = build.subjects()
        for title, _ in build.SUBJECTS:
            self.assertIn(f'--bfd-h:"{title}"', rules)
        first, second = rules.split('--bfd-h:"Healthspan Wealth"')
        self.assertNotIn(':not([aria-label*="Healthspan" i]', first)
        self.assertIn(':not([aria-label*="Healthspan" i],[aria-label*="longevity-strategist" i])', second)
        self.assertIn('--bfd-say:"Still going"', rules)
        # The shared test for a person's own row is written once, not once per subject.
        self.assertEqual(build.pack('ul{/*SUBJECTS*/}').count('--bfd-say:"Ready"'), 1)


class BuildTests(unittest.TestCase):
    def build(self, newsroom):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'design').mkdir()
            (root / 'themes').mkdir()
            (root / 'design/desk.css').write_text('/* desk */\na { color: red }\n')
            (root / 'design/newsroom.css').write_text(newsroom)
            (root / 'design/forecast-panel.css').write_text('c { d: e }\n')
            (root / 'design/images.json').write_text(json.dumps({'--bfd-wm': 'url("data:,x")'}))
            (root / 'themes/bfd-agora.json').write_text(json.dumps({'name': 'BFD', 'css': 'old'}))
            build.design, build.theme = root / 'design', root / 'themes/bfd-agora.json'
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                build.main()
            return json.loads(build.theme.read_text()), printed.getvalue()

    def test_theme_holds_pictures_desk_then_newsroom(self):
        theme, printed = self.build('  /* a note */\n  b {\n    x: y;\n  }\n')
        self.assertEqual(theme['name'], 'BFD')
        desk, newsroom = theme['css'].split('\n' + build.marker + '\n')
        self.assertEqual(desk, ':root{--bfd-wm:url("data:,x")}a{color: red}')
        self.assertEqual(newsroom, 'b{x: y;}\nc { d: e}\n')
        self.assertIn('of 50,000 characters', printed)

    def test_a_string_continued_across_lines_is_left_alone(self):
        theme, _ = self.build('b { content: "one \\\n  two" }\n')
        self.assertIn('"one \\\n  two"', theme['css'])


if __name__ == '__main__':
    unittest.main()
