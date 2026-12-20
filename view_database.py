"""Read-only, live database inspection for the lab demonstration."""
import sqlite3
from config import DATABASE
if not DATABASE.exists():
    print('Database was not found. Run START.bat first.')
    raise SystemExit(1)
with sqlite3.connect(DATABASE) as db:
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    print('DATABASE:', DATABASE)
    for title,sql in [
        ('products','SELECT id,name,price,available,active FROM products ORDER BY id'),
        ('users','SELECT id,name,email,role,blocked,last_login FROM users'),
        ('cart_items','SELECT u.email,p.name,c.quantity FROM cart_items c JOIN users u ON u.id=c.user_id JOIN products p ON p.id=c.product_id'),
        ('feedback','SELECT id,user_id,product_id,subject,message,rating,status FROM feedback'),
        ('orders','SELECT id,user_id,total,created_at FROM orders'),
        ('order_items','SELECT order_id,product_name,quantity,price FROM order_items'),
        ('user_actions','SELECT user_id,action,page,created_at FROM user_actions ORDER BY id DESC LIMIT 20')]:
        print('\n=== '+title+' ===')
        result=db.execute(sql).fetchall()
        if not result: print('(empty)')
        for row in result: print(' | '.join(f'{k}={row[k]}' for k in row.keys()))
