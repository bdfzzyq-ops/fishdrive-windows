import unittest,tempfile
from pathlib import Path
from unittest.mock import Mock,AsyncMock,patch
from app import drive_local as d

class Flow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=patch.object(d,'ROOT',Path(folder.name));root.start();self.addCleanup(root.stop)
        self.db=Mock()
        self.v=dict(enabled=True,card_id=4,binding_enabled=True,card_enabled=True,delivery_count=1)
        self.db.get_item_delivery_config.return_value=dict(enabled=True,is_multi_spec=False,variants=[self.v])
        self.db.get_card_by_id.return_value=dict(type='text',enabled=True,text_content='资料 https://example.org/a')
        self.client=Mock(cookie_id='shop',user_id=1)
        self.client.send_msg=AsyncMock()
        self.client.is_auto_confirm_enabled.return_value=True
        self.client.auto_confirm=AsyncMock(return_value={'success':True})
        self.client.get_all_items=AsyncMock(return_value=dict(success=True,confirmed_empty=True))
        self.paid=dict(order_status='pending_ship',status_text='待发货',pay_time='2026-01-01',buyer_id='2',order_id='3',item_id='4')
        self.fetch=AsyncMock(return_value=self.paid)
    async def run_order(self,mode='ship'):
        (d.ROOT/'mode.txt').write_text(mode)
        with patch.object(d.asyncio,'sleep',new=AsyncMock()):
            await d.deliver(self.client,self.db,self.client.ws,'3','4','2','cid',False,self.fetch)
    async def test_preview(self):
        await self.run_order('preview')
        self.client.send_msg.assert_not_called()
    async def test_bad_orders(self):
        for change in [dict(in_refund=True),dict(buyer_id='5'),dict(order_id='1'),dict(pay_time=''),dict(item_id='7'),dict(order_status='shipped'),dict(status_text='待付款')]:
            self.fetch.return_value={**self.paid,**change}
            await self.run_order()
        self.client.send_msg.assert_not_called()
    async def test_bad_binding(self):
        self.v['enabled']=False
        await self.run_order()
        self.client.send_msg.assert_not_called()
    async def test_literal_text(self):
        body = "  分享说明：点和斜杠\n第二行  "
        self.db.get_card_by_id.return_value['text_content'] = body
        await self.run_order('send')
        self.client.send_msg.assert_awaited_once_with(self.client.ws,'cid','2',body,require_ack=True)

    async def test_invalid_text(self):
        for body in (None, '  \n', '字'*1501, 123):
            self.db.get_card_by_id.return_value['text_content'] = body
            await self.run_order()
        self.client.send_msg.assert_not_called()

    async def test_send_only(self):
        await self.run_order('send')
        self.client.send_msg.assert_awaited_once()
        self.client.auto_confirm.assert_not_called()
    async def test_duplicate(self):
        await self.run_order();await self.run_order()
        self.client.send_msg.assert_awaited_once()
        self.client.auto_confirm.assert_awaited_once()
        self.assertIn('补货',d.recent()[0][-1])
    async def test_timeout(self):
        self.client.send_msg.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError):await self.run_order()
        await self.run_order()
        self.client.send_msg.assert_awaited_once()
        self.client.auto_confirm.assert_not_called()
    async def test_refund_after_send(self):
        self.fetch.side_effect=[self.paid,{**self.paid,'in_refund':True}]
        await self.run_order()
        self.client.auto_confirm.assert_not_called()
    async def test_confirm_failure(self):
        self.client.auto_confirm.return_value={'success':False}
        await self.run_order()
        self.client.mark_delivery_sent.assert_not_called()
    async def test_detail_diagnostics(self):
        self.fetch.side_effect=[None,{"order_id":"3"},TimeoutError("secret")]
        for _ in range(3):
            await self.run_order()
        self.client.send_msg.assert_not_called()
        notes=(d.ROOT/"checks.log").read_text(encoding="utf8")
        for word in ("无订单详情","buyer_id","TimeoutError"):
            self.assertIn(word,notes)
        self.assertNotIn("secret",notes)

    async def test_stock_recovery(self):
        self.client.get_all_items.side_effect=[TimeoutError(),{"success":False},{"success":True,"items":[{"id":"4"}]}]
        await self.run_order()
        self.assertIn("仍在售",d.recent()[0][-1])
        self.client.auto_confirm.assert_awaited_once()

    async def test_stock_outage(self):
        self.client.get_all_items.side_effect=TimeoutError()
        await self.run_order()
        await self.run_order()
        self.assertEqual(3,self.client.get_all_items.await_count)
        self.assertIn("库存查询异常",d.recent()[0][-1])
        self.client.send_msg.assert_awaited_once()

    async def test_binding_changed_during_lookup(self):
        def lookup(*args):
            self.v["enabled"]=False
            return self.paid
        self.fetch.side_effect=lookup
        await self.run_order()
        self.client.send_msg.assert_not_called()
        self.assertEqual([],d.recent())

    async def test_disconnect_before_confirm(self):
        def reconnect(*args, **kwargs):
            self.client.ws=Mock()
            return self.paid
        self.fetch.side_effect=[self.paid,self.paid]
        self.client.send_msg.side_effect=reconnect
        await self.run_order()
        self.client.send_msg.assert_awaited_once()
        self.client.auto_confirm.assert_not_called()

    async def test_partial_stock_retry(self):
        self.client.get_all_items.side_effect=[dict(success=True,items=[]),
            dict(success=True,items=[dict(id="4")])]
        await self.run_order()
        self.assertIn("仍在售",d.recent()[0][-1])
        self.client.auto_confirm.assert_awaited_once()

    def test_incomplete(self):
        self.assertIn('不完整',d.stock(dict(success=True,items=[]),'1'))
        self.assertEqual('仍在售',d.stock(dict(success=True,items=[{'id':1}]),'1'))


class HealthHistory(unittest.TestCase):
    def test_hourly_history(self):
        import os
        import windows_local as launcher
        with tempfile.TemporaryDirectory() as folder, patch.object(launcher,"DATA",Path(folder)):
            old=Path(folder)/"health-2000010100.log"
            old.touch()
            os.utime(old,(1,1))
            launcher.heartbeat("start")
            launcher.heartbeat("ok")
            self.assertFalse(old.exists())
            events=[row.split()[1] for path in sorted(Path(folder).glob("health-*.log"))
                    for row in path.read_text().splitlines()]
            self.assertEqual(events,["start","ok"])
        with patch.object(launcher,"DATA",Path(folder)):
            launcher.heartbeat("failed")
