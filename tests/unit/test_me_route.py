import unittest

import helpers  # noqa: F401  (sets sys.path)
from unit.test_api_worker import call, make_ctx
from unit.test_discovery import loaded_catalog


class MeRouteTest(unittest.TestCase):
    def caps(self, granted):
        status, body = call(make_ctx(loaded_catalog(), granted), "GET", "me")
        self.assertEqual(status, 200, body)
        return body

    def test_a_reader_has_no_app_capability(self):
        body = self.caps([])
        self.assertEqual(body["capabilities"], {"ucm_manage_content": False, "ucm_run_discovery": False,
                                                "ucm_deploy": False, "ucm_admin": False})

    def test_each_capability_is_reported_on_its_own(self):
        for cap in ("ucm_manage_content", "ucm_run_discovery", "ucm_deploy", "ucm_admin"):
            body = self.caps([cap, "search", "unrelated"])
            self.assertEqual([c for c, v in body["capabilities"].items() if v], [cap])

    def test_the_answer_names_the_user_and_nothing_else(self):
        body = self.caps(["ucm_admin"])
        self.assertEqual(sorted(body), ["capabilities", "user"])
        self.assertTrue(body["user"])


if __name__ == "__main__":
    unittest.main()
