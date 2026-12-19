from datetime import datetime, date
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class User(UserMixin, db.Model):
    starter_telegram_chat_id = db.Column(db.BigInteger, nullable=True)
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    device_info = db.Column(db.String(250), default="Неизвестное устройство")
    telegram_chat_id = db.Column(db.BigInteger, unique=True, nullable=True)
    transactions = db.relationship("Transaction", backref="author", lazy=True, cascade="all, delete-orphan")
    categories = db.relationship("Category", backref="owner", lazy=True, cascade="all, delete-orphan")
    goals = db.relationship("Goal", backref="owner", lazy=True, cascade="all, delete-orphan")
    subscriptions = db.relationship("Subscription", backref="owner", lazy=True, cascade="all, delete-orphan")
    debts = db.relationship("Debt", backref="owner", lazy=True, cascade="all, delete-orphan")

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    icon_type = db.Column(db.String(20), default="preset")
    icon_value = db.Column(db.String(500), default="bi-grid-fill")
    color = db.Column(db.String(30), default="primary")
    monthly_limit = db.Column(db.Float, default=0.0)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

class Goal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    target_amount = db.Column(db.Float, nullable=False)
    current_amount = db.Column(db.Float, default=0.0, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(50), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    date = db.Column(db.Date, nullable=False, default=date.today)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

class Subscription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    billing_date = db.Column(db.Date, nullable=False, default=date.today)
    icon_type = db.Column(db.String(20), default="preset")
    icon_value = db.Column(db.String(500), default="bi-play-btn-fill")
    color = db.Column(db.String(30), default="primary")
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

class Debt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    person_name = db.Column(db.String(150), nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    paid_amount = db.Column(db.Float, default=0.0, nullable=False)
    due_date = db.Column(db.Date, nullable=False, default=date.today)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)