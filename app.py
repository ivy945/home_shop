from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from functools import wraps

app = Flask(__name__)

# =========================
# CONFIG
# =========================
app.config['SECRET_KEY'] = 'super-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///homeshop.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


# =========================
# MODELS
# =========================
class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    cart_items = db.relationship('CartItem', backref='user', lazy=True, cascade='all, delete-orphan')
    orders = db.relationship('Order', backref='user', lazy=True, cascade='all, delete-orphan')


class Category(db.Model):
    __tablename__ = 'categories'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)

    products = db.relationship('Product', backref='category', lazy=True)


class Product(db.Model):
    __tablename__ = 'products'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    image_url = db.Column(db.String(500), default='https://via.placeholder.com/300')
    stock = db.Column(db.Integer, default=0)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class CartItem(db.Model):
    __tablename__ = 'cart_items'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)

    product = db.relationship('Product')


class Order(db.Model):
    __tablename__ = 'orders'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(50), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    items = db.relationship('OrderItem', backref='order', lazy=True, cascade='all, delete-orphan')


class OrderItem(db.Model):
    __tablename__ = 'order_items'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)

    product = db.relationship('Product')


# =========================
# DECORATORS
# =========================
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Пожалуйста, войдите')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Пожалуйста, войдите')
            return redirect(url_for('login'))
        user = User.query.get(session['user_id'])
        if not user or not user.is_admin:
            flash('Нет доступа')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function


# =========================
# MAIN PAGE
# =========================
@app.route('/')
def index():
    search_query = request.args.get('q', '').strip()
    category_id = request.args.get('category', '')
    sort_by = request.args.get('sort', 'name')

    query = Product.query

    if search_query:
        query = query.filter(
            db.or_(
                Product.name.ilike(f'%{search_query}%'),
                Product.description.ilike(f'%{search_query}%')
            )
        )

    if category_id and category_id.isdigit():
        query = query.filter(Product.category_id == int(category_id))

    if sort_by == 'price_asc':
        query = query.order_by(Product.price.asc())
    elif sort_by == 'price_desc':
        query = query.order_by(Product.price.desc())
    elif sort_by == 'newest':
        query = query.order_by(Product.created_at.desc())
    else:
        query = query.order_by(Product.name.asc())

    products = query.all()
    categories = Category.query.all()

    return render_template(
        'index.html',
        products=products,
        categories=categories,
        search_query=search_query,
        selected_category=category_id,
        sort_by=sort_by
    )


# =========================
# REGISTER
# =========================
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        password_confirm = request.form.get('password_confirm', '')

        if not username or not email or not password:
            flash('Заполните все поля')
            return redirect(url_for('register'))
        if password != password_confirm:
            flash('Пароли не совпадают')
            return redirect(url_for('register'))
        if User.query.filter_by(username=username).first():
            flash('Имя уже занято')
            return redirect(url_for('register'))
        if User.query.filter_by(email=email).first():
            flash('Email уже используется')
            return redirect(url_for('register'))

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password)
        )
        db.session.add(user)
        db.session.commit()
        flash('Регистрация успешна')
        return redirect(url_for('login'))

    return render_template('register.html')


# =========================
# LOGIN
# =========================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session['user_id'] = user.id
            session['username'] = user.username
            session['is_admin'] = user.is_admin
            flash(f'Добро пожаловать, {user.username}!')
            if user.is_admin:
                return redirect(url_for('admin'))
            return redirect(url_for('index'))
        flash('Неверный логин или пароль')

    return render_template('login.html')


# =========================
# LOGOUT
# =========================
@app.route('/logout')
def logout():
    session.clear()
    flash('Вы вышли из аккаунта')
    return redirect(url_for('index'))


# =========================
# PRODUCT DETAIL
# =========================
@app.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    return render_template('product_detail.html', product=product)


# =========================
# ADD TO CART
# =========================
@app.route('/add_to_cart/<int:product_id>')
@login_required
def add_to_cart(product_id):
    product = Product.query.get_or_404(product_id)
    if product.stock <= 0:
        flash('Товар отсутствует')
        return redirect(url_for('product_detail', product_id=product_id))

    cart_item = CartItem.query.filter_by(
        user_id=session['user_id'],
        product_id=product_id
    ).first()

    if cart_item:
        if cart_item.quantity < product.stock:
            cart_item.quantity += 1
            flash('Количество увеличено')
        else:
            flash('Достигнут максимум')
    else:
        cart_item = CartItem(
            user_id=session['user_id'],
            product_id=product_id,
            quantity=1
        )
        db.session.add(cart_item)
        flash('Товар добавлен в корзину')

    db.session.commit()
    return redirect(url_for('cart'))


# =========================
# CART
# =========================
@app.route('/cart')
@login_required
def cart():
    cart_items = CartItem.query.filter_by(user_id=session['user_id']).all()
    total = sum(item.product.price * item.quantity for item in cart_items)
    return render_template('cart.html', cart_items=cart_items, total=total)


# =========================
# UPDATE CART
# =========================
@app.route('/update_cart/<int:item_id>', methods=['POST'])
@login_required
def update_cart(item_id):
    cart_item = CartItem.query.get_or_404(item_id)
    if cart_item.user_id != session['user_id']:
        flash('Неавторизованный доступ')
        return redirect(url_for('cart'))

    action = request.form.get('action')

    if action == 'increase':
        if cart_item.quantity < cart_item.product.stock:
            cart_item.quantity += 1
            flash('Количество увеличено')
        else:
            flash('Недостаточно товара')
    elif action == 'decrease':
        if cart_item.quantity > 1:
            cart_item.quantity -= 1
            flash('Количество уменьшено')
        else:
            flash('Минимальное количество: 1')
    else:
        flash('Неизвестное действие')

    db.session.commit()
    return redirect(url_for('cart'))


# =========================
# REMOVE FROM CART
# =========================
@app.route('/remove_from_cart/<int:item_id>')
@login_required
def remove_from_cart(item_id):
    cart_item = CartItem.query.get_or_404(item_id)
    if cart_item.user_id != session['user_id']:
        flash('Неавторизованный доступ')
        return redirect(url_for('cart'))

    db.session.delete(cart_item)
    db.session.commit()
    flash('Товар удалён')
    return redirect(url_for('cart'))


# =========================
# CHECKOUT
# =========================
@app.route('/checkout')
@login_required
def checkout():
    cart_items = CartItem.query.filter_by(user_id=session['user_id']).all()
    if not cart_items:
        flash('Корзина пуста')
        return redirect(url_for('cart'))

    total = sum(item.product.price * item.quantity for item in cart_items)
    order = Order(
        user_id=session['user_id'],
        total_amount=total,
        status='processing'
    )
    db.session.add(order)

    for item in cart_items:
        if item.product.stock < item.quantity:
            flash(f'Недостаточно товара: {item.product.name}')
            return redirect(url_for('cart'))

        order_item = OrderItem(
            order=order,
            product_id=item.product_id,
            quantity=item.quantity,
            price=item.product.price
        )
        item.product.stock -= item.quantity
        db.session.add(order_item)
        db.session.delete(item)

    db.session.commit()
    flash('Заказ успешно оформлен')
    return redirect(url_for('orders'))


# =========================
# ORDERS
# =========================
@app.route('/orders')
@login_required
def orders():
    user_orders = Order.query.filter_by(user_id=session['user_id']).order_by(Order.created_at.desc()).all()
    return render_template('orders.html', orders=user_orders)


# =========================
# ADMIN PANEL
# =========================
@app.route('/admin')
@admin_required
def admin():
    products = Product.query.all()
    categories = Category.query.all()
    all_orders = Order.query.order_by(Order.created_at.desc()).all()
    users = User.query.all()
    return render_template(
        'admin.html',
        products=products,
        categories=categories,
        orders=all_orders,
        users=users
    )


# =========================
# ADD PRODUCT
# =========================
@app.route('/admin/product/add', methods=['POST'])
@admin_required
def add_product():
    try:
        product = Product(
            name=request.form.get('name'),
            description=request.form.get('description'),
            price=float(request.form.get('price')),
            category_id=int(request.form.get('category_id')),
            stock=int(request.form.get('stock')),
            image_url=request.form.get('image_url') or 'https://via.placeholder.com/300'
        )
        db.session.add(product)
        db.session.commit()
        flash('Товар добавлен')
    except Exception as e:
        db.session.rollback()
        flash(f'Ошибка: {e}')

    return redirect(url_for('admin'))


# =========================
# EDIT PRODUCT
# =========================
@app.route('/admin/product/edit/<int:product_id>', methods=['GET', 'POST'])
@admin_required
def edit_product(product_id):
    product = Product.query.get_or_404(product_id)
    categories = Category.query.all()

    if request.method == 'POST':
        try:
            product.name = request.form.get('name', product.name)
            product.description = request.form.get('description', product.description)
            product.price = float(request.form.get('price', product.price))
            product.category_id = int(request.form.get('category_id', product.category_id))
            product.stock = int(request.form.get('stock', product.stock))
            product.image_url = request.form.get('image_url') or 'https://via.placeholder.com/300'
            db.session.commit()
            flash(f'Товар "{product.name}" обновлён')
            return redirect(url_for('admin'))
        except Exception as e:
            db.session.rollback()
            flash(f'Ошибка: {e}')

    return render_template('edit_product.html', product=product, categories=categories)


# =========================
# DELETE PRODUCT
# =========================
@app.route('/admin/product/delete/<int:product_id>')
@admin_required
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    CartItem.query.filter_by(product_id=product_id).delete()
    OrderItem.query.filter_by(product_id=product_id).delete()
    db.session.delete(product)
    db.session.commit()
    flash('Товар удалён')
    return redirect(url_for('admin'))


# =========================
# UPDATE ORDER STATUS
# =========================
@app.route('/admin/order/status/<int:order_id>', methods=['POST'])
@admin_required
def update_order_status(order_id):
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get('status')
    allowed_statuses = ['pending', 'processing', 'shipped', 'delivered', 'cancelled']

    if new_status in allowed_statuses:
        order.status = new_status
        db.session.commit()
        flash('Статус обновлён')
    else:
        flash('Некорректный статус')

    return redirect(url_for('admin'))


# =========================
# INIT DATABASE
# =========================
def create_default_data():
    if Category.query.first():
        return

    categories = [
        Category(name='Кухня'),
        Category(name='Гостиная'),
        Category(name='Спальня'),
        Category(name='Ванная'),
        Category(name='Декор'),
    ]
    db.session.add_all(categories)

    admin_user = User(
        username='admin',
        email='admin@homeshop.ru',
        password_hash=generate_password_hash('admin123'),
        is_admin=True
    )
    db.session.add(admin_user)

    products = [
        Product(name='Набор посуды', description='Керамический набор', price=3500, stock=15, category_id=1),
        Product(name='Комбайн', description='Мощный комбайн', price=8900, stock=8, category_id=1),
        Product(name='Подушка', description='Мягкая подушка', price=1200, stock=25, category_id=2),
    ]
    db.session.add_all(products)
    db.session.commit()
    print('База данных заполнена')


# =========================
# START
# =========================
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        create_default_data()
    print('Сервер запущен:')
    print('http://127.0.0.1:5000')
    print('Админ: admin / admin123')
    app.run(debug=True)