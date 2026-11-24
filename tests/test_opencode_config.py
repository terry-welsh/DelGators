import unittest

from delgators_app.common import Problem
from delgators_app.opencode_config import ensure_nesting, parse_config


class OpenCodeConfigTests(unittest.TestCase):
    def test_inserts_setting_without_rewriting_comments_or_string_values(self):
        for before in (
            b'{/*keep*/"username":"a,} // b",}',
            b'{"experimental":{/*keep*/"todo":true,},"username":"User"}',
            b'{"experimental":{/*empty*/}}',
        ):
            with self.subTest(before=before):
                after = ensure_nesting(before)
                data = parse_config(after)[2]
                self.assertEqual(data["experimental"]["subagent_depth"], 2)
                self.assertIn(b'/*', after)
                for key, value in parse_config(before)[2].items():
                    if key != "experimental":
                        self.assertEqual(data[key], value)
                self.assertEqual(ensure_nesting(after), after)

    def test_changes_only_the_experimental_depth_value(self):
        before = (b'{"agents":{"example":{"subagent_depth":1}},'
                  b'"experimental":{"todo":true,"subagent_depth":1}}')
        self.assertEqual(ensure_nesting(before),
                         before.replace(b'"todo":true,"subagent_depth":1',
                                        b'"todo":true,"subagent_depth":2'))

    def test_preserves_sufficient_depth_exactly(self):
        for depth in (2, 5):
            before = ('{"experimental": {"subagent_depth": %d}}' % depth).encode()
            self.assertEqual(ensure_nesting(before), before)

    def test_raises_zero_depth_to_enable_the_required_two_levels(self):
        before = b'{"experimental":{"subagent_depth":0}}'
        self.assertEqual(parse_config(ensure_nesting(before))[2]["experimental"]["subagent_depth"], 2)

    def test_preserves_higher_legacy_depth_in_the_current_setting(self):
        before = b'{"subagent_depth":4}'
        self.assertEqual(parse_config(ensure_nesting(before))[2]["experimental"]["subagent_depth"], 4)

    def test_refuses_ambiguous_or_invalid_config(self):
        for before in (
            b'{"experimental":{},"experimental":{}}',
            b'{"experimental": {"subagent_depth":1,"subagent_depth":3}}',
            b'{"experimental":[]}', b'{"experimental":null}', b'[]', b'{',
            b'{/* unclosed comment}', b'{"username":NaN}',
        ):
            with self.subTest(before=before), self.assertRaises(Problem):
                ensure_nesting(before)

    def test_refuses_invalid_depth_values(self):
        for value in ('true', 'null', '-1', '1.5', '"2"'):
            with self.subTest(value=value), self.assertRaises(Problem):
                ensure_nesting(('{"experimental":{"subagent_depth":' + value + '}}').encode())
