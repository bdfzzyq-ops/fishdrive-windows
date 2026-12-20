"""Windows 网盘交付版。自动执行前锁定账号和订单，异常时不猜测结果。"""
import asyncio
import os
import sqlite3
from contextlib import closing
from pathlib import Path
import logging

log = logging.getLogger("drive")
ROOT = Path(os.getenv("DB_PATH", "data/xianyu_data.db")).parent

def mode():
    try:
        return (ROOT/"mode.txt").read_text(encoding="utf-8-sig").strip()
    except OSError:
        return "preview"

def valid(d, oid, item, buyer):
    return bool(d and d.get("order_status") == "pending_ship"
        and d.get("status_text") in ("待发货", "买家已付款", "买家已付款，请尽快发货", "等待卖家发货")
        and str(d.get("pay_time") or "").strip() not in ("","0","null","None","-")
        and not (d.get("in_refund") or d.get("refund_status_desc") or d.get("consign_time"))
        and all(str(d.get(k) or "") == str(v) and str(v).isdigit()
                for k,v in (("order_id",oid),("item_id",item),("buyer_id",buyer))))

def bound_text(db, shop, item, user):
    if not user:
        return
    cfg = db.get_item_delivery_config(shop,item,user)
    if not cfg or not cfg["enabled"] or cfg["is_multi_spec"] or len(cfg["variants"]) != 1:
        return
    v = cfg["variants"][0]
    if not (v["enabled"] and v["card_id"] and v["binding_enabled"] and v["card_enabled"] and v["delivery_count"] == 1):
        return
    card = db.get_card_by_id(v["card_id"],user)
    if not card or card["type"] != "text" or not card["enabled"] or card.get("delivery_template_enabled"):
        return
    text = card.get("text_content")
    if isinstance(text,str) and text.strip() and len(text)<=1500:
        return text

def connect():
    ROOT.mkdir(parents=True,exist_ok=True)
    conn = sqlite3.connect(ROOT/"drive.sqlite",timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS jobs(shop TEXT,oid TEXT,item TEXT,state TEXT,modified TEXT,PRIMARY KEY(shop,oid))")
    return conn

def record(key,state,claim=False):
    with closing(connect()) as conn,conn:
        if claim:
            row = conn.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,datetime('now','localtime'))",(*key,state))
        else:
            row = conn.execute("UPDATE jobs SET state=?,modified=datetime('now','localtime') WHERE shop=? AND oid=? AND item=?",(state,*key))
        return row.rowcount == 1

def recent():
    with closing(connect()) as conn:
        return conn.execute("SELECT modified,shop,oid,item,state FROM jobs ORDER BY modified DESC LIMIT 200").fetchall()

def stock(report,item):
    if not report.get("success"):
        return "同步失败，请核对"
    rows = report.get("items") or []
    if any(str(r.get("id"))==str(item) for r in rows):
        return "仍在售"
    total=max(report.get("api_total_count") or 0,report.get("group_declared_count") or 0)
    if report.get("confirmed_empty") or (total and len({r.get('id') for r in rows if r.get('id')})>=total):
        return "未在售，请核实并补货"
    return "在售清单不完整，请核对"

def diagnostic(key,reason):
    ROOT.mkdir(exist_ok=True,parents=True)
    with (ROOT/"checks.log").open("a",encoding="utf8") as f:
        from datetime import datetime
        print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),*key,reason,file=f)

async def deliver(client,db,ws,oid,item,buyer,chat,card_only,fetch):
    shop=client.cookie_id
    key=(shop,oid,item)
    run=mode()
    body=bound_text(db,shop,item,client.user_id)
    if not body:
        diagnostic(key,"未绑定可用的单规格固定文字，请检查绑定、模板和文字长度")
        return
    async def paid():
        try:
            detail=await asyncio.wait_for(fetch(shop,client.cookies_str,oid), timeout=60)
        except Exception as exc:
            diagnostic(key,"订单查询异常："+type(exc).__name__)
            return False
        if not isinstance(detail,dict) or not detail:
            diagnostic(key,"无订单详情，请核对登录状态和订单权限")
            return False
        missing=[k for k in ("order_id","buyer_id","item_id","order_status","status_text","pay_time") if not detail.get(k)]
        if missing:
            diagnostic(key,"订单字段缺失："+",".join(missing))
            return False
        return valid(detail,oid,item,buyer)
    if not await paid():
        diagnostic(key,"未核实付款、归属或退款状态，已停止")
        return
    if run not in ("send","ship"):
        diagnostic(key,"预演通过，未发送")
        return
    if bound_text(db,shop,item,client.user_id) != body:
        diagnostic(key,"查单期间绑定或文案发生变化，已停止")
        return
    if mode()!=run or client.ws is not ws or not chat or not record(key,"发送结果待核对",True):
        return
    await client.send_msg(ws,chat,buyer,body,require_ack=True)
    record(key,"消息接口已应答，平台待发货")
    db.insert_or_update_order(order_id=oid,system_shipped=True,chat_id=chat)
    if run!="ship" or card_only or not client.is_auto_confirm_enabled():
        return
    if not await paid() or mode()!="ship" or not client.is_auto_confirm_enabled():
        return
    if client.ws is not ws or bound_text(db,shop,item,client.user_id) != body:
        diagnostic(key,"连接或绑定已变化，消息已应答，请人工核对发货")
        return
    record(key,"消息接口已应答，发货结果待核对")
    result=await client.auto_confirm(oid,item)
    if not result or not result.get("success"):
        return
    record(key,"发货接口成功，库存待检查")
    client.mark_delivery_sent(oid,update_order_status=True)
    await asyncio.sleep(20)
    for attempt in range(3):
        try:
            report=await asyncio.wait_for(client.get_all_items(), timeout=90)
            status=stock(report,item)
            if report.get("success") and status != "在售清单不完整，请核对":
                break
        except Exception as exc:
            status="库存查询异常，请核对："+type(exc).__name__
        if attempt<2:
            await asyncio.sleep(10*(attempt+1))
    record(key,"发货接口成功，"+status)
    if status!="仍在售":
        diagnostic(key,status)

if __name__=="__main__":
    for row in recent():
        print("  ".join(row))
