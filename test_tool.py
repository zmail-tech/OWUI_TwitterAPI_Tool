import json
import os
import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

Tools = runpy.run_path(str(Path(__file__).with_name("tool-x_twitterapi_search_tool.py")))["Tools"]


def page(**data):
    return Mock(status_code=200, json=lambda: data)


@patch.dict(os.environ, {"TWITTERAPI_API_KEY": "old"}, clear=True)
@patch("requests.get")
class ToolTests(unittest.TestCase):
    def test_provider_and_key_are_selected_together(self, get):
        tool = Tools()
        tool.valves.blipbird_api_key = "new"
        get.return_value = page(tweets=[])
        tool.search_tweets("demo")
        self.assertEqual(get.call_args.args[0], "https://api.twitterapi.io/twitter/tweet/advanced_search")
        self.assertEqual(get.call_args.kwargs["headers"]["X-API-Key"], "old")

        tool.valves.provider = "blipbird"
        get.side_effect = [
            page(tweets=[{"id": "1"}], has_next_page=True, next_cursor="next"),
            page(tweets=[{"id": "2"}]),
        ]
        result = json.loads(tool.search_tweets("demo", max_results=2))
        self.assertEqual(result["count"], 2)
        self.assertEqual(get.call_args.kwargs["params"]["cursor"], "next")
        for call in get.call_args_list[1:]:
            self.assertEqual(call.args[0], "https://api.blipbird.com/twitter/tweet/advanced_search")
            self.assertEqual(call.kwargs["headers"]["X-API-Key"], "new")
            self.assertFalse(call.kwargs["allow_redirects"])

    def test_missing_key_and_denied_request_do_not_switch_providers(self, get):
        tool = Tools()
        tool.valves.provider = "blipbird"
        self.assertFalse(json.loads(tool.get_user_info("demo"))["success"])
        get.assert_not_called()
        os.environ["BLIPBIRD_API_KEY"] = "new"
        get.return_value = Mock(status_code=402, json=lambda: {"message": "no credits"})
        self.assertFalse(json.loads(tool.get_user_info("demo"))["success"])
        get.assert_called_once()
        self.assertEqual(get.call_args.kwargs["headers"]["X-API-Key"], "new")

    def test_empty_timeline_uses_profile_on_same_host(self, get):
        tool = Tools()
        tool.valves.provider = "blipbird"
        tool.valves.blipbird_api_key = "new"
        get.side_effect = [page(data={"tweets": []}), page(status="success", data={"id": "1"})]
        result = json.loads(tool.get_user_tweets("@demo"))
        self.assertTrue(result["success"])
        self.assertEqual(result["count"], 0)
        self.assertEqual([c.args[0] for c in get.call_args_list], [
            "https://api.blipbird.com/twitter/user/last_tweets",
            "https://api.blipbird.com/twitter/user/info",
        ])
