'use strict';
const $ = (s, root=document) => root.querySelector(s);
const e = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = v => Number(v).toLocaleString('ru-RU')+' ₽';
const statusNames={new:'Новое',in_progress:'В обработке',resolved:'Обработано'};
let current=null, csrf='', cart={items:[],count:0,total:0};
function notify(el,msg,error=false) {
  if(typeof el==='string') el=$(el);
  if(!el)return; el.textContent=msg; el.hidden=false; el.classList.toggle('notice_error',error);
}
function syncCart(value) {
  cart=value;
  $('#cart-count').textContent=cart.count ? '('+cart.count+')':'';
  try {localStorage.setItem('fashion_cart',JSON.stringify(cart.items.map(({id,quantity})=>({id,quantity}))));} catch {}
}
async function api(path,method='GET',data={}) {
  const options={method,credentials:'same-origin',headers:{}};
  if(method!=='GET'){options.headers={'Content-Type':'application/json','X-CSRF-Token':csrf};options.body=JSON.stringify(data);}
  const res=await fetch('/api/'+path,options), result=await res.json();
  if(!res.ok){const err=new Error(result.error||'Ошибка сервера');err.status=res.status;throw err;}
  if(result.csrf)csrf=result.csrf;
  if(result.cart)syncCart(result.cart);
  return result;
}
function formData(form) {
  const data=Object.fromEntries(new FormData(form));
  form.querySelectorAll('input[type=checkbox]').forEach(x=>data[x.name]=x.checked);
  return data;
}
function field(name,label,type='text',value='',extra='') {
  return `<label class="form-group"><span class="form-label">${label}</span><input class="form-input" name="${name}" type="${type}" value="${e(value)}" ${extra} required></label>`;
}
function button(label,extra=''){return `<button class="button button_theme_primary button_size_s" ${extra}>${label}</button>`;}
function busy(form,on) {
  const b=form.querySelector('button[type=submit],button:not([type])');
  if(b){b.disabled=on;b.classList.toggle('is-loading',on);}
}
function bind(form, callback, errorEl) {
  if(!form)return;
  form.addEventListener('submit',async ev=>{
    ev.preventDefault();busy(form,true);
    try {await callback(formData(form),form);}
    catch(err){notify(errorEl,err.message||'Ошибка соединения',true);}
    finally {busy(form,false);}
  });
}
function notice(id){return `<p class="notice" role="status" id="${id}" hidden></p>`;}
function reviewCard(r,admin=false) {
  return `<article class="review-card"><div class="review-head"><strong>${e(r.name||r.author||'Пользователь')}</strong><span class="muted">${e(r.created_at)}</span></div>${r.product_name?`<p><a href="product.html?id=${r.product_id}">${e(r.product_name)}</a></p>`:r.subject?`<p><strong>${e(r.subject)}</strong></p>`:''}${r.rating?`<p class="stars" aria-label="Оценка ${r.rating} из 5">${'★'.repeat(r.rating)}${'☆'.repeat(5-r.rating)}</p>`:''}<p class="review-text">${e(r.message)}</p>${r.status?`<small class="muted">${e(statusNames[r.status]||r.status)}</small>`:''}${admin?`<div class="admin-inline"><select class="form-input" data-status="${r.id}" aria-label="Статус">${Object.entries(statusNames).map(([v,n])=>`<option value="${v}" ${r.status===v?'selected':''}>${n}</option>`).join('')}</select><button class="button button_secondary" type="button" data-delete-review="${r.id}">Удалить</button></div>`:''}</article>`;
}
function userNav() {
  const a=$('#account-link');a.textContent=current?'АККАУНТ':'ВОЙТИ';a.href='account.html';
}
function productCard(p){
  return `<article class="product-card catalog-card"><a class="product-link" href="product.html?id=${p.id}"><img class="product-card__image product-card__image_catalog" src="${e(p.image)}" alt="${e(p.name)}"></a><div class="catalog-card__body"><a href="product.html?id=${p.id}"><h3 class="product-card__title">${e(p.name)}</h3></a><p class="product-card__desc">${e(p.short_description)}</p><p class="product-card__price">${money(p.price)}</p><p class="stock ${p.available?'':'stock_empty'}">В наличии: ${p.available} шт.</p><form class="purchase-form" data-add="${p.id}"><input class="form-input quantity" aria-label="Количество" name="quantity" type="number" min="1" step="1" value="1" required ${p.available?'':'disabled'}>${button('В корзину',p.available?'':'disabled')}</form><p class="notice product-notice" role="status" hidden></p></div></article>`;
}
function bindAdd(root,message){
  root.querySelectorAll('[data-add]').forEach(form=>{const local=form.closest('.catalog-card')?.querySelector('.product-notice') || message;bind(form,async d=>{
    const r=await api('cart','POST',{product_id:form.dataset.add,quantity:d.quantity,mode:'add'});
    syncCart(r);notify(local,'Товар добавлен в корзину. В корзине '+r.count+' шт.');
  },local);});
}
async function renderCatalog() {
  const list=$('#catalog-list');if(!list)return;
  const query=$('#query'), cat=$('#category'), sort=$('#sort');
  query.value=new URLSearchParams(location.search).get('q')||'';
  async function load(){
    const params=new URLSearchParams({q:query.value,category:cat.value,sort:sort.value});
    const r=await api('search?'+params);list.innerHTML=r.products.map(productCard).join('')||'<p>Ничего не найдено.</p>';
    bindAdd(list,'#catalog-message');
    notify('#catalog-message','Найдено товаров: '+r.products.length);
  }
  bind($('#search-form'),load,'#catalog-message');
  cat.addEventListener('change',()=>load().catch(err=>notify('#catalog-message',err.message,true)));
  sort.addEventListener('change',()=>load().catch(err=>notify('#catalog-message',err.message,true)));
  await load();
}
async function renderProduct(){
  const target=$('#product-detail'); if(!target)return;
  let id=new URLSearchParams(location.search).get('id');
  try {
    const r=await api('products/'+encodeURIComponent(id)),p=r.product;
    target.innerHTML=`<div class="product-detail"><img class="detail-photo" src="${e(p.image)}" alt="${e(p.name)}"><div><p class="muted">${e(p.category)}</p><h1 class="section__title">${e(p.name)}</h1><p class="product-card__price detail-price">${money(p.price)}</p><p>${e(p.description)}</p><p class="stock ${p.available?'':'stock_empty'}">В наличии: ${p.available} шт.</p><ul class="styled-list">${r.properties.map(x=>`<li>${e(x.property_name)}: ${e(x.property_value)}</li>`).join('')}</ul><form class="purchase-form" data-add="${p.id}"><label>Количество <input class="form-input quantity" type="number" min="1" value="1" name="quantity" required></label>${button('В корзину',p.available?'':'disabled')}</form>${notice('product-message')}<p><a href="cart.html">Перейти в корзину →</a></p></div></div>`;
    bindAdd(target,'#product-message');
    $('#product-reviews').innerHTML=r.reviews.map(x=>reviewCard(x)).join('')||'<p>Пока нет отзывов. Станьте первым!</p>';
    const area=$('#review-form-area');
    if(current){
      area.innerHTML=`<form class="form-card" id="review-form"><h3 class="form-card__title">Оставить отзыв</h3><label class="form-group">Оценка<select name="rating" class="form-input" required><option value="5">5 — отлично</option><option value="4">4 — хорошо</option><option value="3">3 — нормально</option><option value="2">2 — плохо</option><option value="1">1 — очень плохо</option></select></label><label class="form-group">Текст отзыва<textarea name="message" rows="4" class="form-input" minlength="10" maxlength="2000" required></textarea></label>${button('Опубликовать')}${notice('review-message')}</form>`;
      bind($('#review-form'),async d=>{const result=await api('feedback','POST',{...d,product_id:p.id});await renderProduct();notify('#review-message',result.message);},'#review-message');
    }else area.innerHTML='<p><a class="button button_theme_primary" href="account.html">Войти, чтобы оставить отзыв</a></p>';
  }catch(err){target.innerHTML='<p class="notice notice_error">'+e(err.message)+'</p>';}
}
async function renderCart(){
  const list=$('#cart-list');if(!list)return;
  syncCart(await api('cart'));
  list.innerHTML=cart.items.length?`<div class="table-wrapper"><table class="data-table"><thead><tr><th>Товар</th><th>Цена</th><th>Остаток</th><th>Количество</th><th>Сумма</th><th></th></tr></thead><tbody>${cart.items.map(p=>`<tr><th scope="row"><a class="cart-product" href="product.html?id=${p.id}"><img src="${e(p.image)}" alt="">${e(p.name)}</a></th><td>${money(p.price)}</td><td>${p.active?p.available:'Недоступен'}</td><td><form data-update="${p.id}" class="cart-update"><input type="number" class="form-input quantity" name="quantity" min="1" step="1" required value="${p.quantity}" aria-label="Количество"><button type="submit" class="button button_secondary button_size_s">Изменить</button></form></td><td>${money(p.subtotal)}</td><td><button class="button button_secondary button_size_s" type="button" data-remove="${p.id}">Удалить</button></td></tr>`).join('')}</tbody><tfoot><tr><th colspan="4">Итого к оплате:</th><td colspan="2"><strong>${money(cart.total)}</strong></td></tr></tfoot></table></div>`:'<div class="info-box"><p>Ваша корзина пуста.</p><a href="catalog.html" class="button button_theme_primary">В каталог</a></div>';
  list.querySelectorAll('[data-update]').forEach(f=>bind(f,async d=>{syncCart(await api('cart','POST',{product_id:f.dataset.update,quantity:d.quantity,mode:'set'}));await renderCart();notify('#cart-message','Количество изменено.');},'#cart-message'));
  list.querySelectorAll('[data-remove]').forEach(b=>b.onclick=async()=>{try{syncCart(await api('cart','POST',{product_id:b.dataset.remove,quantity:0,mode:'set'}));await renderCart();notify('#cart-message','Товар удалён.');}catch(err){notify('#cart-message',err.message,true);}});
  const form=$('#checkout-form');form.querySelector('button[type=submit]').disabled=!cart.items.length;
}
function bindCheckout(){
  const form=$('#checkout-form');if(!form)return;
  if(current)form.elements.fullname.value=current.name;
  bind(form,async(d,f)=>{
    if(!current){notify('#checkout-message','Для покупки войдите в аккаунт через кнопку «ВОЙТИ».',true);return;}
    const r=await api('order','POST',d);f.reset();await renderCart();notify('#checkout-message',r.message);notify('#cart-message',r.message);
  },'#checkout-message');
}
function renderAuth(mode='login',email='',message=''){
  const root=$('#account-content');
  const isReg=mode==='register';
  root.innerHTML=`<h1 class="section__title">ЛИЧНЫЙ КАБИНЕТ</h1><form id="auth-form" class="form-card auth-card" action="/api/${mode}" method="post"><h2 class="form-card__title">${isReg?'Регистрация':'Вход в аккаунт'}</h2>${isReg?field('name','Имя *','text','','minlength="3" maxlength="80" autocomplete="name"'):''}${field('email','E-mail *','email',email,'autocomplete="email"')}${field('password','Пароль *','password','','minlength="8" maxlength="128" autocomplete="'+(isReg?'new-password':'current-password')+'"')}${isReg?field('confirm_password','Повторите пароль *','password','','minlength="8" autocomplete="new-password"')+'<label class="form-group form-group_checkbox"><input name="agree" type="checkbox" required> Согласен с <a href="privacy.html" target="_blank">политикой обработки данных</a></label>':'<label class="form-group form-group_checkbox"><input name="remember" type="checkbox"> Запомнить меня</label>'}${button(isReg?'Зарегистрироваться':'Войти')}${notice('auth-message')}<p class="auth-switch">${isReg?'Уже есть аккаунт?':'Нет аккаунта?'} <button id="switch-auth" class="text-button" type="button">${isReg?'Войти':'Зарегистрироваться'}</button></p></form>`;
  if(message)notify('#auth-message',message);
  $('#switch-auth').onclick=()=>renderAuth(isReg?'login':'register',$('#auth-form').elements.email.value);
  bind($('#auth-form'),async d=>{
    if(isReg){
      if(d.password!==d.confirm_password)throw new Error('Пароли не совпадают.');
      const r=await api('register','POST',d);renderAuth('login',r.email,r.message);
    }else{
      const r=await api('login','POST',d);current=r.user;userNav();await renderAccount(r.message);
    }
  },'#auth-message');
}
async function renderAccount(message=''){
  const root=$('#account-content');if(!root)return;
  if(!current){renderAuth();return;}
  const [profile,feedback,actions]=await Promise.all([api('profile'),api('feedback'),api('actions')]);
  current=profile.user;userNav();
  const admin=current.role==='admin';
  root.innerHTML=`<div class="account-heading"><h1 class="section__title">ЛИЧНЫЙ КАБИНЕТ</h1><button id="logout" type="button" class="button button_secondary">Выйти</button></div><p class="page-subtitle">Здравствуйте, ${e(current.name)}! ${admin?'Администратор':'Покупатель'}</p>${notice('account-message')}<div class="account-grid"><form class="form-card" id="profile-form"><h2 class="form-card__title">Мой профиль</h2>${field('name','Имя','text',current.name,'minlength="3"')}${field('email','Email','email',current.email)}${button('Сохранить профиль')}${notice('profile-message')}</form><form class="form-card" id="password-form"><h2 class="form-card__title">Смена пароля</h2>${field('old_password','Текущий пароль','password','','autocomplete="current-password"')}${field('password','Новый пароль','password','','minlength="8" autocomplete="new-password"')}${field('confirm_password','Повторите пароль','password','','minlength="8" autocomplete="new-password"')}${button('Изменить пароль')}${notice('password-message')}</form></div>
  <div class="account-section"><h2 class="section__title">${admin?'ВСЕ ОТЗЫВЫ И ОБРАЩЕНИЯ':'МОИ ОТЗЫВЫ И ОБРАЩЕНИЯ'}</h2>${notice('moderation-message')}<div id="account-feedback">${feedback.feedback.map(x=>reviewCard(x,admin)).join('')||'<p>Пока нет отзывов и обращений.</p>'}</div></div>
  <div class="account-section"><h2 class="section__title">ИСТОРИЯ ЗАКАЗОВ</h2>${profile.orders.map(o=>`<article class="review-card"><strong>Заказ №${o.id} · ${money(o.total)}</strong><p class="muted">${e(o.created_at)}</p><ul class="styled-list">${o.items.map(i=>`<li>${e(i.product_name)} — ${i.quantity} шт. × ${money(i.price)}</li>`).join('')}</ul></article>`).join('')||'<p>Заказов пока нет.</p>'}</div>
  <div class="account-grid"><div class="info-box"><h2 class="info-box__title">Недавно просмотренные товары</h2>${profile.recent.map(p=>`<p><a href="product.html?id=${p.id}">${e(p.name)}</a></p>`).join('')||'<p>Пока нет.</p>'}</div><div class="info-box"><h2 class="info-box__title">История поиска</h2>${profile.search_history.map(q=>`<p><a href="catalog.html?q=${encodeURIComponent(q)}">${e(q)}</a></p>`).join('')||'<p>Пока нет.</p>'}</div></div>
  <div class="account-section"><h2 class="section__title">ЖУРНАЛ ДЕЙСТВИЙ</h2><div class="table-wrapper"><table class="data-table"><thead><tr><th>Действие</th><th>Страница</th><th>Дата</th></tr></thead><tbody>${actions.actions.map(a=>`<tr><td>${e(a.action)}</td><td>${e(a.page)}</td><td>${e(a.created_at)}</td></tr>`).join('')}</tbody></table></div></div>
  ${admin?'<div class="account-section"><h2 class="section__title">УПРАВЛЕНИЕ ТОВАРАМИ</h2><div id="admin-products"></div></div><div class="account-section"><h2 class="section__title">ПОЛЬЗОВАТЕЛИ</h2><div id="admin-users"></div></div>':''}`;
  if(message)notify('#account-message',message);
  $('#logout').onclick=async()=>{try{await api('logout','POST');current=null;userNav();renderAuth('login','','Вы вышли из аккаунта.');}catch(err){notify('#account-message',err.message,true);}};
  bind($('#profile-form'),async d=>{const r=await api('profile','PUT',d);await renderAccount(r.message);},'#profile-message');
  bind($('#password-form'),async(d,f)=>{if(d.password!==d.confirm_password)throw new Error('Пароли не совпадают.');const r=await api('password','POST',d);f.reset();notify('#password-message',r.message);},'#password-message');
  if(admin){
    root.querySelectorAll('[data-delete-review]').forEach(b=>b.onclick=async()=>{if(!confirm('Удалить отзыв или обращение?'))return;try{await api('admin/feedback/'+b.dataset.deleteReview,'DELETE');await renderAccount('Отзыв удалён.');}catch(err){notify('#moderation-message',err.message,true);}});
    root.querySelectorAll('[data-status]').forEach(s=>s.onchange=async()=>{try{await api('admin/feedback/'+s.dataset.status,'PUT',{status:s.value});notify('#moderation-message','Статус сохранён.');}catch(err){notify('#moderation-message',err.message,true);}});
    await Promise.all([renderAdminProducts(),renderAdminUsers()]);
  }
}
async function renderAdminProducts(message=''){
  const root=$('#admin-products'), r=await api('admin/products');
  const images=[...new Set(r.products.map(p=>p.image))];
  root.innerHTML=`${notice('admin-product-message')}<form class="form-card admin-form" id="admin-product-form"><h3 class="form-card__title" id="admin-form-title">Добавить товар</h3><input type="hidden" name="id">${field('name','Название')}${field('short_description','Краткое описание')}${field('description','Полное описание')}${field('price','Цена, ₽','number','','min="1"')}${field('available','Остаток, шт.','number','5','min="0"')}<label class="form-group">Категория<select class="form-input" name="category_id">${r.categories.map(c=>`<option value="${c.id}">${e(c.name)}</option>`).join('')}</select></label><label class="form-group">Фото<select name="image" class="form-input">${images.map(i=>`<option value="${e(i)}">${e(i)}</option>`).join('')}</select></label><div class="admin-inline">${button('Сохранить')}<button id="cancel-edit" class="button button_secondary" type="button">Очистить</button></div></form><div class="admin-inline"><label>Сортировка <select id="admin-sort" class="form-input"><option value="id">ID</option><option value="name">Название</option><option value="price">Цена</option><option value="available">Остаток</option></select></label></div><div class="table-wrapper"><table class="data-table"><thead><tr><th>Товар</th><th>Цена</th><th>Остаток</th><th>Статус</th><th>Действия</th></tr></thead><tbody id="admin-product-rows"></tbody></table></div>`;
  if(message)notify('#admin-product-message',message);
  const form=$('#admin-product-form');
  function table(){
    const key=$('#admin-sort').value;
    $('#admin-product-rows').innerHTML=[...r.products].sort((a,b)=>typeof a[key]==='number'?a[key]-b[key]:String(a[key]).localeCompare(String(b[key]))).map(p=>`<tr><td>${e(p.name)}</td><td>${money(p.price)}</td><td>${p.available}</td><td>${p.active?'В каталоге':'Скрыт'}</td><td><button data-edit="${p.id}" class="button button_secondary button_size_s">Изменить</button> ${p.active?`<button data-hide="${p.id}" class="button button_secondary button_size_s">Удалить</button>`:''}</td></tr>`).join('');
    root.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>{const p=r.products.find(x=>x.id==b.dataset.edit);for(const k of ['id','name','short_description','description','price','available','category_id','image'])form.elements[k].value=p[k];$('#admin-form-title').textContent='Редактирование товара #'+p.id;form.scrollIntoView({behavior:'smooth'});});
    root.querySelectorAll('[data-hide]').forEach(b=>b.onclick=async()=>{if(!confirm('Убрать товар из каталога?'))return;try{await api('admin/products/'+b.dataset.hide,'DELETE');await renderAdminProducts('Товар удалён из каталога.');}catch(err){notify('#admin-product-message',err.message,true);}});
  }
  table();$('#admin-sort').onchange=table;
  $('#cancel-edit').onclick=()=>{form.reset();form.elements.id.value='';$('#admin-form-title').textContent='Добавить товар';};
  bind(form,async d=>{const result=await api('admin/products'+(d.id?'/'+d.id:''),d.id?'PUT':'POST',d);await renderAdminProducts(result.message);},'#admin-product-message');
}
async function renderAdminUsers(message=''){
  const root=$('#admin-users'),r=await api('admin/users');
  root.innerHTML=`${notice('admin-user-message')}<div class="table-wrapper"><table class="data-table"><thead><tr><th>Имя</th><th>Email</th><th>Роль</th><th>Доступ</th><th></th></tr></thead><tbody>${r.users.map(u=>`<tr><td>${e(u.name)}</td><td>${e(u.email)}</td><td><select class="form-input" data-user-role="${u.id}" ${u.id===current.id?'disabled':''}><option value="user" ${u.role==='user'?'selected':''}>user</option><option value="admin" ${u.role==='admin'?'selected':''}>admin</option></select></td><td><select class="form-input" data-user-block="${u.id}" ${u.id===current.id?'disabled':''}><option value="0" ${u.blocked?'':'selected'}>Активен</option><option value="1" ${u.blocked?'selected':''}>Заблокирован</option></select></td><td>${u.id!==current.id?`<button data-save-user="${u.id}" class="button button_secondary button_size_s">Сохранить</button>`:'Текущий'}</td></tr>`).join('')}</tbody></table></div>`;
  if(message)notify('#admin-user-message',message);
  root.querySelectorAll('[data-save-user]').forEach(b=>b.onclick=async()=>{const id=b.dataset.saveUser;try{const result=await api('admin/users/'+id,'PUT',{role:root.querySelector('[data-user-role="'+id+'"]').value,blocked:root.querySelector('[data-user-block="'+id+'"]').value});await renderAdminUsers(result.message);}catch(err){notify('#admin-user-message',err.message,true);}});
}
function slider(){
  const img=$('#slide-image');if(!img)return;
  const slides=[{img:'pinkall.png',alt:'Девушка в розовом кардигане'},{img:'yellow.png',alt:'Летняя коллекция'},{img:'hoodies.png',alt:'Повседневная коллекция'}];
  let at=0;
  function show(n){at=n;img.src=slides[n].img;img.alt=slides[n].alt;document.querySelectorAll('[data-slide]').forEach(b=>{b.classList.toggle('active',Number(b.dataset.slide)===n);b.setAttribute('aria-pressed',String(Number(b.dataset.slide)===n));});}
  document.querySelectorAll('[data-slide]').forEach(b=>b.onclick=()=>show(Number(b.dataset.slide)));
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches)setInterval(()=>show((at+1)%3),6000);
}
document.addEventListener('DOMContentLoaded',async()=>{
  const burger=$('.burger'),nav=$('.nav');
  if(burger&&nav)burger.addEventListener('click',()=>burger.setAttribute('aria-expanded',String(nav.classList.toggle('nav_open'))));
  slider();
  try{
    const me=await api('me');current=me.user;userNav();
    const fb=$('#feedback-form');
    if(fb&&current){fb.elements.name.value=current.name;fb.elements.email.value=current.email;}
    bind(fb,async(d,f)=>{const r=await api('feedback','POST',d);f.reset();notify('#feedback-message',r.message);},'#feedback-message');
    bind($('#subscribe-form'),async(d,f)=>{const r=await api('subscribe','POST',d);f.reset();notify('#subscribe-message',r.message);},'#subscribe-message');
    bindCheckout();
    await Promise.all([renderCatalog(),renderProduct(),renderCart(),renderAccount()]);
  }catch(err){
    const p=document.createElement('p');p.className='notice notice_error';p.textContent='Не удалось подключиться к серверу: '+err.message+'. Запустите сайт через START.bat и обновите страницу.';$('.main').prepend(p);
  }
});
