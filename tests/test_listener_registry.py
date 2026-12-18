import unittest
import asyncio
from unittest.mock import AsyncMock, patch
from XianyuAutoAsync import XianyuLive


class ListenerRegistry(unittest.IsolatedAsyncioTestCase):
    def test_item_identity(self):
        extract = XianyuLive.extract_item_id_from_message
        msg = {"1":"12345678901@goofish","3":{"id":"12345678901","content":"12345678901"}}
        self.assertIsNone(extract(None,msg))
        msg["3"]["extension"] = {"itemId":"1234567890123"}
        self.assertEqual(extract(None,msg),"1234567890123")
        msg["3"]["reminderUrl"] = "https://example.org/?itemId=999999999999"
        self.assertIsNone(extract(None,msg))

    async def test_temporary_client_cannot_replace_listener(self):
        def client():
            return XianyuLive('unb=123456; cookie2=y', cookie_id='test_registry', user_id=1)

        live = client()
        self.addCleanup(live._unregister_instance)
        self.assertIsNone(live.get_instance(live.cookie_id))
        async def stop_before_network():
            client()
            self.assertIs(live.get_instance(live.cookie_id), live)
            raise asyncio.CancelledError

        with patch.object(live, 'create_session', new=stop_before_network):
            try:
                await live.main()
            except asyncio.CancelledError:
                pass
        self.assertIsNone(live.get_instance(live.cookie_id))
