import unittest
from unittest.mock import AsyncMock, patch
from utils.xianyu_seller_api import SellerApiError, XianyuSellerAPI


class PermissionTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_pagination_on_denial(self):
        api = AsyncMock()
        api.get_sold_orders.side_effect = SellerApiError("sold", ["PERMISSION_EXCEPTION::拒绝"])
        with self.assertRaises(SellerApiError):
            await XianyuSellerAPI.iter_sold_orders(api)
        api.get_sold_orders.assert_awaited_once()

    async def test_empty_success(self):
        api = AsyncMock()
        api.get_sold_orders.return_value = dict(items=[], next_page=False, total_count=0)
        self.assertEqual([], await XianyuSellerAPI.iter_sold_orders(api))
