"""单账号 Windows 部署检查。只输出配置状态，不输出凭据或交付内容。"""
import argparse
import sqlite3
from contextlib import closing


def check(db, activate=False):
    accounts = db.execute("SELECT id, auto_confirm FROM cookies").fetchall()
    if len(accounts) != 1:
        raise ValueError("请先扫码添加一个账号。多账号请使用后台逐个设置。")
    shop, confirm = accounts[0]
    enabled = db.execute("SELECT count(*) FROM item_delivery_configs WHERE enabled=1").fetchone()[0]
    if not enabled:
        raise ValueError("请同步商品并绑定固定文字，启用单规格发货。")
    rows = db.execute("""
        SELECT i.id, i.is_multi_spec, p.enabled,b.enabled,b.delivery_count,
               k.enabled,k.type,k.delivery_template_enabled,k.text_content
        FROM item_delivery_configs i
        JOIN cookies a ON a.id=i.cookie_id AND a.user_id=i.user_id
        LEFT JOIN product_variants p ON p.cookie_id=i.cookie_id
          AND p.user_id=i.user_id AND p.item_id=i.item_id
        LEFT JOIN variant_delivery_bindings b ON b.variant_id=p.id AND b.user_id=i.user_id
        LEFT JOIN cards k ON k.id=b.card_id AND k.user_id=i.user_id
        WHERE i.enabled=1 AND i.cookie_id=?
    """, (shop,)).fetchall()
    if len(rows) != enabled or len({r[0] for r in rows}) != enabled:
        raise ValueError("账号或规格不匹配，请逐项检查已启用的绑定。")
    for _, multi, variant, binding, count, card, kind, template, body in rows:
        if (multi or not variant or not binding or count != 1 or not card
                or kind != "text" or template or not isinstance(body, str)
                or not body.strip() or len(body) > 1500):
            raise ValueError("有无效绑定。请使用单规格、固定文字、数量 1，关闭卡券模板。")
    if activate:
        db.execute("UPDATE cookies SET auto_confirm=1 WHERE id=?", (shop,))
    return enabled, bool(confirm or activate)


def main():
    import windows_local as win
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--enable", choices=["LIVE"], help="开启真实发送和无需物流确认，影响全部启用的商品")
    activate = bool(args.parse_args().enable)
    if not win.health():
        raise ValueError("后台未就绪，请先运行 Install-Agent.ps1。")
    path = win.DATA / "xianyu_data.db"
    if not path.is_file():
        raise ValueError("此目录没有业务库，请核对运行目录。")
    with closing(sqlite3.connect(path.as_uri() + ("?mode=rw" if activate else "?mode=ro"), uri=True)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE" if activate else "BEGIN")
            check(db, activate)
            if activate:
                win.set_mode("ship")
        count, confirm = check(db)
    mode = (win.DATA / "mode.txt").read_text(encoding="utf-8-sig").strip()
    ready = mode == "ship" and confirm
    print(f"有效绑定 {count} 件，模式 {win.MODES.get(mode, '未知')}，账号自动确认 {'开' if confirm else '关'}")
    print("仅检查本机配置。登录、查单权限、真实发货及平台确认仍需实单验证。")
    return 0 if ready else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, sqlite3.Error) as error:
        print("未完成配置", error)
        raise SystemExit(1)
