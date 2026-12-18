import sqlite3
import unittest

from agent_setup import check


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
        CREATE TABLE cookies(id,user_id,auto_confirm);
        CREATE TABLE item_delivery_configs(id,user_id,cookie_id,item_id,enabled,is_multi_spec);
        CREATE TABLE product_variants(id,user_id,cookie_id,item_id,enabled);
        CREATE TABLE variant_delivery_bindings(user_id,variant_id,card_id,enabled,delivery_count);
        CREATE TABLE cards(id,user_id,enabled,type,delivery_template_enabled,text_content);
        INSERT INTO cookies VALUES ('s',1,0);
        INSERT INTO item_delivery_configs VALUES (1,1,'s','i',1,0);
        INSERT INTO product_variants VALUES (1,1,'s','i',1);
        INSERT INTO variant_delivery_bindings VALUES (1,1,1,1,1);
        INSERT INTO cards VALUES (1,1,1,'text',0,'测试');
        """)

    def test_opt_in(self):
        self.assertEqual(check(self.db), (1,False))
        self.assertEqual(check(self.db), (1,False))
        check(self.db, True)
        self.assertEqual(check(self.db), (1,True))

    def test_reject_invalid_setup(self):
        for sql in ["DELETE FROM cookies", "INSERT INTO cookies VALUES ('b',2,0)",
                    "DELETE FROM item_delivery_configs", "UPDATE cards SET user_id=2",
                    "UPDATE cards SET text_content=' '", "UPDATE variant_delivery_bindings SET delivery_count=2",
                    "INSERT INTO product_variants SELECT * FROM product_variants"]:
            with self.subTest(sql=sql):
                self.db.execute(sql)
                with self.assertRaises(ValueError):
                    check(self.db, True)
                self.assertFalse(self.db.execute("SELECT count(*) FROM cookies WHERE auto_confirm=1").fetchone()[0])
                self.db.rollback()
