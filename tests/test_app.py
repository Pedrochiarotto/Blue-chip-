import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "bluechip123")
os.environ.setdefault("SECRET_KEY", "test-secret")

from fastapi.testclient import TestClient

import app


class BlueChipApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_db = app.DB_PATH
        cls.temp_dir = tempfile.TemporaryDirectory()
        app.DB_PATH = Path(cls.temp_dir.name) / "test.db"
        app.init_db()
        cls.client = TestClient(app.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        app.DB_PATH = cls.original_db
        cls.temp_dir.cleanup()

    def login(self):
        response = self.client.post("/api/login", data={"username": "admin", "password": "bluechip123"})
        self.assertEqual(response.status_code, 200)

    def test_public_endpoint_does_not_require_login(self):
        response = self.client.get("/api/public")
        self.assertEqual(response.status_code, 200)
        self.assertIn("hero_title", response.json()["content"])

    def test_logout_then_login_again(self):
        for base_url in ("http://testserver", "https://testserver"):
            with TestClient(app.app, base_url=base_url) as client:
                for _ in range(2):
                    response = client.post("/api/login", data={"username": "admin", "password": "bluechip123"})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(client.get("/api/admin/data").status_code, 200)
                    page = client.get("/admin")
                    self.assertIn('id="logout"', page.text)
                    self.assertEqual(page.headers["cache-control"], "no-store")
                    self.assertEqual(client.post("/api/logout").status_code, 200)
                    self.assertIsNone(client.cookies.get("session"))
                    self.assertEqual(client.get("/api/admin/data").status_code, 401)
                    self.assertIn('id="loginForm"', client.get("/admin").text)

    def test_native_logout_redirects_to_login_and_allows_reentry(self):
        with TestClient(app.app) as client:
            for _ in range(2):
                self.assertEqual(client.post("/api/login", data={"username": "admin", "password": "bluechip123"}).status_code, 200)
                self.assertIn('action="/admin/logout"', client.get("/admin").text)
                response = client.post("/admin/logout", follow_redirects=False)
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.headers["location"], "/admin/login")
                self.assertIsNone(client.cookies.get("session"))
                self.assertIn('id="loginForm"', client.get(response.headers["location"]).text)
                self.assertEqual(client.get("/admin", follow_redirects=False).status_code, 303)
                self.assertEqual(client.get("/api/admin/data").status_code, 401)

    def test_native_login_redirects_to_admin_with_session(self):
        with TestClient(app.app) as client:
            response = client.post("/admin/login", data={"username": "admin", "password": "bluechip123"}, follow_redirects=False)
            self.assertEqual(response.status_code, 303)
            self.assertEqual(response.headers["location"], "/admin")
            self.assertEqual(client.get("/admin", follow_redirects=False).status_code, 200)
            self.assertEqual(client.get("/api/admin/data").status_code, 200)
            invalid = client.post("/admin/login", data={"username": "admin", "password": "wrong"}, follow_redirects=False)
            self.assertEqual(invalid.headers["location"], "/admin/login?error=invalid")

    def test_expired_and_invalid_sessions_can_login_again(self):
        with patch.object(app.time, "time", return_value=1):
            expired = app.make_session("admin")
        for token in (expired, "invalid-session"):
            with TestClient(app.app) as client:
                client.cookies.set("session", token)
                self.assertEqual(client.get("/api/admin/data").status_code, 401)
                client.cookies.clear()
                response = client.post("/api/login", data={"username": "admin", "password": "bluechip123"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(client.get("/api/admin/data").status_code, 200)

    def test_session_secret_is_stable_without_environment_key(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(app.authenticated(app.make_session("admin")))

    def test_admin_requires_login(self):
        client = TestClient(app.app)
        self.assertEqual(client.get("/api/admin/data").status_code, 401)
        client.close()

    def test_login_content_and_card_crud(self):
        self.login()
        response = self.client.put("/api/admin/content", json={"content": {"today_title": "Evento de hoje"}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/public").json()["content"]["today_title"], "Evento de hoje")
        payload = {"carousel": "restaurant", "tag": "", "title": "Hambúrguer especial", "description": "Molho da casa", "image_url": "https://example.com/prato.jpg", "link_url": "https://example.com/cardapio", "position": 10, "active": True}
        created = self.client.post("/api/admin/cards", json=payload)
        self.assertEqual(created.status_code, 201)
        card_id = created.json()["id"]
        saved = next(card for card in self.client.get("/api/public").json()["cards"] if card["id"] == card_id)
        self.assertEqual(saved["link_url"], payload["link_url"])
        payload["title"] = "Hambúrguer especial atualizado"
        self.assertEqual(self.client.put(f"/api/admin/cards/{card_id}", json=payload).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/admin/cards/{card_id}").status_code, 204)

    def test_bar_content_and_card_crud(self):
        self.login()
        content = self.client.get("/api/public").json()["content"]
        for key in ("bar_title", "bar_heading", "bar_description"):
            self.assertIn(key, content)
        self.assertEqual(self.client.put("/api/admin/content", json={"content": {"bar_title": "Bar da casa"}}).status_code, 200)
        self.assertEqual(self.client.get("/api/public").json()["content"]["bar_title"], "Bar da casa")
        payload = {"carousel": "bar", "tag": "", "title": "Gin tônica", "description": "Com especiarias", "image_url": "https://example.com/drink.jpg", "link_url": "https://example.com/carta", "position": 0, "active": True}
        created = self.client.post("/api/admin/cards", json=payload)
        self.assertEqual(created.status_code, 201)
        card_id = created.json()["id"]
        saved = next(card for card in self.client.get("/api/public").json()["cards"] if card["id"] == card_id)
        self.assertEqual(saved["carousel"], "bar")
        self.assertEqual(saved["link_url"], payload["link_url"])
        payload["active"] = False
        self.assertEqual(self.client.put(f"/api/admin/cards/{card_id}", json=payload).status_code, 200)
        self.assertNotIn(card_id, [card["id"] for card in self.client.get("/api/public").json()["cards"]])
        self.assertEqual(self.client.delete(f"/api/admin/cards/{card_id}").status_code, 204)

    def test_rejects_unknown_carousel(self):
        self.login()
        response = self.client.post("/api/admin/cards", json={"carousel": "cozinha", "title": "Item"})
        self.assertEqual(response.status_code, 422)

    def test_legacy_sqlite_cards_table_accepts_bar(self):
        import sqlite3
        legacy_path = Path(self.temp_dir.name) / "legacy.db"
        with sqlite3.connect(legacy_path) as legacy:
            legacy.executescript("""
                CREATE TABLE cards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    carousel TEXT NOT NULL CHECK(carousel IN ('schedule','restaurant')),
                    tag TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                    image_url TEXT NOT NULL DEFAULT '', link_url TEXT NOT NULL DEFAULT '',
                    position INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1
                );
                INSERT INTO cards(carousel,title) VALUES('restaurant','Prato antigo');
            """)
        with patch.object(app, "DB_PATH", legacy_path):
            app.init_db()
            with app.db() as conn:
                conn.execute("INSERT INTO cards(carousel,title) VALUES('bar','Drink novo')")
                titles = [row["title"] for row in conn.execute("SELECT title FROM cards ORDER BY id")]
        self.assertEqual(titles, ["Prato antigo", "Drink novo"])

    def test_card_rejects_unsafe_link(self):
        self.login()
        payload = {"carousel": "restaurant", "title": "Prato", "link_url": "javascript:alert(1)"}
        response = self.client.post("/api/admin/cards", json=payload)
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
