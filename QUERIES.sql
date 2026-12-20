-- Остатки всех товаров, в том числе исходные 5 штук первого платья.
SELECT id, name, price, available, active FROM products ORDER BY id;

-- Первый товар до покупки: 5. После покупки четырёх: 1.
SELECT id, name, available FROM products WHERE id = 1;

-- В корзине (остаток от этого не меняется).
SELECT u.email, p.name, ci.quantity, p.available
FROM cart_items ci
JOIN users u ON u.id = ci.user_id
JOIN products p ON p.id = ci.product_id;

-- Аккаунты. Пароли в открытом виде отсутствуют.
SELECT id, name, email, role, created_at, last_login, blocked FROM users;

-- Покупки и позиции заказов.
SELECT o.id, u.email, o.total, o.created_at, oi.product_name,
       oi.quantity, oi.price
FROM orders o
JOIN users u ON u.id = o.user_id
JOIN order_items oi ON oi.order_id = o.id
ORDER BY o.id DESC;

-- Отзывы и обращения.
SELECT f.id, COALESCE(u.name, f.contact_name) AS author,
       p.name AS product, f.subject, f.message, f.rating, f.status, f.created_at
FROM feedback f
LEFT JOIN users u ON u.id = f.user_id
LEFT JOIN products p ON p.id = f.product_id
ORDER BY f.id DESC;

-- Действия пользователей.
SELECT u.email, a.action, a.page, a.created_at
FROM user_actions a JOIN users u ON u.id = a.user_id
ORDER BY a.id DESC;

-- Проверка целостности.
PRAGMA integrity_check;
PRAGMA foreign_key_check;
