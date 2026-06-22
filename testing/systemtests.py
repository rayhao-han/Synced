from unittest import TestCase
from app import create_app, db
from app.config import TestConfig
from app.models import User, Event, EventMember
from app.functionality import add_user, add_event
from threading import Thread
from werkzeug.serving import make_server
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from datetime import date, time

localhost = "http://localhost:5000"
WAIT = 8  # seconds for explicit waits


class SeleniumTests(TestCase):
    def setUp(self):
        self.test_app = create_app(TestConfig)
        self.app_context = self.test_app.app_context()
        self.app_context.push()

        self._server = make_server("127.0.0.1", 5000, self.test_app)
        self.server_thread = Thread(target=self._server.serve_forever, daemon=True)
        self.server_thread.start()

        options = Options()
        options.add_argument("--headless")
        self.driver = webdriver.Firefox(options=options)
        self.wait = WebDriverWait(self.driver, WAIT)
        self.driver.get(localhost)

    def tearDown(self):
        self._server.shutdown()
        self.driver.quit()
        db.drop_all()
        db.session.remove()
        self.app_context.pop()

    # ── helpers ──────────────────────────────────────────────────────────────

    def _login(self, username, password):
        self.driver.get(localhost + "/login")
        self.wait.until(EC.presence_of_element_located((By.ID, "username")))
        self.driver.find_element(By.ID, "username").send_keys(username)
        self.driver.find_element(By.ID, "password").send_keys(password)
        self.driver.find_element(By.ID, "signinBtn").click()
        self.wait.until(EC.url_contains("/home"))

    def _logout(self):
        self.driver.execute_script(
            """
            var f = document.createElement('form');
            f.method = 'POST';
            f.action = '/logout';
            var t = document.createElement('input');
            t.type = 'hidden';
            t.name = 'csrf_token';
            t.value = '';
            f.appendChild(t);
            document.body.appendChild(f);
            f.submit();
            """
        )
        self.wait.until(EC.url_contains("/login"))

    # ── tests ─────────────────────────────────────────────────────────────────

    def test_user_registration(self):
        """Registering a new account redirects to login; logging in reaches home."""
        register_button = self.wait.until(EC.element_to_be_clickable((By.ID, "registerBtn")))
        register_button.click()
        self.wait.until(EC.url_to_be(localhost + "/register"))

        fields_ids = ["firstName", "lastName", "email", "username", "password", "confirmPassword"]
        values     = ["Robert", "Lastname", "bob.last@gmail.com", "Baubles123", "password", "password"]
        for fid, val in zip(fields_ids, values):
            el = self.driver.find_element(By.ID, fid)
            el.clear()
            el.send_keys(val)

        self.driver.find_element(By.ID, "submit-btn").click()
        self.wait.until(EC.url_to_be(localhost + "/login"))
        self.assertEqual(self.driver.current_url, localhost + "/login",
                         "Should redirect to /login after registering")

        self.driver.find_element(By.ID, "username").send_keys("Baubles123")
        self.driver.find_element(By.ID, "password").send_keys("password")
        self.driver.find_element(By.ID, "signinBtn").click()
        self.wait.until(EC.url_to_be(localhost + "/home"))

        self.assertIsNotNone(User.query.filter_by(username="Baubles123").first(),
                             "User should be stored in DB")
        self.assertEqual(self.driver.current_url, localhost + "/home",
                         "Should reach /home after logging in")

    def test_day_event_creation(self):
        """Creating a specific-days event saves it to the DB with the right code."""
        add_user("AllAsAlice100", "alice.ann@student.uni.edu", "Alice", "Ann", "SuperSecurePassword123")
        self._login("AllAsAlice100", "SuperSecurePassword123")

        self.wait.until(EC.element_to_be_clickable((By.ID, "create-event-button"))).click()
        self.wait.until(EC.url_to_be(localhost + "/event"))

        self.driver.find_element(By.ID, "tab-days").click()

        field_ids = ["date-from", "date-to", "event-name", "event-location", "event-details"]
        values    = ["2026-05-01", "2026-05-31", "Study Group Meetup", "Room 1000", "Bring your chargers!!!"]
        for fid, val in zip(field_ids, values):
            el = self.driver.find_element(By.ID, fid)
            el.clear()
            el.send_keys(val)

        self.driver.find_element(By.ID, "next-btn").click()
        self.wait.until(EC.url_contains("/event/heatmap_days"))

        self.wait.until(lambda d: len(d.find_elements(By.CLASS_NAME, "in-range")) > 0)
        count = len(self.driver.find_elements(By.CLASS_NAME, "in-range"))
        self.assertEqual(count, 31, "Expected 31 selectable day buttons")
        for i in range(count):
            btns = self.driver.find_elements(By.CLASS_NAME, "in-range")
            self.driver.execute_script("arguments[0].click();", btns[i])

        self.driver.find_element(By.ID, "go-to-code").click()
        self.wait.until(EC.url_contains("code"))

        code = self.wait.until(
            EC.presence_of_element_located((By.CLASS_NAME, "share-code-large"))
        ).text
        self.assertIsNotNone(Event.query.filter_by(code=code).first(),
                             "Event should exist in DB with the displayed code")
        self.assertEqual(Event.query.count(), 1)

    def test_weekly_event_creation(self):
        """Creating a recurring-week event saves it to the DB."""
        add_user("AllAsAlice100", "alice.ann@student.uni.edu", "Alice", "Ann", "SuperSecurePassword123")
        self._login("AllAsAlice100", "SuperSecurePassword123")

        self.wait.until(EC.element_to_be_clickable((By.ID, "create-event-button"))).click()
        self.wait.until(EC.url_to_be(localhost + "/event"))

        self.driver.find_element(By.ID, "tab-week").click()

        for day in self.driver.find_elements(By.CLASS_NAME, "week-day-cell"):
            day.click()

        for fid, val in zip(["event-name", "event-location", "event-details"],
                             ["Weekly Meetup", "Bob's House", "Snacks included"]):
            el = self.driver.find_element(By.ID, fid)
            el.clear()
            el.send_keys(val)

        self.driver.find_element(By.ID, "next-btn").click()
        self.wait.until(EC.url_contains("/event/heatmap_times"))

        self.driver.find_element(By.ID, "go-to-code").click()
        self.wait.until(EC.url_contains("code"))
        self.assertIn("code", self.driver.current_url)

    def test_joining_event_via_code(self):
        """A user can join another user's event by entering the code."""
        alice_id = add_user("AllAsAlice100", "alice.ann@student.uni.edu", "Alice", "Ann", "SuperSecurePassword123")
        bob_id   = add_user("Baubles123", "bob.last@gmail.com", "Robert", "Lastname", "password")
        event_id = add_event(bob_id, "Bob's Martial Arts", "123 Flowers St.", "Learn from the best",
                             "days", (date(2026, 5, 1), date(2026, 5, 31)),
                             "0,1,2,3,4,5,6", (time(9), time(17)))
        code = Event.query.filter_by(id=event_id).first().code

        self._login("AllAsAlice100", "SuperSecurePassword123")

        nav_tabs = self.wait.until(lambda d: d.find_elements(By.CLASS_NAME, "nav-tab"))
        nav_tabs[2].click()

        code_input = self.wait.until(EC.presence_of_element_located((By.ID, "join-code-input")))
        code_input.send_keys(code)
        self.driver.find_element(By.ID, "join-event-button").click()
        self.wait.until(EC.url_contains("/heatmap"))

        self.wait.until(lambda d: len(d.find_elements(By.CLASS_NAME, "in-range")) > 0)
        count = len(self.driver.find_elements(By.CLASS_NAME, "in-range"))
        for i in range(count):
            btns = self.driver.find_elements(By.CLASS_NAME, "in-range")
            self.driver.execute_script("arguments[0].click();", btns[i])

        self.driver.find_element(By.ID, "go-to-home").click()
        self.wait.until(EC.url_to_be(localhost + "/home"))

        event_cards = self.driver.find_elements(By.CLASS_NAME, "event-card")
        self.assertEqual(len(event_cards), 1, "Should show the joined event on home page")

        self.assertTrue(EventMember.query.filter_by(event_id=event_id, user_id=alice_id).count() > 0,
                        "Alice should be a member of the event")
        self.assertEqual(EventMember.query.filter_by(event_id=event_id).count(), 2,
                         "Event should have 2 members (Bob + Alice)")

    def test_join_via_share_link(self):
        """Clicking a share link auto-joins the user and lands them on the heatmap."""
        alice_id = add_user("AllAsAlice100", "alice.ann@student.uni.edu", "Alice", "Ann", "SuperSecurePassword123")
        bob_id   = add_user("Baubles123", "bob.last@gmail.com", "Robert", "Lastname", "password")
        event_id = add_event(bob_id, "Bob's Book Club", "Library", "Weekly reads",
                             "days", (date(2026, 5, 1), date(2026, 5, 31)),
                             "0,1,2,3,4,5,6", (time(9), time(17)))
        code = Event.query.filter_by(id=event_id).first().code
        join_url = f"{localhost}/join/{code}"

        self._login("AllAsAlice100", "SuperSecurePassword123")
        self.driver.get(join_url)
        self.wait.until(EC.url_contains("/heatmap"))

        self.assertIn("/heatmap", self.driver.current_url,
                      "Share link should redirect to the event heatmap")
        self.assertTrue(EventMember.query.filter_by(event_id=event_id, user_id=alice_id).count() > 0,
                        "Alice should be auto-joined via the share link")

    def test_delete_and_leave_event(self):
        """Organiser can delete their event; member can leave without deleting it."""
        alice_id = add_user("AllAsAlice100", "alice.ann@student.uni.edu", "Alice", "Ann", "SuperSecurePassword123")
        bob_id   = add_user("Baubles123", "bob.last@gmail.com", "Robert", "Lastname", "password")
        bob_event_id   = add_event(bob_id,   "Bob's Martial Arts",    "123 Flowers St.", "Learn from the best",
                                   "days", (date(2026, 5, 1), date(2026, 5, 31)), "0,1,2,3,4,5,6", (time(9), time(17)))
        alice_event_id = add_event(alice_id, "Alice's Study Group",   "12 Perfect Ave.", "Learn WITH the best",
                                   "days", (date(2026, 5, 1), date(2026, 5, 31)), "0,1,2,3,4,5,6", (time(9), time(17)))
        db.session.add(EventMember(event_id=bob_event_id,   user_id=alice_id))
        db.session.add(EventMember(event_id=alice_event_id, user_id=bob_id))
        db.session.commit()

        self._login("AllAsAlice100", "SuperSecurePassword123")

        events = self.wait.until(lambda d: d.find_elements(By.CLASS_NAME, "event-card-link"))
        self.assertEqual(len(events), 2, "Alice should see 2 events")

        leave_buttons  = self.driver.find_elements(By.CLASS_NAME, "leave")
        delete_buttons = self.driver.find_elements(By.CLASS_NAME, "delete")
        self.assertEqual(len(leave_buttons), 1,  "Alice should have exactly 1 leave button")
        self.assertEqual(len(delete_buttons), 1, "Alice should have exactly 1 delete button")

        leave_buttons[0].click()
        self.wait.until(EC.url_to_be(localhost + "/home"))

        self.assertEqual(EventMember.query.filter_by(user_id=alice_id).count(), 1,
                         "Alice should be in 1 event after leaving")
        self.assertEqual(Event.query.filter_by(id=bob_event_id).count(), 1,
                         "Bob's event should still exist after Alice left")

        delete_buttons = self.driver.find_elements(By.CLASS_NAME, "delete")
        delete_buttons[0].click()
        self.wait.until(EC.url_to_be(localhost + "/home"))

        self.assertEqual(Event.query.filter_by(id=alice_event_id).count(), 0,
                         "Alice's event should be deleted")
