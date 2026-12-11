import unittest
from unittest.mock import patch

from app import app


class AppRoutesTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_health(self):
        response = self.client.get("/api/v1/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"]["api_version"], "v1")

    @patch("app.save_oc.query_all_oc", return_value=[{"name": "Mira"}])
    def test_legacy_oc_query_keeps_existing_frontend_contract(self, query_all_oc):
        response = self.client.post("/oc/query_all", json={"user_id": "user123"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["oc_list"], [{"name": "Mira"}])
        query_all_oc.assert_called_once_with("user123")

    def test_episode_rejects_path_segments(self):
        response = self.client.post("/api/v1/episodes", json={
            "user_id": "user123",
            "saga_id": "../outside",
            "episode_title": "Title",
            "oc_names": ["Mira"],
            "outline": "Outline",
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn("path separators", response.get_json()["error"])

    def test_director_options(self):
        response = self.client.get("/api/v1/director/options")

        self.assertEqual(response.status_code, 200)
        keys = [item["key"] for item in response.get_json()["data"]["actions"]]
        self.assertEqual(keys, ["rewrite_story", "new_branch"])

    def test_oc_image_upload_requires_file(self):
        response = self.client.post("/oc/upload_image", data={
            "user_id": "user123",
            "oc_name": "Mira",
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn("Missing image file", response.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
