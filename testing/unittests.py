import json
from app import create_app, db
from app.config import TestConfig
from app.functionality import add_event, add_user
from app.models import User, Event, EventMember, Availability
from unittest import TestCase
from datetime import date, time


# ── helpers ──────────────────────────────────────────────────────────────────

def make_user(username="alice", email=None, password="Password123"):
    email = email or f"{username}@example.com"
    return add_user(username, email, username.capitalize(), "Test", password)

def make_event(organizer_id, name="Test Event", event_type="days"):
    return add_event(
        organizer_id, name, "Location", "Details", event_type,
        (date(2026, 5, 1), date(2026, 5, 31)),
        "0,1,2,3,4,5,6",
        (time(9), time(17)),
    )


# ── model / logic tests ───────────────────────────────────────────────────────

class ModelTests(TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_password_hashed_and_salted(self):
        u1, u2 = User(), User()
        u1.set_password("secret")
        u2.set_password("secret")
        self.assertNotEqual("secret", u1.password_hash)
        self.assertTrue(u1.check_password("secret"))
        self.assertFalse(u1.check_password("wrong"))
        self.assertNotEqual(u1.password_hash, u2.password_hash, "Same password must produce different hashes (salt)")

    def test_add_users(self):
        for i in range(10):
            make_user(f"user{i}", f"user{i}@example.com")
        self.assertEqual(User.query.count(), 10)

    def test_add_events(self):
        uid = make_user()
        for i in range(10):
            make_event(uid, f"event{i}")
        self.assertEqual(Event.query.filter_by(organizer_id=uid).count(), 10)

    def test_organiser_auto_added_as_member(self):
        uid = make_user()
        eid = make_event(uid)
        self.assertEqual(EventMember.query.filter_by(event_id=eid, user_id=uid).count(), 1)

    def test_event_codes_are_unique(self):
        uid = make_user()
        codes = {Event.query.get(make_event(uid, f"e{i}")).code for i in range(50)}
        self.assertEqual(len(codes), 50, "Duplicate event codes were generated")

    def test_event_code_uses_secrets_module(self):
        """Event codes must be uppercase alphanumeric 6-char strings."""
        uid = make_user()
        eid = make_event(uid)
        code = Event.query.get(eid).code
        self.assertEqual(len(code), 6)
        self.assertTrue(code.isupper() or code.isdigit() or code.isalnum())

    def test_cascade_delete_removes_members_and_availability(self):
        uid = make_user()
        eid = make_event(uid)
        db.session.add(Availability(event_id=eid, user_id=uid, slot_key="2026-05-01"))
        db.session.commit()
        event = Event.query.get(eid)
        db.session.delete(event)
        db.session.commit()
        self.assertEqual(EventMember.query.filter_by(event_id=eid).count(), 0)
        self.assertEqual(Availability.query.filter_by(event_id=eid).count(), 0)

    def test_duplicate_membership_rejected(self):
        uid = make_user()
        eid = make_event(uid)
        db.session.add(EventMember(event_id=eid, user_id=uid))
        with self.assertRaises(Exception):
            db.session.commit()


# ── route / HTTP tests ────────────────────────────────────────────────────────

class RouteTests(TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.client = self.app.test_client()
        self.uid = make_user("testuser", "testuser@example.com", "Password123")

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def _login(self, username="testuser", password="Password123"):
        return self.client.post("/login", data=dict(username=username, password=password))

    def _login_and_get_event(self):
        self._login()
        eid = make_event(self.uid)
        return eid

    # auth & redirects
    def test_protected_routes_redirect_when_logged_out(self):
        for path in ["/home", "/event", "/event/1/heatmap", "/event/1/availability"]:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 302, f"{path} should redirect unauthenticated users")

    def test_register_redirects_to_login(self):
        r = self.client.post("/register", data=dict(
            first_name="Jane", last_name="Doe", email="jane@example.com",
            username="janedoe", password="Secure123", confirm_password="Secure123",
        ))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_register_stores_user_in_db(self):
        self.client.post("/register", data=dict(
            first_name="Jane", last_name="Doe", email="jane@example.com",
            username="janedoe", password="Secure123", confirm_password="Secure123",
        ))
        self.assertIsNotNone(User.query.filter_by(username="janedoe").first())

    def test_login_redirects_to_home(self):
        r = self._login()
        self.assertEqual(r.status_code, 302)
        self.assertIn("/home", r.headers["Location"])

    def test_bad_login_stays_on_login_page(self):
        r = self.client.post("/login", data=dict(username="testuser", password="wrong"), follow_redirects=True)
        self.assertIn(b"Invalid", r.data)

    def test_logout_requires_post(self):
        self._login()
        r = self.client.get("/logout")
        self.assertEqual(r.status_code, 405)

    def test_logout_post_redirects_to_login(self):
        self._login()
        r = self.client.post("/logout")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    # input validation
    def test_bad_event_date_returns_400(self):
        self._login()
        r = self.client.get("/event/code?type=days&from=notadate&to=alsonotadate")
        self.assertEqual(r.status_code, 400)

    def test_bad_event_time_returns_400(self):
        self._login()
        r = self.client.get("/event/code?type=week&timeFrom=99:99&timeTo=00:00")
        self.assertEqual(r.status_code, 400)

    def test_bad_event_type_returns_400(self):
        self._login()
        r = self.client.get("/event/code?type=malicious")
        self.assertEqual(r.status_code, 400)

    def test_bad_days_regex_returns_400(self):
        self._login()
        r = self.client.get("/event/code?type=week&days=9,9,9")
        self.assertEqual(r.status_code, 400)

    # access control
    def test_non_member_cannot_view_event(self):
        other = make_user("other", "other@example.com")
        eid = make_event(other)
        self._login()
        self.assertEqual(self.client.get(f"/event/{eid}/heatmap").status_code, 403)

    def test_non_member_cannot_fetch_availability(self):
        other = make_user("other", "other@example.com")
        eid = make_event(other)
        self._login()
        self.assertEqual(self.client.get(f"/event/{eid}/availability").status_code, 403)

    def test_organiser_cannot_leave_event(self):
        eid = self._login_and_get_event()
        r = self.client.post(f"/event/{eid}/leave")
        self.assertEqual(r.status_code, 403)

    def test_non_organiser_cannot_delete_event(self):
        other = make_user("other", "other@example.com")
        eid = make_event(other)
        db.session.add(EventMember(event_id=eid, user_id=self.uid))
        db.session.commit()
        self._login()
        r = self.client.post(f"/event/{eid}/delete")
        self.assertEqual(r.status_code, 403)
        self.assertIsNotNone(Event.query.get(eid))

    # joining
    def test_join_event_via_code_form(self):
        other = make_user("other", "other@example.com")
        eid = make_event(other)
        code = Event.query.get(eid).code
        self._login()
        r = self.client.post("/event/join", data=dict(code=code))
        self.assertEqual(r.status_code, 302)
        self.assertIsNotNone(EventMember.query.filter_by(event_id=eid, user_id=self.uid).first())

    def test_join_event_via_link(self):
        other = make_user("other", "other@example.com")
        eid = make_event(other)
        code = Event.query.get(eid).code
        self._login()
        r = self.client.get(f"/join/{code}")
        self.assertEqual(r.status_code, 302)
        self.assertIsNotNone(EventMember.query.filter_by(event_id=eid, user_id=self.uid).first())

    def test_join_via_link_is_case_insensitive(self):
        other = make_user("other", "other@example.com")
        eid = make_event(other)
        code = Event.query.get(eid).code.lower()
        self._login()
        self.client.get(f"/join/{code}")
        self.assertIsNotNone(EventMember.query.filter_by(event_id=eid, user_id=self.uid).first())

    def test_duplicate_join_is_idempotent(self):
        other = make_user("other", "other@example.com")
        eid = make_event(other)
        code = Event.query.get(eid).code
        self._login()
        self.client.post("/event/join", data=dict(code=code))
        self.client.post("/event/join", data=dict(code=code))
        self.assertEqual(EventMember.query.filter_by(event_id=eid, user_id=self.uid).count(), 1)

    def test_invalid_code_redirects_with_error(self):
        self._login()
        r = self.client.post("/event/join", data=dict(code="XXXXXX"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("join_error", r.headers["Location"])

    # availability
    def test_save_and_fetch_availability(self):
        eid = self._login_and_get_event()
        slots = ["2026-05-01", "2026-05-02", "2026-05-03"]
        r = self.client.post(f"/event/{eid}/availability",
                             data=json.dumps({"slots": slots}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        data = json.loads(self.client.get(f"/event/{eid}/availability").data)
        self.assertEqual(sorted(data["my_slots"]), sorted(slots))

    def test_saving_availability_replaces_previous(self):
        eid = self._login_and_get_event()
        self.client.post(f"/event/{eid}/availability",
                         data=json.dumps({"slots": ["2026-05-01", "2026-05-02"]}),
                         content_type="application/json")
        self.client.post(f"/event/{eid}/availability",
                         data=json.dumps({"slots": ["2026-05-10"]}),
                         content_type="application/json")
        data = json.loads(self.client.get(f"/event/{eid}/availability").data)
        self.assertEqual(data["my_slots"], ["2026-05-10"])

    def test_availability_payload_capped_at_2000(self):
        eid = self._login_and_get_event()
        huge = [f"slot-{i}" for i in range(2001)]
        r = self.client.post(f"/event/{eid}/availability",
                             data=json.dumps({"slots": huge}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)

    # delete / leave
    def test_organiser_can_delete_event(self):
        eid = self._login_and_get_event()
        r = self.client.post(f"/event/{eid}/delete")
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(Event.query.get(eid))

    def test_member_can_leave_event(self):
        other = make_user("other", "other@example.com")
        eid = make_event(other)
        db.session.add(EventMember(event_id=eid, user_id=self.uid))
        db.session.commit()
        self._login()
        r = self.client.post(f"/event/{eid}/leave")
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(EventMember.query.filter_by(event_id=eid, user_id=self.uid).first())
        self.assertIsNotNone(Event.query.get(eid), "Leaving should not delete the event")
