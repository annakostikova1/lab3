"""FASHION lab 3: local HTTP backend, SQLite, server-side sessions."""
import hashlib, hmac, json, mimetypes, re, secrets, sqlite3, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from http.cookies import SimpleCookie
from config import ROOT, DATABASE, HOST, PORT

PUBLIC=ROOT/'public'

def connect():
    DATABASE.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DATABASE,timeout=15)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.create_function('casefold',1,lambda s: (s or '').casefold())
    return db

def password_hash(password):
    salt=secrets.token_hex(16)
    digest=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
    return 'scrypt$'+salt+'$'+digest

def verify(password, encoded):
    try:
        _,salt,expected=encoded.split('$')
        actual=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError): return False

def initialize():
    with connect() as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.executescript((ROOT/'schema.sql').read_text(encoding='utf-8'))
        if db.execute("SELECT 1 FROM app_meta WHERE key='seeded'").fetchone(): return
        db.execute("INSERT INTO manufacturers VALUES(1,'FASHION')")
        db.executemany('INSERT INTO categories VALUES(?,?,?)',[(1,'Лёгкая одежда','light'),(2,'Трикотаж и худи','casual'),(3,'Верхняя одежда','outerwear')])
        for p in json.loads((ROOT/'data'/'seed.json').read_text(encoding='utf-8')):
            db.execute('INSERT INTO products(id,manufacturer_id,category_id,name,alias,short_description,description,price,image,available,meta_title,meta_description) VALUES(?,1,?,?,?,?,?,?,?,?,?,?)',(p['id'],p['category_id'],p['name'],'product-'+str(p['id']),p['short_description'],p['description'],p['price'],p['image'],p['available'],p['name'],p['short_description']))
            db.execute('INSERT INTO product_images(product_id,image,title) VALUES(?,?,?)',(p['id'],p['image'],p['name']))
            db.execute('INSERT INTO product_properties(product_id,property_name,property_value) VALUES(?,?,?)',(p['id'],'Коллекция','FASHION'))
        for name,email,role in [('Администратор','admin@fashion.local','admin'),('Анна','user@fashion.local','user')]:
            db.execute('INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)',(name,email,password_hash('Admin123!' if role=='admin' else 'User123!'),role))
        db.execute("INSERT INTO feedback(user_id,product_id,subject,message,rating,status) VALUES(2,1,'Отзыв о товаре','Красивое платье, приятная ткань и аккуратный пошив.',5,'resolved')")
        db.execute("INSERT INTO app_meta VALUES('seeded','1')")

class ApiError(Exception):
    def __init__(self,msg,status=400): self.msg=msg; self.status=status

def fail(msg,status=400): raise ApiError(msg,status)
def as_dict(r): return dict(r) if r else None
def rows(db,sql,args=()): return [dict(r) for r in db.execute(sql,args).fetchall()]
def text_field(data,key,lo=1,hi=300):
    value=data.get(key,'')
    if not isinstance(value,str): fail('Некорректное поле: '+key)
    value=value.strip()
    if not lo<=len(value)<=hi: fail(f'Поле «{key}» должно содержать от {lo} до {hi} символов.')
    return value
def email_field(d):
    v=text_field(d,'email',3,254).casefold()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v): fail('Введите корректный email.')
    return v
def integer(d,key,lo=0,hi=1000000):
    v=d.get(key)
    if isinstance(v,bool) or not re.fullmatch(r'[0-9]+',str(v)): fail('Введите целое число: '+key)
    v=int(v)
    if not lo<=v<=hi: fail('Недопустимое число: '+key)
    return v
def check_password(d,key='password',confirm='confirm_password'):
    v=d.get(key,'')
    if not isinstance(v,str) or not 8<=len(v)<=128: fail('Пароль должен содержать от 8 до 128 символов.')
    if v!=d.get(confirm): fail('Пароли не совпадают.')
    return v

class Handler(BaseHTTPRequestHandler):
    server_version='FASHION/3'
    def do_GET(self): self.dispatch()
    def do_POST(self): self.dispatch()
    def do_PUT(self): self.dispatch()
    def do_DELETE(self): self.dispatch()

    def dispatch(self):
        parsed=urlparse(self.path); self.path_only=parsed.path
        if not parsed.path.startswith('/api/'):
            if self.command!='GET': self.send_error(405); return
            return self.static(parsed.path)
        self.cookie=None
        db=connect()
        try:
            # Write transaction serializes cart, stock and order changes.
            db.execute('BEGIN IMMEDIATE')
            self.db=db
            self.load_session()
            if self.command!='GET':
                if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),self.session['csrf']):
                    fail('Сессия устарела. Обновите страницу.',403)
                if self.headers.get('Content-Type','').split(';')[0]!='application/json': fail('Ожидается JSON.',415)
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    if not 0<=n<=100000: fail('Слишком большой запрос.',413)
                    d=json.loads(self.rfile.read(n) or b'{}')
                    if not isinstance(d,dict): fail('Некорректный запрос.')
                except (ValueError,UnicodeDecodeError): fail('Некорректный JSON.')
            else: d={}
            result=self.route(parsed.path,parse_qs(parsed.query),d)
            db.commit()
            self.reply(result)
        except ApiError as e:
            db.rollback()
            # New sessions must be persisted only on successful GET /api/me.
            self.cookie=None
            self.reply({'error':e.msg},e.status)
        except sqlite3.IntegrityError:
            db.rollback(); self.cookie=None
            self.reply({'error':'Такая запись уже существует или нарушены ограничения базы.'},409)
        except Exception as e:
            db.rollback(); self.cookie=None
            print('API error:',repr(e))
            self.reply({'error':'Ошибка сервера. Повторите попытку.'},500)
        finally: db.close()

    def static(self,path):
        name=unquote(path).lstrip('/') or 'index.html'
        file=(PUBLIC/name).resolve()
        if not file.is_relative_to(PUBLIC) or not file.is_file():
            self.send_error(404); return
        data=file.read_bytes()
        self.send_response(200)
        mime=mimetypes.guess_type(file.name)[0] or 'application/octet-stream'
        self.send_header('Content-Type',mime+('; charset=utf-8' if mime.startswith('text/') or mime=='application/javascript' else ''))
        self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers(); self.wfile.write(data)

    def reply(self,obj,status=200):
        data=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        if self.cookie: self.send_header('Set-Cookie',self.cookie)
        self.end_headers(); self.wfile.write(data)

    def new_session(self,user_id=None,data=None,remember=False):
        token=secrets.token_urlsafe(32); digest=hashlib.sha256(token.encode()).hexdigest()
        sid=secrets.token_hex(16); csrf=secrets.token_urlsafe(24)
        expires=int(time.time())+(30*86400 if remember else 86400)
        self.db.execute('INSERT INTO user_sessions(id,user_id,session_token,ip_address,user_agent,expires_at,csrf,data) VALUES(?,?,?,?,?,?,?,?)',(sid,user_id,digest,self.client_address[0],self.headers.get('User-Agent','')[:500],expires,csrf,json.dumps(data or {})))
        self.cookie=f'fashion_session={token}; Path=/; HttpOnly; SameSite=Lax'+('; Max-Age=2592000' if remember else '')
        return self.db.execute('SELECT * FROM user_sessions WHERE id=?',(sid,)).fetchone()

    def load_session(self):
        token=''
        try:
            cookie=SimpleCookie(self.headers.get('Cookie',''))
            if 'fashion_session' in cookie: token=cookie['fashion_session'].value
        except Exception: pass
        self.db.execute('DELETE FROM user_sessions WHERE expires_at<=?',(int(time.time()),))
        session=self.db.execute('SELECT * FROM user_sessions WHERE session_token=?',(hashlib.sha256(token.encode()).hexdigest(),)).fetchone() if token else None
        self.session=session or self.new_session()
        self.data=json.loads(self.session['data'])
        self.user=self.db.execute('SELECT id,name,email,role,created_at,last_login,blocked FROM users WHERE id=? AND blocked=0',(self.session['user_id'],)).fetchone() if self.session['user_id'] else None
        if self.session['user_id'] and not self.user:
            self.db.execute('DELETE FROM user_sessions WHERE id=?',(self.session['id'],))
            self.data={}; self.session=self.new_session()

    def save_data(self):
        self.db.execute('UPDATE user_sessions SET data=? WHERE id=?',(json.dumps(self.data,ensure_ascii=False),self.session['id']))

    def auth(self,admin=False):
        if not self.user: fail('Сначала войдите в аккаунт.',401)
        if admin and self.user['role']!='admin': fail('Доступ разрешён только администратору.',403)
        return self.user['id']

    def log(self,action,page,uid=None):
        uid=uid or (self.user['id'] if self.user else None)
        if uid: self.db.execute('INSERT INTO user_actions(user_id,action,page) VALUES(?,?,?)',(uid,action,page))

    def cart(self):
        if self.user:
            return {str(r['product_id']):r['quantity'] for r in self.db.execute('SELECT product_id,quantity FROM cart_items WHERE user_id=?',(self.user['id'],))}
        return self.data.get('cart',{})

    def set_cart(self,cart):
        if self.user:
            uid=self.user['id']; self.db.execute('DELETE FROM cart_items WHERE user_id=?',(uid,))
            self.db.executemany('INSERT INTO cart_items(user_id,product_id,quantity) VALUES(?,?,?)',[(uid,int(k),v) for k,v in cart.items() if v>0])
        else: self.data['cart']=cart; self.save_data()

    def cart_details(self):
        items=[]
        for k,q in self.cart().items():
            p=self.db.execute('SELECT id,name,price,image,available,active FROM products WHERE id=?',(k,)).fetchone()
            if p: items.append(dict(p,quantity=q,subtotal=p['price']*q))
        return {'items':items,'count':sum(i['quantity'] for i in items),'total':sum(i['subtotal'] for i in items)}

    def route(self,path,qs,d):
        db=self.db; method=self.command
        if path=='/api/me' and method=='GET':
            return {'user':as_dict(self.user),'csrf':self.session['csrf'],'cart':self.cart_details(),'recent':self.data.get('recent',[]),'search_history':self.data.get('search_history',[])}
        if path=='/api/register' and method=='POST':
            if self.user: fail('Выйдите из текущего аккаунта.')
            name=text_field(d,'name',3,80); email=email_field(d); pw=check_password(d)
            if not d.get('agree'): fail('Необходимо согласие с политикой.')
            if db.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone(): fail('Аккаунт с таким email уже существует.',409)
            db.execute('INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,\'user\')',(name,email,password_hash(pw)))
            return {'message':'Регистрация завершена. Теперь войдите в аккаунт.','email':email}
        if path=='/api/login' and method=='POST':
            email=email_field(d); pw=d.get('password','')
            u=db.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
            if not isinstance(pw,str) or len(pw)>128 or not u or u['blocked'] or not verify(pw,u['password_hash']): fail('Неверный email или пароль, либо аккаунт заблокирован.',401)
            guest=self.cart() if not self.user else {}
            data={k:v for k,v in self.data.items() if k!='cart'}
            db.execute('DELETE FROM user_sessions WHERE id=?',(self.session['id'],))
            self.session=self.new_session(u['id'],data,bool(d.get('remember'))); self.data=data
            db.execute('UPDATE users SET last_login=CURRENT_TIMESTAMP WHERE id=?',(u['id'],))
            self.user=db.execute('SELECT id,name,email,role,created_at,last_login,blocked FROM users WHERE id=?',(u['id'],)).fetchone()
            cart=self.cart(); adjusted=False
            for k,v in guest.items():
                p=db.execute('SELECT available,active FROM products WHERE id=?',(k,)).fetchone()
                if not p or not p['active']: adjusted=True; continue
                new=min(cart.get(k,0)+v,p['available'])
                adjusted|=new<cart.get(k,0)+v
                if new: cart[k]=new
                else: cart.pop(k,None)
            self.set_cart(cart); self.log('Вход','account')
            return {'message':'Вход выполнен.'+(' Количество в корзине скорректировано по остаткам.' if adjusted else ''),'user':dict(self.user),'csrf':self.session['csrf'],'cart':self.cart_details()}
        if path=='/api/logout' and method=='POST':
            self.log('Выход','account')
            db.execute('DELETE FROM user_sessions WHERE id=?',(self.session['id'],))
            self.session=self.new_session(); self.user=None; self.data={}
            return {'message':'Вы вышли.','csrf':self.session['csrf'],'cart':self.cart_details()}
        if path in ('/api/products','/api/search') and method=='GET':
            q=qs.get('q',[''])[0].strip()[:100]; cat=qs.get('category',[''])[0]
            sort={'price_asc':'p.price ASC','price_desc':'p.price DESC','name':'casefold(p.name)','stock':'p.available DESC'}.get(qs.get('sort',[''])[0],'p.id')
            sql='SELECT p.*,c.name AS category FROM products p JOIN categories c ON c.id=p.category_id WHERE p.active=1'; args=[]
            if q:
                sql+=' AND (instr(casefold(p.name),?)>0 OR instr(casefold(p.description),?)>0 OR instr(casefold(p.short_description),?)>0)'; args += [q.casefold()]*3
                self.data['search_history']=([q]+[s for s in self.data.get('search_history',[]) if s!=q])[:5]; self.save_data()
            if cat: sql+=' AND p.category_id=?'; args.append(cat)
            return {'products':rows(db,sql+' ORDER BY '+sort+',p.id',args)}
        m=re.fullmatch(r'/api/products/(\d+)',path)
        if m and method=='GET':
            pid=int(m[1]); p=db.execute('SELECT p.*,c.name AS category FROM products p JOIN categories c ON c.id=p.category_id WHERE p.id=? AND p.active=1',(pid,)).fetchone()
            if not p: fail('Товар не найден.',404)
            self.data['recent']=([pid]+[x for x in self.data.get('recent',[]) if x!=pid])[:5]; self.save_data()
            return {'product':dict(p),'properties':rows(db,'SELECT * FROM product_properties WHERE product_id=?',(pid,)),'images':rows(db,'SELECT * FROM product_images WHERE product_id=?',(pid,)),'reviews':rows(db,'SELECT f.id,f.message,f.rating,f.created_at,coalesce(u.name,\'Пользователь\') AS name FROM feedback f LEFT JOIN users u ON u.id=f.user_id WHERE f.product_id=? AND f.rating IS NOT NULL ORDER BY f.id DESC',(pid,))}
        if path=='/api/cart' and method=='GET': return self.cart_details()
        if path=='/api/cart' and method=='POST':
            pid=integer(d,'product_id',1); qty=integer(d,'quantity',0,100000); mode=d.get('mode','set')
            if mode not in ('add','set'): fail('Некорректное действие.')
            p=db.execute('SELECT * FROM products WHERE id=?',(pid,)).fetchone()
            cart=self.cart(); key=str(pid)
            qty=qty+cart.get(key,0) if mode=='add' else qty
            if qty and (not p or not p['active']): fail('Товар недоступен.')
            if qty and qty>p['available']: fail(f'Недостаточно товара! В наличии {p["available"]} шт., запрошено {qty} шт.',409)
            if qty: cart[key]=qty
            else: cart.pop(key,None)
            self.set_cart(cart)
            return dict(self.cart_details(),message='Корзина обновлена.')
        if path=='/api/order' and method=='POST':
            uid=self.auth(); cart=self.cart_details()
            if not cart['items']: fail('Корзина пуста.')
            fullname=text_field(d,'fullname',3,150); phone=text_field(d,'phone',5,40); address=text_field(d,'address',3,250); delivery=d.get('delivery')
            if not re.fullmatch(r'[+0-9()\-\s]{5,40}',phone) or len(re.sub(r'\D','',phone))<5: fail('Введите корректный телефон.')
            if delivery not in ('courier','pickup','post'): fail('Выберите способ доставки.')
            for p in cart['items']:
                if not p['active'] or p['quantity']>p['available']: fail(f'Недостаточно товара «{p["name"]}». В наличии {p["available"]} шт.',409)
            oid=db.execute('INSERT INTO orders(user_id,total,fullname,phone,delivery,address) VALUES(?,?,?,?,?,?)',(uid,cart['total'],fullname,phone,delivery,address)).lastrowid
            for p in cart['items']:
                changed=db.execute('UPDATE products SET available=available-? WHERE id=? AND active=1 AND available>=?',(p['quantity'],p['id'],p['quantity'])).rowcount
                if changed!=1: fail('Остатки изменились. Проверьте корзину.',409)
                db.execute('INSERT INTO order_items(order_id,product_id,product_name,quantity,price) VALUES(?,?,?,?,?)',(oid,p['id'],p['name'],p['quantity'],p['price']))
            self.set_cart({}); self.log(f'Оформление заказа №{oid}','cart')
            return {'message':f'Заказ №{oid} оформлен! Остатки обновлены.','order_id':oid,'cart':self.cart_details()}
        if path=='/api/feedback' and method=='POST':
            message=text_field(d,'message',10,2000)
            if d.get('product_id'):
                uid=self.auth(); pid=integer(d,'product_id',1); rating=integer(d,'rating',1,5)
                if not db.execute('SELECT 1 FROM products WHERE id=? AND active=1',(pid,)).fetchone(): fail('Товар не найден.',404)
                subject='Отзыв о товаре'; name=self.user['name']; email=self.user['email']
            else:
                uid=self.user['id'] if self.user else None; pid=None; rating=None
                name=text_field(d,'name',2,80); email=email_field(d); subject=text_field(d,'subject',2,150)
                if not d.get('privacy'): fail('Необходимо согласие на обработку данных.')
            db.execute('INSERT INTO feedback(user_id,product_id,contact_name,contact_email,subject,message,rating) VALUES(?,?,?,?,?,?,?)',(uid,pid,name,email,subject,message,rating))
            self.log('Отправка отзыва' if pid else 'Обратная связь','product' if pid else 'contacts')
            return {'message':'Отзыв опубликован.' if pid else 'Сообщение отправлено администратору.'}
        if path=='/api/feedback' and method=='GET':
            uid=self.auth(); sql='SELECT f.*,p.name AS product_name,coalesce(u.name,f.contact_name) AS author FROM feedback f LEFT JOIN users u ON u.id=f.user_id LEFT JOIN products p ON p.id=f.product_id'
            return {'feedback':rows(db,sql+('' if self.user['role']=='admin' else ' WHERE f.user_id=?')+' ORDER BY f.id DESC',() if self.user['role']=='admin' else (uid,))}
        if path=='/api/profile' and method=='GET':
            uid=self.auth(); orders=rows(db,'SELECT * FROM orders WHERE user_id=? ORDER BY id DESC',(uid,))
            for o in orders: o['items']=rows(db,'SELECT * FROM order_items WHERE order_id=?',(o['id'],))
            recent=[]
            for pid in self.data.get('recent',[]):
                p=db.execute('SELECT id,name FROM products WHERE id=? AND active=1',(pid,)).fetchone()
                if p: recent.append(dict(p))
            return {'user':dict(self.user),'orders':orders,'recent':recent,'search_history':self.data.get('search_history',[])}
        if path=='/api/profile' and method=='PUT':
            uid=self.auth(); name=text_field(d,'name',3,80); email=email_field(d)
            if db.execute('SELECT 1 FROM users WHERE email=? AND id<>?',(email,uid)).fetchone(): fail('Этот email уже используется.',409)
            db.execute('UPDATE users SET name=?,email=? WHERE id=?',(name,email,uid)); self.log('Изменение профиля','account')
            return {'message':'Профиль обновлён.'}
        if path=='/api/password' and method=='POST':
            uid=self.auth(); u=db.execute('SELECT password_hash FROM users WHERE id=?',(uid,)).fetchone(); old=d.get('old_password','')
            if not isinstance(old,str) or len(old)>128 or not verify(old,u['password_hash']): fail('Старый пароль неверен.')
            pw=check_password(d); db.execute('UPDATE users SET password_hash=? WHERE id=?',(password_hash(pw),uid))
            db.execute('DELETE FROM user_sessions WHERE user_id=? AND id<>?',(uid,self.session['id']))
            self.log('Смена пароля','account'); return {'message':'Пароль изменён.'}
        if path=='/api/actions' and method=='GET':
            uid=self.auth(); return {'actions':rows(db,'SELECT * FROM user_actions WHERE user_id=? ORDER BY id DESC LIMIT 50',(uid,))}
        if path=='/api/subscribe' and method=='POST':
            email=email_field(d); db.execute('INSERT OR IGNORE INTO subscriptions(email) VALUES(?)',(email,)); return {'message':'Спасибо! Email сохранён.'}
        if path=='/api/admin/products' and method=='GET':
            self.auth(True); return {'products':rows(db,'SELECT * FROM products ORDER BY id'),'categories':rows(db,'SELECT * FROM categories')}
        m=re.fullmatch(r'/api/admin/products(?:/(\d+))?',path)
        if m and method in ('POST','PUT','DELETE'):
            self.auth(True); pid=int(m[1]) if m[1] else None
            if method=='DELETE':
                if not pid or not db.execute('UPDATE products SET active=0 WHERE id=?',(pid,)).rowcount: fail('Товар не найден.',404)
                db.execute('DELETE FROM cart_items WHERE product_id=?',(pid,))
                self.log('Удаление товара','admin'); return {'message':'Товар скрыт из каталога.'}
            name=text_field(d,'name',2,150); short=text_field(d,'short_description',3,300); description=text_field(d,'description',3,2000); price=integer(d,'price',1,10000000); available=integer(d,'available',0,100000); category=integer(d,'category_id',1); image=text_field(d,'image',1,100)
            if not re.fullmatch(r'[a-zA-Z0-9_-]+\.(jpg|jpeg|png|webp)',image) or not (PUBLIC/image).is_file(): fail('Выберите существующее изображение.')
            if not db.execute('SELECT 1 FROM categories WHERE id=?',(category,)).fetchone(): fail('Категория не найдена.')
            values=(category,name,short,description,price,image,available,name,short)
            if method=='POST' and pid is None:
                pid=db.execute('INSERT INTO products(manufacturer_id,category_id,name,short_description,description,price,image,available,meta_title,meta_description,alias) VALUES(1,?,?,?,?,?,?,?,?,?,?)',(*values,'product-'+secrets.token_hex(8))).lastrowid
                db.execute('INSERT INTO product_properties(product_id,property_name,property_value) VALUES(?,?,?)',(pid,'Коллекция','FASHION'))
            elif method=='PUT' and pid:
                if not db.execute('UPDATE products SET category_id=?,name=?,short_description=?,description=?,price=?,image=?,available=?,meta_title=?,meta_description=?,active=1 WHERE id=?',(*values,pid)).rowcount: fail('Товар не найден.',404)
            else: fail('Некорректный маршрут.',405)
            db.execute('DELETE FROM product_images WHERE product_id=?',(pid,)); db.execute('INSERT INTO product_images(product_id,image,title) VALUES(?,?,?)',(pid,image,name))
            self.log('Сохранение товара','admin'); return {'message':'Товар сохранён.'}
        m=re.fullmatch(r'/api/admin/feedback/(\d+)',path)
        if m and method in ('PUT','DELETE'):
            self.auth(True)
            if method=='DELETE': changed=db.execute('DELETE FROM feedback WHERE id=?',(int(m[1]),)).rowcount
            else:
                status=d.get('status')
                if status not in ('new','in_progress','resolved'): fail('Некорректный статус.')
                changed=db.execute('UPDATE feedback SET status=? WHERE id=?',(status,int(m[1]))).rowcount
            if not changed: fail('Отзыв не найден.',404)
            self.log('Модерация обращений','admin'); return {'message':'Изменения сохранены.'}
        if path=='/api/admin/users' and method=='GET':
            self.auth(True); return {'users':rows(db,'SELECT id,name,email,role,created_at,last_login,blocked FROM users ORDER BY id')}
        m=re.fullmatch(r'/api/admin/users/(\d+)',path)
        if m and method=='PUT':
            own=self.auth(True); uid=int(m[1])
            if uid==own: fail('Нельзя изменить роль или заблокировать собственный аккаунт.')
            role=d.get('role'); blocked=integer(d,'blocked',0,1)
            if role not in ('user','admin'): fail('Некорректная роль.')
            if not db.execute('UPDATE users SET role=?,blocked=? WHERE id=?',(role,blocked,uid)).rowcount: fail('Пользователь не найден.',404)
            if blocked: db.execute('DELETE FROM user_sessions WHERE user_id=?',(uid,))
            self.log('Управление пользователем','admin'); return {'message':'Пользователь обновлён.'}
        fail('Маршрут не найден.',404)

if __name__=='__main__':
    import sys, threading
    initialize()
    port=PORT
    for attempt in range(11):
        try:
            server=ThreadingHTTPServer((HOST,port),Handler); break
        except OSError:
            if attempt==10: raise
            port+=1
    url=f'http://{HOST}:{port}/'
    print(f'FASHION: {url} | database: {DATABASE}',flush=True)
    if '--open' in sys.argv: threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
