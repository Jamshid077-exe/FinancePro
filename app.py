import csv
from datetime import date, datetime, timedelta
import io
import os
import re
from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from markupsafe import Markup
from sqlalchemy import text
from werkzeug.security import check_password_hash, generate_password_hash

# Импортируем модели БД и словари из новых файлов
from models import db, User, Category, Goal, Transaction, Subscription, Debt
from translations import DEFAULT_CATEGORIES, CAT_NAME_UZ, PRESET_ICONS, TRANSLATIONS

MIN_PASSWORD_LENGTH = 8
LATIN_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


def is_password_hashed(pw: str) -> bool:
    return isinstance(pw, str) and (pw.startswith("pbkdf2:") or pw.startswith("scrypt:"))


def verify_and_upgrade_password(user, plain_password: str) -> bool:
    if not user or not plain_password:
        return False
    if is_password_hashed(user.password):
        return check_password_hash(user.password, plain_password)
    if user.password == plain_password:
        user.password = generate_password_hash(plain_password)
        db.session.commit()
        return True
    return False


app = Flask(__name__)
app.config["SECRET_KEY"] = "super-secret-key-for-university-project"

# Карта цветов Bootstrap в HEX
COLOR_MAP = {
    "primary": "#6366f1",
    "success": "#10b981",
    "danger": "#f43f5e",
    "warning": "#f59e0b",
    "info": "#06b6d4",
    "secondary": "#64748b",
    "purple": "#a855f7",
    "pink": "#ec4899",
}


def render_cat_icon(icon_type, icon_value, color="primary"):
    hex_color = COLOR_MAP.get(color, color if str(color).startswith("#") else "#6366f1")

    box_style = (
        f"width: 40px; height: 40px; min-width: 40px; border-radius: 12px; "
        f"display: inline-flex; align-items: center; justify-content: center; "
        f"background: {hex_color}22; color: {hex_color}; "
        f"border: 1px solid {hex_color}44; font-size: 1.15rem; margin-right: 12px;"
    )

    if icon_type == "url" and icon_value:
        return Markup(
            f'<span style="{box_style}">'
            f'<img src="{icon_value}" style="width: 22px; height: 22px; object-fit: contain; border-radius: 4px;">'
            f"</span>"
        )

    icon_cls = icon_value if str(icon_value).startswith("bi-") else f"bi-{icon_value or 'tag-fill'}"
    return Markup(f'<span style="{box_style}"><i class="bi {icon_cls}"></i></span>')


app.jinja_env.globals.update(render_cat_icon=render_cat_icon)

basedir = os.path.abspath(os.path.dirname(__file__))
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(basedir, "finance_v4.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)
login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.init_app(app)


def parse_user_date(date_str):
    if not date_str:
        return date.today()
    s = date_str.strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError("Неверный формат даты")


@app.template_filter("space_format")
def space_format(value):
    try:
        num = float(value)
        if num.is_integer():
            return "{:,.0f}".format(num).replace(",", " ")
        return "{:,.2f}".format(num).replace(",", " ")
    except (ValueError, TypeError):
        return value


@app.template_filter("tr_cat")
def tr_cat(name):
    lang = session.get("lang", "ru")
    if lang == "uz":
        return CAT_NAME_UZ.get(name, name)
    return name


@app.template_filter("add_days")
def add_days_filter(d, days=30):
    if not d:
        return ""
    return (d + timedelta(days=days)).strftime("%d.%m.%Y")


@app.context_processor
def inject_translations():
    lang = session.get("lang", "ru")
    current_tr = TRANSLATIONS.get(lang) or TRANSLATIONS.get("ru", {})
    return dict(lang=lang, tr=current_tr)


@app.route("/set_lang/<lang_code>")
def set_lang(lang_code):
    if lang_code in ["ru", "uz"]:
        session["lang"] = lang_code
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/toggle_version")
@login_required
def toggle_version():
    current_ver = session.get("site_version", "desktop")
    session["site_version"] = "mobile" if current_ver == "desktop" else "desktop"
    return redirect(request.referrer or url_for("dashboard"))


def ensure_user_categories(user):
    existing_map = {c.name.lower(): c for c in user.categories}
    added_or_updated = False

    for item in DEFAULT_CATEGORIES:
        cname_lower = item["name"].lower()
        if cname_lower not in existing_map:
            db.session.add(
                Category(
                    name=item["name"],
                    icon_type="preset",
                    icon_value=item["icon"],
                    color=item["color"],
                    monthly_limit=0.0,
                    user_id=user.id,
                )
            )
            added_or_updated = True
        else:
            cat_obj = existing_map[cname_lower]
            if not cat_obj.icon_value or cat_obj.icon_value == "bi-tag-fill":
                cat_obj.icon_type = "preset"
                cat_obj.icon_value = item["icon"]
                cat_obj.color = item["color"]
                added_or_updated = True

    if added_or_updated:
        db.session.commit()


def auto_migrate_db():
    migrations = [
        "ALTER TABLE user ADD COLUMN created_at DATETIME",
        "ALTER TABLE user ADD COLUMN device_info VARCHAR(250) DEFAULT 'Неизвестное устройство'",
        "ALTER TABLE user ADD COLUMN telegram_chat_id BIGINT",
        "ALTER TABLE user ADD COLUMN starter_telegram_chat_id BIGINT",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_user_tg_chat_id ON user(telegram_chat_id)",
        "ALTER TABLE category ADD COLUMN icon_type VARCHAR(20) DEFAULT 'preset'",
        "ALTER TABLE category ADD COLUMN icon_value VARCHAR(500) DEFAULT 'bi-grid-fill'",
        "ALTER TABLE category ADD COLUMN color VARCHAR(30) DEFAULT 'primary'",
        "ALTER TABLE category ADD COLUMN monthly_limit FLOAT DEFAULT 0.0",
    ]
    for query in migrations:
        try:
            db.session.execute(text(query))
            db.session.commit()
        except Exception:
            db.session.rollback()


with app.app_context():
    db.create_all()
    auto_migrate_db()

    admin_user = User.query.filter_by(username="Admin").first()
    if not admin_user:
        admin_user = User(
            username="Admin",
            password=generate_password_hash("adminadmin"),
            is_admin=True,
            device_info="Системный сервер",
        )
        db.session.add(admin_user)
    else:
        admin_user.is_admin = True
        if not is_password_hashed(admin_user.password):
            admin_user.password = generate_password_hash(admin_user.password)

    db.session.commit()


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        site_version = request.form.get("site_version", "desktop")

        user = User.query.filter(db.func.lower(User.username) == username.lower()).first() if username else None
        if user and verify_and_upgrade_password(user, password):
            session["site_version"] = site_version
            login_user(user)
            return redirect(url_for("dashboard"))
        else:
            flash("Неверный логин или пароль / Login yoki parol xato", "danger")

    return render_template("login.html", min_password_length=MIN_PASSWORD_LENGTH)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        site_version = request.form.get("site_version", "desktop")

        if not username:
            flash("Введите логин! / Loginni kiriting!", "danger")
            return redirect(url_for("register"))

        if not LATIN_USERNAME_RE.match(username):
            flash(
                "Логин может содержать только латинские буквы (A-Z, a-z), цифры и _! / Login faqat lotin harflari, raqamlar va _ dan iborat bo'lishi kerak!",
                "danger",
            )
            return redirect(url_for("register"))

        if username.lower() == "admin":
            flash("Регистрация под именем Admin запрещена!", "danger")
            return redirect(url_for("register"))

        if len(password) < MIN_PASSWORD_LENGTH:
            flash(
                f"Пароль должен содержать минимум {MIN_PASSWORD_LENGTH} символов! / Parol kamida {MIN_PASSWORD_LENGTH} ta belgidan iborat bo'lishi kerak!",
                "danger",
            )
            return redirect(url_for("register"))

        user_exists = User.query.filter(db.func.lower(User.username) == username.lower()).first()
        if user_exists:
            flash("Такое имя пользователя уже занято!", "danger")
            return redirect(url_for("register"))

        ua = request.user_agent
        platform = ua.platform or "ПК/Другое"
        browser = ua.browser or "Браузер"
        device_string = f"{platform.capitalize()} ({browser.capitalize()})"

        new_user = User(
            username=username,
            password=generate_password_hash(password),
            is_admin=False,
            device_info=device_string,
        )
        db.session.add(new_user)
        db.session.commit()

        ensure_user_categories(new_user)
        session["site_version"] = site_version
        login_user(new_user)
        return redirect(url_for("dashboard"))

    return render_template("login.html", register_mode=True, min_password_length=MIN_PASSWORD_LENGTH)


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


@app.route("/category/add", methods=["POST"])
@login_required
def add_category():
    cat_name = request.form.get("category_name", "").strip()
    icon_mode = request.form.get("icon_mode", "preset")
    preset_icon = request.form.get("preset_icon", "bi-grid-fill")
    custom_url = request.form.get("custom_url", "").strip()
    color = request.form.get("color", "primary")
    limit_str = request.form.get("monthly_limit", "0").strip()

    try:
        monthly_limit = float(limit_str.replace(" ", "").replace(",", ".")) if limit_str else 0.0
        if monthly_limit < 0:
            monthly_limit = 0.0
    except ValueError:
        monthly_limit = 0.0

    if not cat_name:
        flash("Название категории не может быть пустым!", "danger")
        return redirect(url_for("dashboard", tab="more", sub="categories"))

    exists = Category.query.filter(
        Category.user_id == current_user.id,
        db.func.lower(Category.name) == cat_name.lower(),
    ).first()

    if exists:
        flash("Такая категория уже существует!", "warning")
    else:
        icon_type = "url" if (icon_mode == "url" and custom_url) else "preset"
        icon_value = custom_url if icon_type == "url" else preset_icon

        new_cat = Category(
            name=cat_name,
            icon_type=icon_type,
            icon_value=icon_value,
            color=color,
            monthly_limit=monthly_limit,
            user_id=current_user.id,
        )
        db.session.add(new_cat)
        db.session.commit()
        flash(f"Категория «{cat_name}» успешно создана!", "success")

    return redirect(url_for("dashboard", tab="more", sub="categories"))


@app.route("/category/edit/<int:cat_id>", methods=["POST"])
@login_required
def edit_category(cat_id):
    cat = db.session.get(Category, cat_id)
    if not cat or cat.user_id != current_user.id:
        flash("Категория не найдена.", "danger")
        return redirect(url_for("dashboard", tab="more", sub="categories"))

    old_name = cat.name
    new_name = request.form.get("category_name", "").strip()
    icon_mode = request.form.get("icon_mode", "preset")
    preset_icon = request.form.get("preset_icon", "bi-grid-fill")
    custom_url = request.form.get("custom_url", "").strip()
    color = request.form.get("color", "primary")
    limit_str = request.form.get("monthly_limit", "0").strip()

    try:
        monthly_limit = float(limit_str.replace(" ", "").replace(",", ".")) if limit_str else 0.0
        if monthly_limit < 0:
            monthly_limit = 0.0
    except ValueError:
        monthly_limit = 0.0

    if new_name:
        cat.name = new_name
        if old_name != new_name:
            Transaction.query.filter_by(user_id=current_user.id, category=old_name).update({"category": new_name})

    if icon_mode == "url" and custom_url:
        cat.icon_type = "url"
        cat.icon_value = custom_url
    else:
        cat.icon_type = "preset"
        cat.icon_value = preset_icon

    cat.color = color
    cat.monthly_limit = monthly_limit
    db.session.commit()
    flash(f"Настройки категории «{cat.name}» обновлены!", "success")
    return redirect(url_for("dashboard", tab="more", sub="categories"))


@app.route("/category/delete/<int:cat_id>", methods=["POST"])
@login_required
def delete_category(cat_id):
    cat = db.session.get(Category, cat_id)
    if cat and cat.user_id == current_user.id:
        db.session.delete(cat)
        db.session.commit()
        flash(f"Категория «{cat.name}» удалена.", "info")
    return redirect(url_for("dashboard", tab="more", sub="categories"))


@app.route("/subscription/add", methods=["POST"])
@login_required
def add_subscription():
    title = request.form.get("title", "").strip()
    amount_str = request.form.get("amount", "0")
    date_str = request.form.get("billing_date", "")
    icon_mode = request.form.get("icon_mode", "preset")
    preset_icon = request.form.get("preset_icon", "bi-play-btn-fill")
    custom_url = request.form.get("custom_url", "").strip()
    color = request.form.get("color", "primary")

    try:
        amount = float(amount_str.replace(" ", "").replace(",", "."))
        if not title or amount <= 0:
            raise ValueError()
        b_date = parse_user_date(date_str)
        icon_type = "url" if (icon_mode == "url" and custom_url) else "preset"
        icon_value = custom_url if icon_type == "url" else preset_icon

        sub = Subscription(
            title=title,
            amount=amount,
            billing_date=b_date,
            icon_type=icon_type,
            icon_value=icon_value,
            color=color,
            user_id=current_user.id,
        )
        db.session.add(sub)
        db.session.commit()
        flash(f"Подписка «{title}» добавлена!", "success")
    except ValueError:
        flash("Проверьте корректность названия, суммы и даты!", "danger")

    return redirect(url_for("dashboard", tab="more", sub="subscriptions"))


@app.route("/subscription/pay/<int:sub_id>", methods=["POST"])
@login_required
def pay_subscription(sub_id):
    sub = db.session.get(Subscription, sub_id)
    if sub and sub.user_id == current_user.id:
        sub.billing_date = sub.billing_date + timedelta(days=30)
        db.session.commit()
        flash(
            f"Подписка «{sub.title}» оплачена! Следующий платеж: {sub.billing_date.strftime('%d.%m.%Y')}.",
            "success",
        )
    return redirect(request.referrer or url_for("dashboard", tab="more", sub="subscriptions"))


@app.route("/subscription/edit/<int:sub_id>", methods=["POST"])
@login_required
def edit_subscription(sub_id):
    sub = db.session.get(Subscription, sub_id)
    if not sub or sub.user_id != current_user.id:
        flash("Подписка не найдена.", "danger")
        return redirect(url_for("dashboard", tab="more", sub="subscriptions"))

    title = request.form.get("title", "").strip()
    amount_str = request.form.get("amount", "0")
    date_str = request.form.get("billing_date", "")
    icon_mode = request.form.get("icon_mode", "preset")
    preset_icon = request.form.get("preset_icon", "bi-play-btn-fill")
    custom_url = request.form.get("custom_url", "").strip()
    color = request.form.get("color", "primary")

    try:
        amount = float(amount_str.replace(" ", "").replace(",", "."))
        if not title or amount <= 0:
            raise ValueError()
        sub.title = title
        sub.amount = amount
        sub.billing_date = parse_user_date(date_str)
        if icon_mode == "url" and custom_url:
            sub.icon_type = "url"
            sub.icon_value = custom_url
        else:
            sub.icon_type = "preset"
            sub.icon_value = preset_icon
        sub.color = color
        db.session.commit()
        flash(f"Подписка «{sub.title}» обновлена!", "success")
    except ValueError:
        flash("Проверьте корректность данных!", "danger")

    return redirect(url_for("dashboard", tab="more", sub="subscriptions"))


@app.route("/subscription/delete/<int:sub_id>", methods=["POST"])
@login_required
def delete_subscription(sub_id):
    sub = db.session.get(Subscription, sub_id)
    if sub and sub.user_id == current_user.id:
        db.session.delete(sub)
        db.session.commit()
        flash("Подписка удалена.", "info")
    return redirect(url_for("dashboard", tab="more", sub="subscriptions"))


@app.route("/debt/add", methods=["POST"])
@login_required
def add_debt():
    person_name = request.form.get("person_name", "").strip()
    total_str = request.form.get("total_amount", "0")
    paid_str = request.form.get("paid_amount", "0")
    due_str = request.form.get("due_date", "")

    try:
        total_amount = float(total_str.replace(" ", "").replace(",", "."))
        paid_amount = float(paid_str.replace(" ", "").replace(",", ".")) if paid_str.strip() else 0.0
        if not person_name or total_amount <= 0 or paid_amount < 0:
            raise ValueError()
        due_date = parse_user_date(due_str)

        new_debt = Debt(
            person_name=person_name,
            total_amount=total_amount,
            paid_amount=paid_amount,
            due_date=due_date,
            user_id=current_user.id,
        )
        db.session.add(new_debt)
        db.session.commit()
        flash(f"Долг перед «{person_name}» добавлен!", "success")
    except ValueError:
        flash("Проверьте корректность имени, суммы и даты!", "danger")

    return redirect(url_for("dashboard", tab="more", sub="debts"))


@app.route("/debt/edit/<int:debt_id>", methods=["POST"])
@login_required
def edit_debt(debt_id):
    debt = db.session.get(Debt, debt_id)
    if not debt or debt.user_id != current_user.id:
        flash("Запись о долге не найдена.", "danger")
        return redirect(url_for("dashboard", tab="more", sub="debts"))

    action = request.form.get("action", "edit")
    try:
        if action == "deposit":
            add_str = request.form.get("add_amount", "0")
            add_val = float(add_str.replace(" ", "").replace(",", "."))
            if add_val <= 0:
                raise ValueError()
            debt.paid_amount += add_val
            flash(f"Внесено {space_format(add_val)} сум в счет долга ({debt.person_name})!", "success")
        else:
            person_name = request.form.get("person_name", "").strip()
            total_str = request.form.get("total_amount", "0")
            paid_str = request.form.get("paid_amount", "0")
            due_str = request.form.get("due_date", "")

            total_val = float(total_str.replace(" ", "").replace(",", "."))
            paid_val = float(paid_str.replace(" ", "").replace(",", "."))
            if not person_name or total_val <= 0 or paid_val < 0:
                raise ValueError()

            debt.person_name = person_name
            debt.total_amount = total_val
            debt.paid_amount = paid_val
            debt.due_date = parse_user_date(due_str)
            flash("Данные о долге обновлены!", "success")

        db.session.commit()
    except ValueError:
        flash("Введите корректные данные!", "danger")

    return redirect(url_for("dashboard", tab="more", sub="debts"))


@app.route("/debt/delete/<int:debt_id>", methods=["POST"])
@login_required
def delete_debt(debt_id):
    debt = db.session.get(Debt, debt_id)
    if debt and debt.user_id == current_user.id:
        db.session.delete(debt)
        db.session.commit()
        flash("Запись о долге удалена.", "info")
    return redirect(url_for("dashboard", tab="more", sub="debts"))


@app.route("/goal/add", methods=["POST"])
@login_required
def add_goal():
    title = request.form.get("title", "").strip()
    target_str = request.form.get("target_amount", "0")
    current_str = request.form.get("current_amount", "0")

    try:
        target_amount = float(target_str.replace(" ", "").replace(",", "."))
        current_amount = float(current_str.replace(" ", "").replace(",", ".")) if current_str.strip() else 0.0
        if not title or target_amount <= 0 or current_amount < 0:
            raise ValueError()

        new_goal = Goal(
            title=title,
            target_amount=target_amount,
            current_amount=current_amount,
            user_id=current_user.id,
        )
        db.session.add(new_goal)
        db.session.commit()
        flash(f"Цель «{title}» успешно добавлена!", "success")
    except ValueError:
        flash("Проверьте название и корректность сумм цели!", "danger")

    return redirect(url_for("dashboard", tab="goals"))


@app.route("/goal/edit/<int:goal_id>", methods=["POST"])
@login_required
def edit_goal(goal_id):
    goal = db.session.get(Goal, goal_id)
    if not goal or goal.user_id != current_user.id:
        flash("Цель не найдена.", "danger")
        return redirect(url_for("dashboard", tab="goals"))

    action = request.form.get("action", "edit")
    try:
        if action == "deposit":
            add_str = request.form.get("add_amount", "0")
            add_val = float(add_str.replace(" ", "").replace(",", "."))
            if add_val <= 0:
                raise ValueError()
            goal.current_amount += add_val
            flash(f"Копилка «{goal.title}» пополнена!", "success")
        else:
            title = request.form.get("title", "").strip()
            target_str = request.form.get("target_amount", "0")
            current_str = request.form.get("current_amount", "0")

            target_val = float(target_str.replace(" ", "").replace(",", "."))
            current_val = float(current_str.replace(" ", "").replace(",", "."))
            if not title or target_val <= 0 or current_val < 0:
                raise ValueError()

            goal.title = title
            goal.target_amount = target_val
            goal.current_amount = current_val
            flash(f"Цель «{goal.title}» успешно обновлена!", "success")

        db.session.commit()
    except ValueError:
        flash("Введите корректную сумму!", "danger")

    return redirect(url_for("dashboard", tab="goals"))


@app.route("/goal/delete/<int:goal_id>", methods=["POST"])
@login_required
def delete_goal(goal_id):
    goal = db.session.get(Goal, goal_id)
    if goal and goal.user_id == current_user.id:
        db.session.delete(goal)
        db.session.commit()
        flash("Цель удалена.", "info")
    return redirect(url_for("dashboard", tab="goals"))


@app.route("/export/csv")
@login_required
def export_csv():
    lang = session.get("lang", "ru")
    txs = (
        Transaction.query.filter_by(user_id=current_user.id)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .all()
    )

    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, delimiter=";")

    if lang == "uz":
        writer.writerow(["ID", "Sana", "Turi", "Kategoriya", "Summa (so'm)"])
    else:
        writer.writerow(["ID", "Дата", "Тип операции", "Категория", "Сумма (сум)"])

    for t in txs:
        t_type_display = ("Daromad" if t.type == "Доход" else "Xarajat") if lang == "uz" else t.type
        cat_display = CAT_NAME_UZ.get(t.category, t.category) if lang == "uz" else t.category
        writer.writerow([t.id, t.date.strftime("%d.%m.%Y"), t_type_display, cat_display, f"{t.amount:.0f}"])

    filename = f"finance_report_{date.today().strftime('%d_%m_%Y')}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def generate_smart_insights(all_txs, categories, goals, lang="ru"):
    insights = []
    today = date.today()
    first_this_month = today.replace(day=1)
    last_prev_month = first_this_month - timedelta(days=1)
    first_prev_month = last_prev_month.replace(day=1)

    this_month_exp = sum(t.amount for t in all_txs if t.type == "Расход" and t.date >= first_this_month)
    prev_month_exp = sum(
        t.amount for t in all_txs if t.type == "Расход" and first_prev_month <= t.date <= last_prev_month
    )

    if prev_month_exp > 0:
        diff_pct = ((this_month_exp - prev_month_exp) / prev_month_exp) * 100
        if diff_pct > 10:
            msg = (
                f"В этом месяце расходы выросли на {diff_pct:.0f}% по сравнению с прошлым."
                if lang == "ru"
                else f"Shu oyda xarajatlar o'tgan oyga nisbatan {diff_pct:.0f}% ga oshdi."
            )
            insights.append({"icon": "bi-graph-up-arrow", "color": "warning", "text": msg})
        elif diff_pct < -10:
            msg = (
                f"Отличная экономия! Расходы снизились на {abs(diff_pct):.0f}% по сравнению с прошлым месяцем."
                if lang == "ru"
                else f"Ajoyib tejamkorlik! Xarajatlar o'tgan oyga nisbatan {abs(diff_pct):.0f}% ga kamaydi."
            )
            insights.append({"icon": "bi-piggy-bank-fill", "color": "success", "text": msg})

    cat_exp = {}
    for t in all_txs:
        if t.type == "Расход" and t.date >= first_this_month:
            cat_exp[t.category] = cat_exp.get(t.category, 0.0) + t.amount

    if cat_exp and this_month_exp > 0:
        top_cat, top_val = max(cat_exp.items(), key=lambda x: x[1])
        share = (top_val / this_month_exp) * 100
        top_cat_disp = CAT_NAME_UZ.get(top_cat, top_cat) if lang == "uz" else top_cat
        msg = (
            f"Категория «{top_cat_disp}» занимает {share:.0f}% всех ваших трат в этом месяце ({space_format(top_val)} сум)."
            if lang == "ru"
            else f"«{top_cat_disp}» kategoriyasi shu oydagi xarajatlaringizning {share:.0f}% qismini tashkil qiladi ({space_format(top_val)} so'm)."
        )
        insights.append({"icon": "bi-pie-chart-fill", "color": "primary", "text": msg})

    exceeded_cats = []
    for c in categories:
        if (c.monthly_limit or 0) > 0:
            spent = cat_exp.get(c.name, 0.0)
            if spent > c.monthly_limit:
                exceeded_cats.append(CAT_NAME_UZ.get(c.name, c.name) if lang == "uz" else c.name)

    if exceeded_cats:
        cats_str = ", ".join(exceeded_cats)
        msg = (
            f"Внимание! Превышен месячный лимит по категориям: {cats_str}."
            if lang == "ru"
            else f"Diqqat! Quyidagi kategoriyalarda oylik limitdan oshdi: {cats_str}."
        )
        insights.append({"icon": "bi-exclamation-triangle-fill", "color": "danger", "text": msg})

    if goals:
        top_goal = max(goals, key=lambda g: (g.current_amount / g.target_amount) if g.target_amount > 0 else 0)
        pct = (top_goal.current_amount / top_goal.target_amount * 100) if top_goal.target_amount > 0 else 0
        msg = (
            f"По цели «{top_goal.title}» накоплено уже {pct:.1f}% ({space_format(top_goal.current_amount)} сум)."
            if lang == "ru"
            else f"«{top_goal.title}» maqsadi bo'yicha {pct:.1f}% yig'ildi ({space_format(top_goal.current_amount)} so'm)."
        )
        insights.append({"icon": "bi-trophy-fill", "color": "info", "text": msg})

    if not insights:
        msg = (
            "Добавляйте операции и устанавливайте месячные лимиты, чтобы получать персональную аналитику расходов!"
            if lang == "ru"
            else "Shaxsiy moliyaviy tahlillarni olish uchun operatsiyalar qo'shing va oylik limitlarni belgilang!"
        )
        insights.append({"icon": "bi-lightbulb-fill", "color": "primary", "text": msg})

    return insights[:3]


def build_daily_calendar_data(all_txs, lang="ru"):
    days_summary = {}
    txs_by_date = {}

    for t in all_txs:
        if not t.date:
            continue
        iso_key = t.date.isoformat()
        if iso_key not in days_summary:
            days_summary[iso_key] = {
                "income": 0.0,
                "expense": 0.0,
                "count": 0,
            }
        days_summary[iso_key]["count"] += 1
        if t.type == "Доход":
            days_summary[iso_key]["income"] += float(t.amount or 0.0)
        else:
            days_summary[iso_key]["expense"] += float(t.amount or 0.0)

        cat_disp = CAT_NAME_UZ.get(t.category, t.category) if lang == "uz" else t.category
        type_disp = ("Daromad" if t.type == "Доход" else "Xarajat") if lang == "uz" else t.type
        txs_by_date.setdefault(iso_key, []).append(
            {
                "id": t.id,
                "type": t.type,
                "type_label": type_disp,
                "category": cat_disp,
                "amount": float(t.amount or 0.0),
                "date_str": t.date.strftime("%d.%m.%Y"),
            }
        )

    for iso_key, info in days_summary.items():
        info["net"] = info["income"] - info["expense"]
        info["overspent"] = info["expense"] > info["income"]

    return days_summary, txs_by_date


@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    ensure_user_categories(current_user)
    site_version = session.get("site_version", "desktop")

    if request.method == "POST":
        t_type = request.form.get("type")
        category = request.form.get("category")
        amount_str = request.form.get("amount", "")
        date_str = request.form.get("date", "")

        try:
            clean_amount = amount_str.replace(" ", "").replace(",", ".")
            amount = float(clean_amount)
            if amount <= 0:
                raise ValueError()

            t_date = parse_user_date(date_str)

            new_t = Transaction(
                type=t_type,
                category=category,
                amount=amount,
                date=t_date,
                user_id=current_user.id,
            )
            db.session.add(new_t)
            db.session.commit()
            flash("Операция успешно добавлена!", "success")
        except ValueError:
            flash("Введите корректную сумму и дату (ДД.ММ.ГГГГ)!", "danger")

        return redirect(url_for("dashboard", tab="home"))

    period = request.args.get("period", "all")
    start_date_str = request.args.get("start_date", "")
    end_date_str = request.args.get("end_date", "")
    active_tab = request.args.get("tab", "home")
    active_sub = request.args.get("sub", "subscriptions")

    if active_tab == "operations":
        active_tab = "home"
    elif active_tab == "settings":
        active_tab = "more"

    search_q = request.args.get("q", "").strip()
    filter_type = request.args.get("filter_type", "all")
    sort_by = request.args.get("sort", "date_desc")

    today = date.today()
    first_day_this_month = today.replace(day=1)
    start_date = None
    end_date = None

    if period == "this_month":
        start_date = first_day_this_month
        end_date = today
    elif period == "last_month":
        last_day_prev_month = first_day_this_month - timedelta(days=1)
        start_date = last_day_prev_month.replace(day=1)
        end_date = last_day_prev_month
    elif period == "custom":
        try:
            if start_date_str:
                start_date = parse_user_date(start_date_str)
            if end_date_str:
                end_date = parse_user_date(end_date_str)
        except ValueError:
            flash("Неверный формат даты в фильтре! Используйте ДД.ММ.ГГГГ", "warning")

    all_user_transactions = Transaction.query.filter_by(user_id=current_user.id).all()
    total_balance = sum(t.amount if t.type == "Доход" else -t.amount for t in all_user_transactions)

    query = Transaction.query.filter_by(user_id=current_user.id)
    if start_date:
        query = query.filter(Transaction.date >= start_date)
    if end_date:
        query = query.filter(Transaction.date <= end_date)

    period_transactions = query.all()
    period_income = sum(t.amount for t in period_transactions if t.type == "Доход")
    period_expense = sum(t.amount for t in period_transactions if t.type == "Расход")

    if filter_type in ["Доход", "Расход"]:
        query = query.filter(Transaction.type == filter_type)
    if search_q:
        query = query.filter(Transaction.category.ilike(f"%{search_q}%"))

    if sort_by == "date_asc":
        query = query.order_by(Transaction.date.asc(), Transaction.id.asc())
    elif sort_by == "amount_desc":
        query = query.order_by(Transaction.amount.desc(), Transaction.date.desc())
    elif sort_by == "amount_asc":
        query = query.order_by(Transaction.amount.asc(), Transaction.date.desc())
    else:
        query = query.order_by(Transaction.date.desc(), Transaction.id.desc())

    filtered_transactions = query.all()

    this_month_cat_exp = {}
    for t in all_user_transactions:
        if t.type == "Расход" and t.date >= first_day_this_month:
            this_month_cat_exp[t.category] = this_month_cat_exp.get(t.category, 0.0) + t.amount

    user_categories = Category.query.filter_by(user_id=current_user.id).all()
    category_map = {c.name: c for c in user_categories}

    category_stats_map = {
        c.name: {
            "name": c.name,
            "count": 0,
            "income": 0.0,
            "expense": 0.0,
            "this_month_expense": this_month_cat_exp.get(c.name, 0.0),
            "monthly_limit": c.monthly_limit or 0.0,
            "icon_type": c.icon_type,
            "icon_value": c.icon_value,
            "color": c.color,
        }
        for c in user_categories
    }

    for t in period_transactions:
        if t.category not in category_stats_map:
            category_stats_map[t.category] = {
                "name": t.category,
                "count": 0,
                "income": 0.0,
                "expense": 0.0,
                "this_month_expense": this_month_cat_exp.get(t.category, 0.0),
                "monthly_limit": 0.0,
                "icon_type": "preset",
                "icon_value": "bi-grid-fill",
                "color": "secondary",
            }
        category_stats_map[t.category]["count"] += 1
        if t.type == "Доход":
            category_stats_map[t.category]["income"] += t.amount
        else:
            category_stats_map[t.category]["expense"] += t.amount

    category_stats = sorted(
        category_stats_map.values(),
        key=lambda x: (x["expense"] + x["income"], x["count"]),
        reverse=True,
    )

    lang = session.get("lang", "ru")

    expense_items = [
        (
            CAT_NAME_UZ.get(item["name"], item["name"]) if lang == "uz" else item["name"],
            round(item["expense"], 2),
        )
        for item in category_stats
        if item["expense"] > 0
    ]
    chart_labels = [x[0] for x in expense_items]
    chart_values = [x[1] for x in expense_items]

    calendar_days_summary, calendar_txs_by_date = build_daily_calendar_data(all_user_transactions, lang=lang)

    user_goals = Goal.query.filter_by(user_id=current_user.id).order_by(Goal.id.desc()).all()
    user_subscriptions = (
        Subscription.query.filter_by(user_id=current_user.id).order_by(Subscription.billing_date.asc()).all()
    )
    user_debts = Debt.query.filter_by(user_id=current_user.id).order_by(Debt.due_date.asc()).all()

    upcoming_subscriptions = []
    for sub in user_subscriptions:
        days_left = (sub.billing_date - today).days
        if days_left <= 3:
            upcoming_subscriptions.append({"sub": sub, "days_left": days_left})

    insights = generate_smart_insights(all_user_transactions, user_categories, user_goals, lang=lang)

    return render_template(
        "dashboard.html",
        transactions=filtered_transactions,
        balance=total_balance,
        period_income=period_income,
        period_expense=period_expense,
        total_income=period_income,
        total_expense=period_expense,
        chart_labels=chart_labels,
        chart_values=chart_values,
        calendar_days_summary=calendar_days_summary,
        calendar_txs_by_date=calendar_txs_by_date,
        categories=user_categories,
        category_map=category_map,
        category_stats=category_stats,
        preset_icons=PRESET_ICONS,
        goals=user_goals,
        subscriptions=user_subscriptions,
        upcoming_subscriptions=upcoming_subscriptions,
        debts=user_debts,
        insights=insights,
        current_period=period,
        start_date=start_date.strftime("%d.%m.%Y") if start_date else "",
        end_date=end_date.strftime("%d.%m.%Y") if end_date else "",
        today_str=today.strftime("%d.%m.%Y"),
        today_iso=today.isoformat(),
        active_tab=active_tab,
        active_sub=active_sub,
        search_q=search_q,
        filter_type=filter_type,
        sort_by=sort_by,
        site_version=site_version,
    )


@app.route("/transaction/edit/<int:t_id>", methods=["POST"])
@login_required
def edit_transaction(t_id):
    t = db.session.get(Transaction, t_id)
    if not t or t.user_id != current_user.id:
        flash("Запись не найдена.", "danger")
        return redirect(url_for("dashboard", tab="history"))

    t_type = request.form.get("type")
    category = request.form.get("category")
    amount_str = request.form.get("amount", "")
    date_str = request.form.get("date", "")

    try:
        clean_amount = amount_str.replace(" ", "").replace(",", ".")
        amount = float(clean_amount)
        if amount <= 0:
            raise ValueError()
        if date_str:
            t.date = parse_user_date(date_str)
        t.type = t_type
        t.category = category
        t.amount = amount
        db.session.commit()
        flash("Запись успешно обновлена!", "success")
    except ValueError:
        flash("Введите корректную сумму и дату!", "danger")

    return redirect(url_for("dashboard", tab="history"))


@app.route("/transaction/delete/<int:t_id>", methods=["POST"])
@login_required
def delete_transaction(t_id):
    t = db.session.get(Transaction, t_id)
    if t and t.user_id == current_user.id:
        db.session.delete(t)
        db.session.commit()
        flash("Запись удалена.", "info")
    return redirect(url_for("dashboard", tab="history"))


@app.route("/admin")
@login_required
def admin_panel():
    if not current_user.is_admin:
        flash("У вас нет прав администратора!", "danger")
        return redirect(url_for("dashboard"))
    all_users = User.query.all()
    return render_template("admin.html", users=all_users)


@app.route("/admin/change_password/<int:user_id>", methods=["POST"])
@login_required
def admin_change_password(user_id):
    if not current_user.is_admin:
        return redirect(url_for("dashboard"))
    target_user = db.session.get(User, user_id)
    new_password = request.form.get("new_password", "").strip()
    if target_user and new_password:
        target_user.password = generate_password_hash(new_password)
        db.session.commit()
        flash(f"Пароль для «{target_user.username}» изменен!", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/delete/<int:user_id>", methods=["POST"])
@login_required
def delete_user(user_id):
    if not current_user.is_admin:
        return redirect(url_for("dashboard"))
    user_to_delete = db.session.get(User, user_id)
    if user_to_delete and not user_to_delete.is_admin:
        Transaction.query.filter_by(user_id=user_to_delete.id).delete()
        Category.query.filter_by(user_id=user_to_delete.id).delete()
        Goal.query.filter_by(user_id=user_to_delete.id).delete()
        Subscription.query.filter_by(user_id=user_to_delete.id).delete()
        Debt.query.filter_by(user_id=user_to_delete.id).delete()
        db.session.delete(user_to_delete)
        db.session.commit()
        flash(f"Пользователь {user_to_delete.username} удален.", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/toggle_admin/<int:user_id>", methods=["POST"])
@login_required
def admin_toggle_role(user_id):
    if not current_user.is_admin:
        flash("У вас нет прав администратора!", "danger")
        return redirect(url_for("dashboard"))
    target_user = db.session.get(User, user_id)
    if not target_user:
        flash("Пользователь не найден.", "warning")
    elif target_user.username == "Admin":
        flash("Нельзя снять права с главного системного администратора (Admin)!", "danger")
    elif target_user.id == current_user.id:
        flash("Вы не можете снять права администратора сами с себя!", "warning")
    else:
        target_user.is_admin = not target_user.is_admin
        db.session.commit()
        flash(f"Права пользователя «{target_user.username}» изменены.", "success")
    return redirect(url_for("admin_panel"))


@app.route("/tg-webhook/<secret>", methods=["POST"])
def telegram_webhook(secret):
    from bot import BOT_TOKEN, process_telegram_update
    if secret != BOT_TOKEN.split(":")[0]:
        return "Forbidden", 403
    if request.headers.get("content-type") == "application/json":
        json_string = request.get_data().decode("utf-8")
        process_telegram_update(json_string)
        return "OK", 200
    return "Bad Request", 400


if __name__ == "__main__":
    app.run(debug=True)