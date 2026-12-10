import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException, Response
import app


class TournamentTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database = patch.object(app, "DB_PATH", Path(self.directory.name) / "test.db")
        self.database.start()
        app.init_db()
        self.auth = patch.object(app, "require_auth")
        self.auth.start()

    def tearDown(self):
        self.auth.stop()
        self.database.stop()
        self.directory.cleanup()

    def publish(self, revision, status="running", seconds=None):
        return app.update_tournament(app.TournamentInput(
            name="Torneio de teste", revision=revision, status=status,
            remaining_seconds=seconds, players=10, entries=20))

    def test_empty_is_not_a_live_tournament(self):
        self.assertEqual(app.get_tournament(Response())["status"], "idle")

    def test_ended_tournament_is_hidden_from_public_view(self):
        with app.db() as conn:
            conn.execute("INSERT INTO tournament(id,data) VALUES(1,?)", (app.json.dumps({
                "status": "ended", "revision": 3, "name": "Torneio encerrado",
                "small_blind": 100, "big_blind": 200, "ante": 200,
                "players": 0, "entries": 0,
            }),))
        public = app.get_tournament(Response())
        self.assertEqual(public["status"], "idle")
        self.assertNotIn("name", public)
        admin = app.read_tournament_snapshot()
        self.assertEqual(admin["status"], "ended")
        self.assertEqual(admin["name"], "Torneio encerrado")

    def test_pause_resume_and_metadata_preserve_clock(self):
        with patch.object(app.time, "time", return_value=1000):
            self.publish(0, seconds=120)
        with patch.object(app.time, "time", return_value=1030):
            data = self.publish(1)
            self.assertEqual(data["remaining_seconds"], 90)
        with patch.object(app.time, "time", return_value=1040):
            self.assertEqual(self.publish(2, "paused")["remaining_seconds"], 80)
        with patch.object(app.time, "time", return_value=2000):
            resumed = self.publish(3)
            self.assertEqual(resumed["ends_at"], 2080)
        with patch.object(app.time, "time", return_value=3000):
            self.assertEqual(app.get_tournament(Response())["remaining_seconds"], 0)

    def test_concurrent_update_does_not_overwrite(self):
        self.publish(0, seconds=60)
        with self.assertRaises(HTTPException) as caught:
            self.publish(0, seconds=600)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(app.get_tournament(Response())["revision"], 1)

    def test_invalid_player_count_is_rejected(self):
        with self.assertRaises(HTTPException):
            app.update_tournament(app.TournamentInput(name="Teste", players=20, entries=10))

    def test_update_requires_auth(self):
        self.auth.stop()
        with self.assertRaises(HTTPException) as caught:
            self.publish(0)
        self.assertEqual(caught.exception.status_code, 401)
        self.auth.start()

    def start_automatic(self, revision=0):
        return app.start_automatic_tournament(app.TournamentAutomationInput(
            revision=revision, name="Estrutura automática", level_duration_minutes=20,
            small_blind=100, big_blind=200, blind_growth_mode="multiplier", blind_growth_value=2,
            ante_percent=10, break_every_levels=2, break_duration_minutes=10,
            players=12, entries=12
        ))

    def test_automatic_structure_advances_blinds_and_interval(self):
        with patch.object(app.time, "time", return_value=1000):
            started = self.start_automatic()
            self.assertEqual((started["level"], started["small_blind"], started["big_blind"], started["ante"]), (1, 100, 200, 20))
        with patch.object(app.time, "time", return_value=2200):
            level_two = app.get_tournament(Response())
            self.assertEqual((level_two["status"], level_two["level"], level_two["small_blind"], level_two["big_blind"]), ("running", 2, 200, 400))
        with patch.object(app.time, "time", return_value=3400):
            on_break = app.get_tournament(Response())
            self.assertEqual((on_break["status"], on_break["level"], on_break["remaining_seconds"]), ("break", 2, 600))
        with patch.object(app.time, "time", return_value=4000):
            level_three = app.get_tournament(Response())
            self.assertEqual((level_three["status"], level_three["level"], level_three["big_blind"]), ("running", 3, 800))

    def test_automatic_pause_preserves_progress(self):
        with patch.object(app.time, "time", return_value=1000):
            self.start_automatic()
        with patch.object(app.time, "time", return_value=1300):
            paused = app.automatic_tournament_action(app.TournamentAutomationAction(revision=1, action="pause"))
            self.assertEqual((paused["status"], paused["remaining_seconds"]), ("paused", 900))
        with patch.object(app.time, "time", return_value=4000):
            still_paused = app.get_tournament(Response())
            self.assertEqual(still_paused["remaining_seconds"], 900)
            app.automatic_tournament_action(app.TournamentAutomationAction(revision=2, action="resume"))
        with patch.object(app.time, "time", return_value=4300):
            resumed = app.get_tournament(Response())
            self.assertEqual((resumed["status"], resumed["remaining_seconds"]), ("running", 600))

    def test_long_running_automatic_tournament_caps_blinds(self):
        data = {
            "status": "running",
            "automation": {
                "started_at": 1000,
                "elapsed_seconds": 0,
                "level_duration_seconds": 60,
                "small_blind": 100,
                "big_blind": 200,
                "blind_growth_mode": "multiplier",
                "blind_growth_value": 2,
                "ante_percent": 10,
                "break_every_levels": 0,
                "break_duration_seconds": 0,
            },
        }
        snapshot = app.tournament_snapshot(data, 1000 + 60 * 10000)
        self.assertEqual((snapshot["small_blind"], snapshot["big_blind"]), (1_000_000_000, 1_000_000_000))

    def test_manual_tournament_used_when_webpoker_has_none_open(self):
        self.publish(0)
        idle = {"status": "idle", "source": "webpoker", "revision": 0, "server_time": 0}
        with patch.object(app, "read_webpoker_snapshot", return_value=idle):
            snapshot = app.get_tournament(Response())
        self.assertEqual(snapshot["name"], "Torneio de teste")
        self.assertNotEqual(snapshot.get("source"), "webpoker")

    def test_open_webpoker_tournament_wins_over_manual(self):
        self.publish(0)
        live = {"status": "running", "source": "webpoker", "name": "Webpoker", "revision": 0, "server_time": 0}
        with patch.object(app, "read_webpoker_snapshot", return_value=live):
            self.assertEqual(app.get_tournament(Response())["source"], "webpoker")

    def test_webpoker_chooses_most_recent_open_tournament(self):
        responses = {
            "/torneios": {
                "data": [
                    {"id": 10, "name": "Torneio antigo", "status": "open", "opened_at": "2026-11-30T10:00:00-03:00"},
                    {"id": 20, "name": "Torneio mais recente", "status": "open", "opened_at": "2026-11-30T12:00:00-03:00"},
                ]
            },
            "/torneios/20/blinds": {
                "data": [
                    {"level": 1, "duration": 20, "small_blind": 100, "big_blind": 200, "ante": 0, "active": True, "is_break": False},
                    {"level": 2, "duration": 20, "small_blind": 200, "big_blind": 400, "ante": 50, "active": False, "is_break": False},
                ]
            },
            "/torneios/20/jogadores": {"data": [
                {"position": {"status": "seated"}},
                {"position": {"status": "eliminated"}},
            ], "meta": {"page_next": False}},
        }

        def fake_request(path, params=None):
            return responses[path]

        with patch.object(app, "WEBPOKER_API_KEY", "test-token"), patch.object(app, "webpoker_request", side_effect=fake_request):
            now = app.parse_webpoker_datetime("2026-11-30T12:05:00-03:00").timestamp()
            snapshot = app.webpoker_snapshot(now)

        self.assertEqual(snapshot["webpoker_id"], 20)
        self.assertEqual(snapshot["name"], "Torneio mais recente")
        self.assertEqual((snapshot["level"], snapshot["small_blind"], snapshot["big_blind"]), (1, 100, 200))
        self.assertEqual((snapshot["players"], snapshot["entries"]), (1, 2))

    def test_webpoker_extras_buy_in_stack_tables_and_prizes(self):
        responses = {
            "/torneios/7/itens": {"data": [
                {"id": 1, "name": "Buy-in", "final_value": "150.00", "chips": 20000, "show_blinds": True},
                {"id": 2, "name": "Add-on", "final_value": "50.00", "chips": 10000, "show_blinds": True},
                {"id": 3, "name": "Taxa staff", "final_value": "10.00", "chips": 0, "show_blinds": False},
            ]},
            "/torneios/7/mesas": {"data": [
                {"id": 1, "name": "Mesa 1", "quantities": {"seats_total": 9, "players_total": 7, "free_total": 2}},
            ]},
            "/torneios/7/premiacoes": {"data": [
                {"position": 2, "type": "money", "value": "600.00", "show_screen": True},
                {"position": 1, "type": "money", "value": "1000.00", "show_screen": True},
                {"position": 3, "type": "ticket", "value": None, "show_screen": True},
            ]},
        }
        players = [
            {"items": [{"id": 1, "quantity": 2}, {"id": 2, "quantity": 1}]},
            {"items": [{"id": 1, "quantity": 1}]},
        ]
        with patch.object(app, "webpoker_request", side_effect=lambda path, params=None: responses[path]):
            extras = app.webpoker_extras(7, players, 2)
        self.assertEqual(extras["buy_in"], 150.0)
        self.assertEqual(extras["average_stack"], 35000)
        self.assertEqual(extras["items"], [{"name": "Buy-in", "quantity": 3}, {"name": "Add-on", "quantity": 1}])
        self.assertEqual(extras["tables"], [{"name": "Mesa 1", "seats": 9, "occupied": 7, "free": 2}])
        self.assertEqual(extras["prizes"], [{"position": 1, "value": 1000.0}, {"position": 2, "value": 600.0}])

    def test_webpoker_extras_survive_missing_endpoints(self):
        def failing(path, params=None):
            raise RuntimeError("indisponível")
        with patch.object(app, "webpoker_request", side_effect=failing):
            extras = app.webpoker_extras(7, [], 0)
        self.assertEqual((extras["buy_in"], extras["average_stack"], extras["tables"], extras["prizes"]), (None, 0, [], []))
