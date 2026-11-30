"""A label or link to a deleted item shows a page, and the label's code can be given to a new item."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import Session, select


TEST_DATA = tempfile.TemporaryDirectory(prefix="pantrlytics-missing-test-")
os.environ["DATA_DIR"] = TEST_DATA.name
os.environ.pop("ANTHROPIC_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main  # noqa: E402

DELETED = "USERconfigurable-70baa475-aa88-4070-952d-fd38b5eddd18"


class MissingItemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(main.app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)
        TEST_DATA.cleanup()

    def _add(self, name, serial=None):
        with Session(main.engine) as session:
            serial = serial or main.next_serial(session)
            item = main.Item(serial_number=serial, name=name, quantity=1, barcode=serial)
            session.add(item)
            session.commit()
            session.refresh(item)
            return item.id, serial

    def _item_by_serial(self, serial):
        with Session(main.engine) as session:
            return session.exec(select(main.Item).where(main.Item.serial_number == serial)).first()

    def test_deleted_label_shows_page_with_add_again(self):
        r = self.client.get(f"/item/by-serial/{DELETED}")
        self.assertEqual(r.status_code, 404)
        self.assertIn("text/html", r.headers.get("content-type", ""))
        self.assertIn("isn't in PantrLytics any more", r.text)
        self.assertIn("Add it again", r.text)
        self.assertIn(f"serial={DELETED}", r.text)

    def test_deleted_item_link_shows_page_without_add_again(self):
        item_id, _ = self._add("Gone soon")
        self.client.post(f"/item/{item_id}/delete")
        r = self.client.get(f"/item/{item_id}")
        self.assertEqual(r.status_code, 404)
        self.assertIn("isn't in PantrLytics any more", r.text)
        self.assertNotIn("Add it again", r.text)

    def test_live_label_still_opens(self):
        _, serial = self._add("Chicken Stock in cups")
        r = self.client.get(f"/item/by-serial/{serial}")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Chicken Stock in cups", r.text)

    def test_add_again_reuses_the_label_code(self):
        serial = "USERconfigurable-11111111-2222-3333-4444-555555555555"
        r = self.client.get(f"/new?serial={serial}")
        self.assertEqual(r.status_code, 200)
        self.assertIn(f'name="reuse_serial" value="{serial}"', r.text)
        self.assertIn("takes the code from the label", r.text)
        r = self.client.post("/new", data={"name": "Chicken Stock", "quantity": "4", "unit": "cup", "location": "Freezer Kitch", "reuse_serial": serial}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        item = self._item_by_serial(serial)
        self.assertIsNotNone(item)
        self.assertEqual(item.name, "Chicken Stock")
        self.assertEqual(item.barcode, serial)
        self.assertEqual(self.client.get(f"/item/by-serial/{serial}").status_code, 200)

    def test_taken_or_odd_codes_get_a_new_one(self):
        _, taken = self._add("Already here")
        self.assertNotIn('name="reuse_serial" value="' + taken, self.client.get(f"/new?serial={taken}").text)
        r = self.client.post("/new", data={"name": "Second", "quantity": "1", "reuse_serial": taken}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        with Session(main.engine) as session:
            rows = session.exec(select(main.Item).where(main.Item.name == "Second")).all()
        self.assertEqual(len(rows), 1)
        self.assertNotEqual(rows[0].serial_number, taken)
        r = self.client.post("/new", data={"name": "Third", "quantity": "1", "reuse_serial": "bad code/<x>"}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        with Session(main.engine) as session:
            third = session.exec(select(main.Item).where(main.Item.name == "Third")).first()
        self.assertTrue(third.serial_number.startswith(main.SERIAL_PREFIX))

    def test_plain_new_item_unchanged(self):
        r = self.client.get("/new")
        self.assertEqual(r.status_code, 200)
        self.assertIn('name="reuse_serial" value=""', r.text)
        self.assertNotIn("takes the code from the label", r.text)

    def test_delete_prompt_points_to_mark_depleted(self):
        item_id, _ = self._add("Prompt check")
        r = self.client.get(f"/item/{item_id}")
        self.assertIn("use Mark Depleted instead", r.text)
        self.assertNotIn("Delete this item permanently?", r.text)


if __name__ == "__main__":
    unittest.main()
