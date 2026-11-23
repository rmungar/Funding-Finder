import json
import unittest
from unittest.mock import Mock, patch

from src.funding_finder.extraction.EU_API import EUAPIClient, SEARCH_URL
from src.funding_finder.extraction.eu_dlt import normalize_result


class EUAPIClientTests(unittest.TestCase):
    @patch("src.funding_finder.extraction.EU_API.time.sleep")
    def test_search_sends_read_only_query_and_paginates(self, _sleep):
        client = EUAPIClient(rate_per_sec=1000)
        first = Mock(
            status_code=200,
            url=SEARCH_URL,
            headers={},
            json=lambda: {
                "results": [{"reference": "a"}],
                "pageNumber": 1,
                "pageSize": 1,
                "totalResults": 2,
            },
        )
        second = Mock(
            status_code=200,
            url=SEARCH_URL,
            headers={},
            json=lambda: {
                "results": [{"reference": "b"}],
                "pageNumber": 2,
                "pageSize": 1,
                "totalResults": 2,
            },
        )
        client._session.post = Mock(side_effect=[first, second])

        results = list(client.search(
            query={"term": {"type": "0"}}, page_size=1
        ))

        self.assertEqual([row["reference"] for row in results], ["a", "b"])
        self.assertEqual(client._session.post.call_count, 2)
        call = client._session.post.call_args_list[0]
        self.assertEqual(call.args[0], SEARCH_URL)
        self.assertEqual(
            json.loads(call.kwargs["files"]["query"][1]),
            {"term": {"type": "0"}},
        )
        self.assertEqual(call.kwargs["params"]["pageNumber"], 1)

    def test_normalize_result_flattens_metadata_and_preserves_payload(self):
        row = normalize_result({
            "reference": "call-1",
            "metadata": {
                "title": ["Funding call"],
                "type": ["1"],
            },
        })

        self.assertEqual(row["reference"], "call-1")
        self.assertEqual(row["title"], "Funding call")
        self.assertEqual(row["type"], "1")
        self.assertEqual(json.loads(row["metadata_json"])["title"], ["Funding call"])

    def test_normalize_result_requires_stable_key(self):
        with self.assertRaises(ValueError):
            normalize_result({"metadata": {}})


if __name__ == "__main__":
    unittest.main()
