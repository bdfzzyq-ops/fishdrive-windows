import sqlite3
import threading
import unittest

from app.db_manager import DBManager


class OrderIdentityGuard(unittest.TestCase):
    def test_chat_cannot_overwrite_order(self):
        db = object.__new__(DBManager)
        db.lock = threading.RLock()
        db.conn = sqlite3.connect(":memory:")
        self.addCleanup(db.conn.close)
        db.conn.executescript("""
            CREATE TABLE orders(order_id, chat_id, item_id, buyer_id, order_status, updated_at, version);
            INSERT INTO orders VALUES ('1','2','3','4','processing',NULL,0);
        """)
        self.assertTrue(db.insert_or_update_order('1', item_id='2', buyer_id='2',
                                                 order_status='pending_ship'))
        row = db.conn.execute("SELECT item_id,buyer_id,order_status FROM orders").fetchone()
        self.assertEqual(row, ('3','4','pending_ship'))
