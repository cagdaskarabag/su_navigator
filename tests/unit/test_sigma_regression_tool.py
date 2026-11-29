import importlib.util
import os
import unittest

import helpers  # noqa: F401  (sets sys.path)

spec = importlib.util.spec_from_file_location("sigma_regression", os.path.join(helpers.ROOT, "tools", "sigma_regression.py"))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class SigmaRegressionToolTest(unittest.TestCase):
    """D-089: the tool sends Windows samples as the stock add-ons index them and picks the search by channel."""

    SYSMON = 'sourcetype="XmlWinEventLog" source="XmlWinEventLog:Microsoft-Windows-Sysmon/Operational" EventCode=1 x'
    SEC = 'sourcetype="XmlWinEventLog" source="XmlWinEventLog:Security" EventCode=4688 x'

    def test_a_windows_sample_names_its_channel_as_source(self):
        flat, source = tool.flatten({"Event": {"System": {"EventID": 1, "Channel": "Microsoft-Windows-Sysmon/Operational",
                                                          "Provider": {"#attributes": {"Name": "Sysmon"}}},
                                               "EventData": {"Image": "C:\\x.exe"}}})
        self.assertEqual(source, "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational")
        self.assertEqual((flat["EventCode"], flat["Image"], flat["Provider_Name"]), (1, "C:\\x.exe", "Sysmon"))
        self.assertEqual(tool.flatten({"eventName": "x"}), ({"eventName": "x"}, ""))

    def test_the_search_is_picked_by_channel_and_names_the_sourcetype_to_send(self):
        candidates = [(self.SYSMON, None), (self.SEC, ["XmlWinEventLog"])]
        self.assertEqual(tool.pick(candidates, "XmlWinEventLog:Security"), self.SEC)
        self.assertEqual(tool.pick(candidates, "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational"), self.SYSMON)
        self.assertIsNone(tool.pick(candidates, "XmlWinEventLog:System"))
        self.assertEqual(tool.pick([('sourcetype="aws:cloudtrail" x', None)], ""), 'sourcetype="aws:cloudtrail" x')
        self.assertEqual(tool.stype_of(self.SEC), "XmlWinEventLog")
        self.assertEqual(tool.field_of(self.SEC, "source"), "XmlWinEventLog:Security")
        self.assertEqual(tool.field_of('Xsource="no" source="yes"', "source"), "yes")


if __name__ == "__main__":
    unittest.main()
