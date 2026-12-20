"""Integration test: isolated temporary DB; no changes to delivery data."""
import tempfile, threading, sqlite3, json
from pathlib import Path
import urllib.request, urllib.error, http.cookiejar
import server

tmp=tempfile.TemporaryDirectory()
server.DATABASE=Path(tmp.name)/'test.sqlite3'
server.initialize()
htt=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
threading.Thread(target=htt.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{htt.server_port}'

class Client:
 def __init__(self):
  self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
  self.csrf=''; self.call('me')
 def call(self,path,method='GET',data=None,expect=200):
  req=urllib.request.Request(base+'/api/'+path,data=json.dumps(data or {}).encode() if method!='GET' else None,method=method,headers={'Content-Type':'application/json','X-CSRF-Token':self.csrf})
  try:
   with self.opener.open(req) as r: result=json.load(r); status=r.status
  except urllib.error.HTTPError as ex: result=json.load(ex);status=ex.code
  assert status==expect,(path,result,status,expect)
  if result.get('csrf'):self.csrf=result['csrf']
  return result
def stock():
 with sqlite3.connect(server.DATABASE) as db:return db.execute('SELECT available FROM products WHERE id=1').fetchone()[0]
try:
 u=Client()
 assert len(u.call('products')['products'])==9
 assert u.call('search?q=%D0%BF%D0%BB%D0%B0%D1%82%D1%8C%D0%B5')['products']
 assert stock()==5
 u.call('cart','POST',{'product_id':1,'quantity':6,'mode':'add'},409)
 u.call('cart','POST',{'product_id':1,'quantity':4,'mode':'add'})
 assert stock()==5
 reg={'name':'Тестовый пользователь','email':'tester@example.com','password':'Test12345','confirm_password':'Test12345','agree':True,'role':'admin'}
 u.call('register','POST',reg)
 assert u.call('me')['user'] is None
 u.call('register','POST',reg,409)
 u.call('login','POST',{'email':reg['email'],'password':reg['password']})
 assert u.call('me')['user']['role']=='user'
 assert u.call('cart')['count']==4
 u.call('order','POST',{'fullname':'Анна Тест','phone':'+79991234567','delivery':'courier','address':'Москва, тест'})
 assert stock()==1 and u.call('cart')['count']==0
 assert u.call('profile')['orders'][0]['items'][0]['quantity']==4
 u.call('cart','POST',{'product_id':1,'quantity':2,'mode':'add'},409)
 u.call('feedback','POST',{'product_id':1,'rating':5,'message':'Проверка нового отзыва.'})
 assert len(u.call('feedback')['feedback'])==1
 assert len(u.call('products/1')['reviews'])==2
 u.call('admin/users',expect=403)
 u.call('feedback','POST',{'name':'Тестовый клиент','email':'tester@example.com','subject':'Вопрос','message':'Проверка обратной связи','privacy':True})
 assert len(u.call('feedback')['feedback'])==2
 u.call('profile','PUT',{'name':'Анна Тест','email':'tester@example.com'})
 u.call('password','POST',{'old_password':'Test12345','password':'New12345!','confirm_password':'New12345!'})
 u.call('logout','POST')
 u.call('profile',expect=401)
 u.call('login','POST',{'email':reg['email'],'password':'New12345!'})
 a=Client();a.call('login','POST',{'email':'admin@fashion.local','password':'Admin123!'})
 reviews=a.call('feedback')['feedback'];assert len(reviews)==3
 rid=next(r['id'] for r in reviews if r['message']=='Проверка нового отзыва.')
 a.call('admin/feedback/'+str(rid),'DELETE');assert len(u.call('products/1')['reviews'])==1
 data={'name':'Тестовая одежда','category_id':1,'short_description':'Описание товара','description':'Описание товара для проверки','price':123,'image':'cat_pink_dress.jpg','available':10}
 a.call('admin/products','POST',data)
 p=next(x for x in a.call('admin/products')['products'] if x['name']==data['name'])
 a.call('admin/products/'+str(p['id']),'PUT',{**data,'available':3})
 a.call('admin/products/'+str(p['id']),'DELETE')
 assert len(u.call('products')['products'])==9
 with sqlite3.connect(server.DATABASE) as db:
  assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  assert db.execute('SELECT role FROM users WHERE email=?',(reg['email'],)).fetchone()[0]=='user'
  assert db.execute('SELECT COUNT(*) FROM user_actions').fetchone()[0]>=6
  assert not db.execute('PRAGMA foreign_key_check').fetchall()
 print('PASS: authentication, registration, stock, purchase, cart, reviews, feedback, roles, product admin, profile, password, actions, DB integrity.')
finally:
 htt.shutdown();htt.server_close();tmp.cleanup()
