import unittest

import helpers  # noqa: F401  (sets sys.path)
from splunk_ucm.content.sigma import translate as T


def go(detection, mapping=None):
    return T.render(T.compile_rule({"detection": detection}), mapping)


def refusal(detection, rule_extra=None):
    rule = {"detection": detection}
    rule.update(rule_extra or {})
    with unittest.TestCase().assertRaises(T.Untranslatable) as ctx:
        T.compile_rule(rule)
    return ctx.exception.code


class ModifierTest(unittest.TestCase):
    def test_plain_equality_and_wildcards(self):
        self.assertEqual(go({"s": {"User": "SYSTEM"}, "condition": "s"}), ("search", 'User="SYSTEM"'))
        self.assertEqual(go({"s": {"Image": "C:\\Windows\\*"}, "condition": "s"})[1], 'Image="C:\\\\Windows\\*"')
        self.assertEqual(go({"s": {"Image": "*\\cmd.exe"}, "condition": "s"})[1], 'Image="*\\\\cmd.exe"')

    def test_contains_startswith_endswith_and_all(self):
        self.assertEqual(go({"s": {"a|contains": "x"}, "condition": "s"})[1], 'a="*x*"')
        self.assertEqual(go({"s": {"a|startswith": "x"}, "condition": "s"})[1], 'a="x*"')
        self.assertEqual(go({"s": {"a|endswith": "x"}, "condition": "s"})[1], 'a="*x"')
        self.assertEqual(go({"s": {"a|contains|all": ["x", "y"]}, "condition": "s"})[1], '(a="*x*" a="*y*")')
        self.assertEqual(go({"s": {"a|contains": ["x", "y"]}, "condition": "s"})[1], '(a IN ("*x*", "*y*"))')

    def test_a_literal_star_is_escaped_and_a_question_mark_forces_where_mode(self):
        mode, text = go({"s": {"a": "1\\*2"}, "condition": "s"})
        self.assertEqual((mode, text), ("search", 'a="1\\*2"'))
        mode, text = go({"s": {"a": "x?y"}, "condition": "s"})
        self.assertEqual(mode, "where")
        self.assertIn('(?is)^x.y$', text)

    def test_windash_expands_a_dash_that_starts_a_token_before_contains_wraps_it(self):
        mode, text = go({"s": {"CommandLine|windash|contains": " -enc"}, "condition": "s"})
        self.assertEqual(mode, "search")
        for variant in ('"* -enc*"', '"* /enc*"', '"* \u2013enc*"', '"* \u2014enc*"', '"* \u2015enc*"'):
            self.assertIn(variant, text)
        self.assertIn('"*/enc*"', go({"s": {"CommandLine|windash|contains": "-enc"}, "condition": "s"})[1])
        self.assertEqual(refusal({"s": {"a|windash": "-a -b -c -d"}, "condition": "s"}), "windash_too_wide")

    def test_regex_goes_to_where_with_case_flags(self):
        mode, text = go({"s": {"a|re": "x.+y"}, "condition": "s"})
        self.assertEqual((mode, text), ("where", "coalesce(match('a', \"x.+y\"),false())"))
        self.assertIn('(?i)x', go({"s": {"a|re|i": "x"}, "condition": "s"})[1])

    def test_cidr_comparison_exists_and_null(self):
        self.assertEqual(go({"s": {"ip|cidr": "10.0.0.0/8"}, "condition": "s"}), ("search", 'ip="10.0.0.0/8"'))
        self.assertEqual(go({"s": {"n|gte": 5}, "condition": "s"})[1], "n>=5")
        self.assertEqual(go({"s": {"n|lt": 5}, "condition": "s"})[1], "n<5")
        self.assertEqual(go({"s": {"n|exists": True}, "condition": "s"})[1], "n=*")
        self.assertEqual(go({"s": {"n|exists": False}, "condition": "s"})[1], "(NOT n=*)")
        self.assertEqual(go({"s": {"n": None}, "condition": "s"})[1], "(NOT n=*)")
        mode, text = go({"s": {"n": None, "m|re": "x"}, "condition": "s"})
        self.assertEqual(mode, "where")
        self.assertIn('isnull(\'n\')', text)

    def test_base64_and_base64offset_with_wide(self):
        mode, text = go({"s": {"a|base64": "foo"}, "condition": "s"})
        self.assertEqual((mode, text), ("where", "coalesce(match('a', \"^(?:Zm9v)$\"),false())"))
        text = go({"s": {"a|base64offset|contains": "IEX"}, "condition": "s"})[1]
        self.assertIn("SUVY", text)
        self.assertTrue(text.count("|") == 2)
        wide = go({"s": {"a|wide|base64": "A"}, "condition": "s"})[1]
        self.assertIn("QQA=", wide)

    def test_fieldref_and_field_mapping(self):
        mode, text = go({"s": {"a|fieldref": "b"}, "condition": "s"}, {"a": "A1", "b": "B1"})
        self.assertEqual((mode, text), ("where", "coalesce(lower('A1')==lower('B1'),false())"))
        self.assertEqual(go({"s": {"Image": "x"}, "condition": "s"}, {"Image": "NewProcessName"})[1],
                         'NewProcessName="x"')

    def test_keywords_search_the_event_text(self):
        self.assertEqual(go({"k": ["foo", "bar"], "condition": "k"})[1], '("*foo*" OR "*bar*")')


class ConditionTest(unittest.TestCase):
    DET = {"sel1": {"a": "1"}, "sel2": {"b": "2"}, "flt": {"c": "3"}}

    def cond(self, text):
        return go(dict(self.DET, condition=text))[1]

    def test_boolean_grammar_and_precedence(self):
        self.assertEqual(self.cond("sel1 and sel2"), '(a="1" b="2")')
        self.assertEqual(self.cond("sel1 or sel2"), '(a="1" OR b="2")')
        self.assertEqual(self.cond("sel1 and not flt"), '(a="1" NOT c="3")')
        self.assertEqual(self.cond("sel1 or sel2 and flt"), '(a="1" OR (b="2" c="3"))')
        self.assertEqual(self.cond("(sel1 or sel2) and flt"), '((a="1" OR b="2") c="3")')

    def test_quantifiers_and_patterns(self):
        self.assertEqual(self.cond("1 of sel*"), '(a="1" OR b="2")')
        self.assertEqual(self.cond("all of sel*"), '(a="1" b="2")')
        self.assertEqual(self.cond("1 of them and not flt"), '((a="1" OR b="2" OR c="3") NOT c="3")')
        self.assertEqual(self.cond("any of sel*"), '(a="1" OR b="2")')

    def test_a_list_of_conditions_is_an_or(self):
        text = go(dict(self.DET, condition=["sel1", "sel2"]))[1]
        self.assertEqual(text, '(a="1" OR b="2")')

    def test_list_of_maps_is_an_or_of_ands(self):
        text = go({"s": [{"a": "1", "b": "2"}, {"c": "3"}], "condition": "s"})[1]
        self.assertEqual(text, '((a="1" b="2") OR c="3")')

    def test_a_not_over_a_group_is_parenthesised(self):
        self.assertEqual(self.cond("not (sel1 or sel2)"), 'NOT (a="1" OR b="2")')


class RefusalTest(unittest.TestCase):
    def test_what_cannot_be_translated_faithfully_is_refused_with_a_code(self):
        base = {"s": {"a": "1"}, "condition": "s"}
        self.assertEqual(refusal(dict(base, timeframe="5m")), "timeframe")
        self.assertEqual(refusal({"s": {"a": "1"}, "condition": "s | count() > 3"}), "bad_condition")
        self.assertEqual(refusal(base, {"correlation": {"type": "event_count"}}), "unsupported_rule_type")
        self.assertEqual(refusal({"s": {"a|bogus": "1"}, "condition": "s"}), "unknown_modifier")
        self.assertEqual(refusal({"s": {"a|expand": "%x%"}, "condition": "s"}), "unknown_modifier")
        self.assertEqual(refusal({"s": {"a|re": "("}, "condition": "s"}), "bad_regex")
        self.assertEqual(refusal({"s": {"a|cidr": "not-a-network"}, "condition": "s"}), "bad_cidr")
        self.assertEqual(refusal({"s": {"a": "1"}, "condition": "missing"}), "unknown_selection")
        self.assertEqual(refusal({"s": {"a": "1"}, "condition": "1 of nothing*"}), "empty_quantifier")
        self.assertEqual(refusal({"s": {}, "condition": "s"}), "empty_selection")
        self.assertEqual(refusal({"s": {"a": "1"}}), "no_condition")
        self.assertEqual(refusal({"s": {"a|contains|startswith": "1"}, "condition": "s"}), "conflicting_modifiers")
        self.assertEqual(refusal({"s": {"a|gt": "x"}, "condition": "s"}), "bad_value")
        self.assertEqual(refusal({"s": {"a|wide": "x"}, "condition": "s"}), "unsupported_modifier")

    def test_field_names_that_cannot_be_written_safely_are_refused(self):
        for name in ('a" OR 1=1 OR b', "a b", "a|"[:-1] + ")", "x=y"):
            self.assertEqual(refusal({"s": {name: "1"}, "condition": "s"}), "bad_field", name)

    def test_values_cannot_break_out_of_the_string(self):
        text = go({"s": {"a": 'x" | delete | search "y'}, "condition": "s"})[1]
        self.assertEqual(text, 'a="x\\" | delete | search \\"y"')
        self.assertEqual(refusal({"s": {"a": "x\ny"}, "condition": "s"}), "control_characters")

    def test_size_limits(self):
        values = ["v%d" % i for i in range(T.MAX_LEAVES + 1)]
        self.assertEqual(refusal({"s": {"a": values}, "condition": "s"}), "too_large")
        long_values = ["x" * 2000 + str(i) for i in range(40)]
        with self.assertRaises(T.Untranslatable) as ctx:
            go({"s": {"a|contains": long_values}, "condition": "s"})
        self.assertEqual(ctx.exception.code, "too_long")

    def test_translation_is_deterministic(self):
        det = {"s": {"a|contains": ["x", "y"], "b|re": "z"}, "f": {"c": "1"}, "condition": "s and not f"}
        self.assertEqual(go(det), go(det))


if __name__ == "__main__":
    unittest.main()
