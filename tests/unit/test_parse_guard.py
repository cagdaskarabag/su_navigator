"""Nothing reaches Splunk's parser or a search job before the pre-parse guard has expanded the macros itself
(D-083, D-091): Splunk runs subsearches, including those that macros bring in, while it parses."""

import unittest

from splunk_ucm.errors import StorageError, ValidationError
from splunk_ucm.platform.search import ParseResult
from splunk_ucm.spl.analysis import subsearch_side_effects
from splunk_ucm.spl.expand import (MAX_DEPTH, MacroCatalog, MacroDefinition, check, command_name, expand,
                                   split_macro_args, substitute)
from splunk_ucm.spl.parser import GuardRefused, guard, merge_refused, parse
from splunk_ucm.spl.policy import classify


def macros(*defs):
    out = []
    for d in defs:
        name, definition = d[0], d[1]
        args = d[2] if len(d) > 2 else ()
        extra = d[3] if len(d) > 3 else {}
        out.append(MacroDefinition(name, definition, tuple(args), **extra))
    return MacroCatalog(out)


class CountingClient:
    def __init__(self, catalog=None, fail=None):
        self.sent = []
        self.catalog = catalog if catalog is not None else MacroCatalog()
        self.fail = fail
        self.catalog_reads = 0

    def macro_catalog(self):
        self.catalog_reads += 1
        if self.fail:
            raise self.fail
        return self.catalog

    def parse(self, q, app=""):
        self.sent.append(q)
        return ParseResult(True, ["search"], [], "", "", {})


class NoMacroListClient:
    def __init__(self):
        self.sent = []

    def parse(self, q, app=""):
        self.sent.append(q)
        return ParseResult(True, ["search"], [], "", "", {})


class SubsearchSideEffectsTest(unittest.TestCase):
    def test_found_inside_a_subsearch(self):
        for spl, expected in (
            ("| makeresults | append [ | makeresults | outputlookup x.csv ]", ["outputlookup"]),
            ("index=a [search index=b | collect index=c | fields x]", ["collect"]),
            ("| makeresults | append [ search index=a | append [ | makeresults | delete ] ]", ["delete"]),
            ("index=a [ | makeresults\n| outputcsv f ]", ["outputcsv"]),
            ("index=a `m` [ | makeresults | `x` ``` [ ``` | sendemail to=a ]", ["sendemail"]),
            ("| makeresults | append [ ```a`b``` | makeresults | outputlookup x.csv ]", ["outputlookup"]),
        ):
            self.assertEqual(subsearch_side_effects(spl), expected, spl)

    def test_not_found_outside_a_subsearch_or_in_text(self):
        for spl in ("| makeresults | outputlookup x.csv", 'index=a "[ | outputlookup x ]"',
                    "index=a [ | inputlookup x ] | outputlookup y", "", "index=a | stats count"):
            self.assertEqual(subsearch_side_effects(spl), [], spl)


class ExpandTest(unittest.TestCase):
    def test_arguments_split_outside_quotes_and_parentheses(self):
        self.assertEqual(split_macro_args('a, "b,c", f(1,2) , d'), ["a", '"b,c"', "f(1,2)", "d"])
        self.assertEqual(split_macro_args("  "), [])

    def test_positional_and_named_arguments(self):
        d = MacroDefinition("m(2)", "eval $field$=$value$", ("field", "value"))
        self.assertEqual(substitute(d, ["x", "1"]), "eval x=1")
        self.assertEqual(substitute(d, ["value=1", "field=x"]), "eval x=1")

    def test_nested_macros_expand_recursively(self):
        cat = macros(("outer", "index=a [ `middle` ]"), ("middle", "| makeresults | `inner(x.csv)`"),
                     ("inner(1)", "outputlookup $f$", ("f",)))
        result = expand("`outer`", cat)
        self.assertEqual(len(result.variants), 1)
        self.assertIn("outputlookup x.csv", result.variants[0])
        self.assertEqual(result.expanded, ["outer", "middle", "inner(1)"])

    def test_every_definition_of_a_name_is_expanded(self):
        cat = macros(("m", "index=a"), ("m", "| makeresults | outputlookup b.csv", (), {"app": "other"}))
        result = expand("| makeresults | append [ `m` ]", cat)
        self.assertEqual(len(result.variants), 2)

    def test_macro_names_match_without_case(self):
        result = expand("`SUN_W`", macros(("sun_w", "| outputlookup x")))
        self.assertIn("outputlookup", result.variants[0])

    def test_unresolved_macro_is_left_for_the_parser(self):
        result = expand("index=a `nope(1)`", MacroCatalog())
        self.assertEqual(result.unresolved, ["nope(1)"])
        self.assertEqual(result.opaque, [])

    def test_comments_are_not_macros(self):
        result = expand("index=a ``` `m` is a comment ```", macros(("m", "| outputlookup x")))
        self.assertEqual(result.expanded, [])

    def test_self_reference_and_depth_are_opaque(self):
        self.assertTrue(expand("`a`", macros(("a", "x `a`"))).opaque)
        chain = macros(*[("m%d" % i, "`m%d`" % (i + 1)) for i in range(MAX_DEPTH + 2)])
        self.assertTrue(expand("`m0`", chain).opaque)

    def test_computed_macro_is_opaque(self):
        result = expand("`e`", macros(("e", '"| outputlookup " + "x"', (), {"iseval": True})))
        self.assertTrue(any("iseval" in o for o in result.opaque))

    def test_computed_string_literal_expands_to_its_text(self):
        cat = macros(("comment(1)", '""', ("text",), {"iseval": True}))
        result = expand('index=a `comment("note")` | stats count', cat)
        self.assertEqual(result.opaque, [])
        self.assertEqual(result.expanded, ["comment(1)"])
        self.assertEqual(result.variants[0].split(), ["index=a", "|", "stats", "count"])

    def test_catalog_from_splunkd_entries(self):
        cat = MacroCatalog.from_entries([
            {"name": "m(1)", "content": {"definition": "eval $a$=1", "args": "a", "iseval": "0"},
             "acl": {"app": "search", "sharing": "global"}},
            {"name": "e", "content": {"definition": "x", "iseval": "1"}, "acl": {}},
            {"content": {}}])
        self.assertEqual(len(cat), 2)
        self.assertEqual(cat.candidates("M(1)")[0].args, ("a",))
        self.assertTrue(cat.candidates("e")[0].iseval)


class CommandNameTest(unittest.TestCase):
    def test_quotes_backslashes_and_case_are_removed(self):
        for raw in (" outputlookup x", "OUTPUTLOOKUP x", '"outputlookup" x', 'out"put"lookup x', "\toutput\\lookup",
                    "\n  OutPutLookup x"):
            self.assertEqual(command_name(raw), "outputlookup", raw)


class GuardTest(unittest.TestCase):
    def refused(self, spl, cat=None, safe=()):
        return check(spl, cat or MacroCatalog(), safe).refused

    def test_macro_inside_a_subsearch_that_writes(self):
        cat = macros(("sun_w", "| makeresults | outputlookup sun_guard_a.csv"))
        self.assertEqual(self.refused("| makeresults | append [ `sun_w` ]", cat), ["outputlookup"])

    def test_macro_with_arguments_supplies_the_command(self):
        cat = macros(("wrap(1)", "[ | makeresults | $cmd$ x.csv ]", ("cmd",)))
        self.assertEqual(self.refused("index=a `wrap(outputlookup)`", cat), ["outputlookup"])
        self.assertEqual(self.refused("index=a `wrap(cmd=collect)`", cat), ["collect"])

    def test_command_split_across_two_macros(self):
        cat = macros(("a", "| output"), ("b", "lookup x.csv"))
        self.assertEqual(expand("| makeresults `a``b`", cat).variants[0].count("output"), 1)
        cat = macros(("a", "| makeresults | outputlook"), ("b", "up x.csv"))
        spl = "index=a [ `a`" + "`b` ]"
        variant = expand(spl, cat).variants[0].replace(" ", "")
        self.assertIn("outputlook", variant)

    def test_computed_string_literal_that_writes_is_refused(self):
        cat = macros(("w", '"| makeresults | outputlookup sun_guard_b.csv"', (), {"iseval": True}))
        self.assertEqual(self.refused("| makeresults | append [ `w` ]", cat), ["outputlookup"])

    def test_obfuscated_names_are_refused(self):
        for spl in ("| makeresults | append [ | makeresults | OUTPUTLOOKUP x.csv ]",
                    "| makeresults | append [\n|\tmakeresults\n|\n  OutputLookup x.csv ]",
                    '| makeresults | append [ | makeresults | "outputlookup" x.csv ]',
                    '| makeresults | append [ | makeresults | out"put"lookup x.csv ]'):
            self.assertEqual(self.refused(spl), ["outputlookup"], spl)

    def test_writes_are_refused_anywhere(self):
        self.assertEqual(self.refused("| makeresults | outputlookup x.csv"), ["outputlookup"])
        self.assertEqual(self.refused("index=a | collect index=b"), ["collect"])
        self.assertEqual(self.refused("index=a | fit LinearRegression y from x into m"), ["fit into"])
        self.assertEqual(self.refused('| makeresults | map search="| makeresults | outputlookup x.csv"'),
                         ["outputlookup"])

    def test_macro_in_a_map_string(self):
        cat = macros(("w", "outputlookup x.csv"))
        self.assertEqual(self.refused('index=a | map search="| makeresults | `w`"', cat), ["outputlookup"])

    def test_subsearch_commands_off_the_read_only_list(self):
        self.assertEqual(self.refused("index=a [ | rest /services/server/info | fields host ]"), ["rest"])
        self.assertEqual(self.refused("index=a [ | savedsearch other ]"), ["savedsearch"])
        self.assertEqual(self.refused("index=a [ | makeresults | mycommand ]"), ["mycommand"])
        self.assertEqual(self.refused("index=a [ | makeresults | mycommand ]", safe=["mycommand"]), [])

    def test_names_splunk_does_not_know_are_not_commands(self):
        spl = "index=a [ | makeresults | eval x=if(match(y, prod| production ), 1, 0) ]"
        self.assertEqual(check(spl, MacroCatalog(), exists=lambda n: n != "production").refused, [])
        self.assertEqual(check(spl, MacroCatalog()).refused, ["production"])
        writes = "index=a [ | makeresults | outputlookup x.csv ]"
        self.assertEqual(check(writes, MacroCatalog(), exists=lambda n: False).refused, ["outputlookup"])
        self.assertEqual(check("index=a [ | savedsearch s ]", MacroCatalog(), exists=lambda n: False).refused,
                         ["savedsearch"])

    def test_parse_asks_splunk_about_unknown_subsearch_names(self):
        class Client(CountingClient):
            def parse(self, q, app=""):
                self.sent.append(q)
                if q == "| makeresults | production":
                    return ParseResult(False, [], [{"type": "FATAL", "text": "Unknown search command 'production'."}])
                return ParseResult(True, ["search"], [], "", "", {})
        client = Client()
        parse(client, "index=a [ | makeresults | production ]", app="sunavigator")
        self.assertEqual(client.sent[0], "| makeresults | production")
        self.assertEqual(client.sent[-1], "index=a [ | makeresults | production ]")

    def test_read_only_subsearches_and_subpipelines_pass(self):
        for spl in ("index=a [ | inputlookup x.csv | fields user ]",
                    "index=a [ search index=b | stats count by user | fields user ]",
                    "index=a [ index=b user=x | fields user ]",
                    "index=a | appendpipe [ | map search=\"search index=b id=$id$\" | fields - x ]",
                    "index=a | foreach * [ eval <<FIELD>>=lower(<<FIELD>>) ]",
                    "index=a | eval x=\"[ | outputlookup y ]\"",
                    "index=a | mycommand x"):
            self.assertEqual(self.refused(spl), [], spl)

    def test_write_inside_appendpipe_is_still_refused(self):
        self.assertEqual(self.refused("index=a | appendpipe [ | outputlookup x.csv ]"), ["outputlookup"])

    def test_quoted_macro_text_that_breaks_out(self):
        cat = macros(("q", '" | outputlookup x.csv | eval y="'))
        self.assertEqual(self.refused('index=a | eval s="`q`"', cat), ["outputlookup"])

    def test_a_write_in_another_apps_definition_of_the_name(self):
        cat = macros(("m", "index=a"), ("m", "| makeresults | outputlookup b.csv", (), {"app": "other"}))
        self.assertEqual(self.refused("| makeresults | append [ `m` ]", cat), ["outputlookup"])


class ParseGuardTest(unittest.TestCase):
    def test_guarded_search_is_not_sent(self):
        client = CountingClient()
        with self.assertRaises(ValidationError) as ctx:
            parse(client, "| makeresults | append [ | makeresults | outputlookup x.csv ]", app="sunavigator")
        self.assertEqual(client.sent, [])
        self.assertIn("outputlookup", ctx.exception.message)
        self.assertEqual(ctx.exception.details["commands"], ["outputlookup"])
        self.assertEqual(ctx.exception.details["code"], "pre_parse_guard")

    def test_top_level_side_effect_is_not_sent_either(self):
        client = CountingClient()
        with self.assertRaises(GuardRefused):
            parse(client, "| makeresults | outputlookup x.csv", app="sunavigator")
        self.assertEqual(client.sent, [])

    def test_macro_that_writes_is_not_sent(self):
        client = CountingClient(macros(("sun_w", "| makeresults | outputlookup x.csv")))
        with self.assertRaises(GuardRefused) as ctx:
            parse(client, "| makeresults | append [ `sun_w` ]", app="sunavigator")
        self.assertEqual(client.sent, [])
        self.assertIn("outputlookup x.csv", ctx.exception.details["expanded"][0])

    def test_read_only_search_with_macros_is_sent(self):
        client = CountingClient(macros(("sec", "index=wineventlog sourcetype=WinEventLog")))
        result = parse(client, "`sec` EventCode=4625 | stats count by user")
        self.assertTrue(result.ok)
        self.assertEqual(client.sent, ["`sec` EventCode=4625 | stats count by user"])
        self.assertEqual(client.catalog_reads, 1)

    def test_no_macros_means_no_catalog_read(self):
        client = CountingClient()
        parse(client, "index=a | stats count")
        self.assertEqual(client.catalog_reads, 0)

    def test_unreadable_macros_fail_closed(self):
        for client in (CountingClient(fail=StorageError("splunkd returned HTTP 500", 500)), NoMacroListClient()):
            with self.assertRaises(GuardRefused) as ctx:
                parse(client, "`m` | stats count")
            self.assertEqual(client.sent, [])
            self.assertIn("definitions", ctx.exception.message)

    def test_computed_macro_fails_closed(self):
        client = CountingClient(macros(("e", 'if(1=1, "index=a", "")', (), {"iseval": True})))
        with self.assertRaises(GuardRefused) as ctx:
            parse(client, "`e` | stats count")
        self.assertIn("iseval", ctx.exception.message)
        self.assertEqual(client.sent, [])

    def test_comment_macro_as_splunk_ships_it_is_sent(self):
        shipped = {"iseval": True}
        client = CountingClient(macros(("comment(1)", '""', ("text",), dict(shipped, app="search")),
                                       ("comment(1)", '""', ("text",), dict(shipped, app="sunavigator"))))
        spl = 'index=a `comment("note")` | stats count'
        self.assertTrue(parse(client, spl, app="sunavigator").ok)
        self.assertEqual(client.sent, [spl])

    def test_guard_returns_the_expansion_facts(self):
        client = CountingClient(macros(("sec", "index=a")))
        facts = guard(client, "`sec` `nope` | stats count")
        self.assertEqual((facts["macros_expanded"], facts["macros_unresolved"]), (["sec"], ["nope"]))


class PolicyWithExpansionTest(unittest.TestCase):
    def test_expanded_texts_are_classified(self):
        result = classify("| makeresults | append [ `sun_w` ]", None,
                          expanded_texts=["| makeresults | append [ | makeresults | outputlookup x.csv ]"])
        self.assertEqual(result.side_effects, ["outputlookup"])

    def test_merge_refused_sorts_writes_from_review(self):
        doc = {"side_effects": [], "review_commands": ["map"]}
        merge_refused(doc, ["outputlookup", "rest", "mycommand", "fit into"])
        self.assertEqual(doc["side_effects"], ["outputlookup", "fit into"])
        self.assertEqual(doc["indirect_commands"], ["rest"])
        self.assertEqual(doc["unknown_commands"], ["mycommand"])
        self.assertEqual(doc["review_commands"], ["map", "rest", "mycommand"])


class CallersTest(unittest.TestCase):
    def test_validation_never_parses_a_macro_that_writes(self):
        import dataclasses
        from splunk_ucm.audit import AuditService
        from splunk_ucm.validation.service import ValidationService
        from unit.test_selection_validation import FakeParser, discovered
        store = discovered()
        parser = FakeParser()
        parser.macros = [MacroDefinition("sun_w", "| makeresults | outputlookup x.csv")]
        svc = ValidationService(store, AuditService(store), parser)
        load = svc._load
        svc._load = lambda cid: dataclasses.replace(load(cid), spl="| makeresults | append [ `sun_w` ]")
        uc_id = "fenre:UC-9.1.1"
        doc = svc.parse_only(uc_id, "alice")
        self.assertEqual(parser.parse_calls, [])
        self.assertFalse(doc["parse_ok"])
        self.assertEqual(doc["side_effects"], ["outputlookup"])
        self.assertEqual(doc["guard"]["refused"], ["outputlookup"])
        with self.assertRaises(ValidationError):
            svc.preview(uc_id, "alice")
        self.assertEqual(parser.preview_calls, [])

    def test_control_test_runner_does_not_run_a_refused_search(self):
        from splunk_ucm.deployment.controltest import NotRunnable, splunk_runner

        class Search(CountingClient):
            def __init__(self, catalog):
                super().__init__(catalog)
                self.previews = []

            def preview(self, *a, **k):
                self.previews.append(a)
                raise AssertionError("must not run")

        search = Search(macros(("sun_w", "| makeresults | outputlookup x.csv")))
        runner = splunk_runner(object(), search, "sunavigator")
        with self.assertRaises(NotRunnable):
            runner.run_search("index=t | append [ `sun_w` ]", "m", "-1h", "now")
        self.assertEqual(search.previews, [])


if __name__ == "__main__":
    unittest.main()
