import os
import re
from datetime import date, timedelta
import telebot
from telebot import apihelper, types
from werkzeug.security import generate_password_hash

from app import app, verify_and_upgrade_password
from models import db, User, Transaction, Category, Subscription
from translations import CAT_NAME_UZ

BOT_TOKEN = os.environ.get("BOT_TOKEN", "9012689498:AAHbNLfSUN1xDLdWq8vXyqr8gKehkqjG7cc")
MIN_PASSWORD_LEN = 8
MAX_TG_MSG_LEN = 3900

apihelper.CONNECT_TIMEOUT = 15
apihelper.READ_TIMEOUT = 15

apihelper.proxy = {
    "http": "http://proxy.server:3128",
    "https": "http://proxy.server:3128",
}
apihelper.RETRY_ON_ERROR = True

bot = telebot.TeleBot(BOT_TOKEN, threaded=False)
user_states = {}

TEXTS = {
    "ru": {
        "choose_lang": "🌐 <b>Выберите язык интерфейса / Interfeys tilini tanlang:</b>",
        "lang_set": "✅ Выбран русский язык.",
        "welcome_back": (
            "👋 С возвращением! Подключённые аккаунты: {names}\n\n"
            "Выберите действие в меню ниже или отправьте операцию текстом (например: <code>Такси 15000</code>)."
        ),
        "welcome_auth": (
            "👋 <b>Добро пожаловать в FinancePro Bot!</b>\n\n"
            "ℹ️ <i>Для создания аккаунта посетите сайт https://jamshid077.pythonanywhere.com/ "
            "и создайте новый аккаунт, после чего можно пользоваться этим Telegram-ботом.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🔑 <b>Если у вас уже есть аккаунт, напишите логин вашего аккаунта:</b>"
        ),
        "need_login": "Пожалуйста, войдите в аккаунт через команду /start.",
        "logout_done": (
            "Вы успешно отвязали аккаунт от этого чата (стартовая привязка для смены пароля сохранена). "
            "Для входа напишите /start."
        ),
        "logout_none": "Вы не были авторизованы. Напишите /start для входа.",
        "btn_balance": "💳 Баланс",
        "btn_expense": "🔴 Добавить расход",
        "btn_income": "🟢 Добавить доход",
        "btn_history": "📅 История и отчёты",
        "btn_subs": "🔄 Мои подписки",
        "btn_account": "⚙️ Аккаунт",
        "btn_change_pass": "🔐 Сменить пароль",
        "btn_change_lang": "🌐 Сменить язык (UZ)",
        "btn_cancel": "❌ Отмена",
        "btn_close": "❌ Закрыть",
        "btn_today": "📅 Сегодня ({d})",
        "btn_yesterday": "⏮ Вчера ({d})",
        "btn_manual_date": "✏️ Ввести дату",
        "btn_month": "📊 За текущий месяц",
        "btn_add_sub": "➕ Добавить подписку",
        "btn_pay_sub": "✅ Оплатить «{title}» (+30 дн.)",
        "action_cancelled": "Действие отменено.",
        "login_empty": "Логин не может быть пустым. Введите <b>логин</b>:",
        "enter_password": "Введите ваш <b>пароль</b>:",
        "auth_success": "✅ Аккаунт <b>{username}</b> успешно подключен к этому Telegram!",
        "auth_fail": "❌ Неверный логин или пароль.\nВведите <b>логин</b> снова:",
        "choose_cat_expense": "🔴 Выберите категорию расхода:",
        "choose_cat_income": "🟢 Выберите категорию дохода:",
        "other_cat": "Прочее",
        "enter_amount": "Категория: <b>{cat}</b>\n\nТеперь введите сумму операции в сумах (например: <code>15000</code>):",
        "invalid_amount": "Пожалуйста, введите корректное число для суммы:",
        "choose_tx_date": "📅 Выберите дату транзакции:",
        "enter_manual_date": "Введите дату в формате <b>ДД.ММ.ГГГГ</b> (например: <code>17.12.2026</code>):",
        "invalid_date": "Неверный формат даты. Введите в виде <b>ДД.ММ.ГГГГ</b> (например: <code>17.12.2026</code>):",
        "tx_saved": (
            "{icon} <b>Операция сохранена!</b>\n\n"
            "• <b>Тип:</b> {op_type}\n"
            "• <b>Категория:</b> {cat}\n"
            "• <b>Сумма:</b> {amount} сум\n"
            "• <b>Дата:</b> {dt}"
        ),
        "op_expense": "Расход",
        "op_income": "Доход",
        "balance_msg": "💳 <b>Доступный баланс:</b>\n💰 <code>{amount} сум</code>",
        "account_msg": "👤 <b>Аккаунт:</b> <code>{username}</code>\nДля отвязки используйте команду /logout.",
        "pass_title": "🔐 <b>Смена пароля для аккаунта {username}</b>\n\nВведите новый пароль (минимум {min_len} символов):",
        "pass_short": "❌ Пароль слишком короткий. Введите минимум <b>{min_len}</b> символов:",
        "pass_locked": (
            "🔒 <b>Смена пароля для аккаунта {username} недоступна из этого чата.</b>\n"
            "Изменить пароль можно только через тот Telegram-аккаунт, с которого аккаунт был привязан изначально."
        ),
        "pass_locked_alert": "Смена пароля доступна только из исходного чата привязки",
        "pass_updated": "✅ <b>Пароль для аккаунта {username} успешно обновлён!</b>",
        "choose_pass_user": "🔐 <b>Выберите аккаунт, для которого нужно сменить пароль:</b>",
        "account_not_linked": "Аккаунт не привязан к этому чату",
        "account_not_found": "❌ Аккаунт не найден. Войдите через /start.",
        "session_expired": "Сессия истекла. Начните заново с меню.",
        "choose_period": "📅 <b>Выберите период для просмотра доходов и расходов:</b>",
        "day_hist_title": "📅 <b>История за {dt}</b> (<code>{username}</code>)\n\n",
        "day_hist_empty": "За выбранный день операций не найдено.",
        "day_income": "🟢 Доходы: <code>+{amount} сум</code>",
        "day_expense": "🔴 Расходы: <code>-{amount} сум</code>",
        "day_net": "📊 Итог за день: <code>{sign}{amount} сум</code>",
        "month_title": "📊 <b>Статистика за текущий месяц</b>",
        "month_period": "🗓 Период: <code>{period}</code>",
        "month_meta": "👤 Аккаунт: <code>{username}</code> | Операций: <b>{count}</b>\n",
        "month_empty": "За текущий месяц операций пока нет.",
        "month_balance": "⚖️ Баланс за месяц: <code>{sign}{amount} сум</code>",
        "month_exp_cats": "\n<b>🏷 Расходы по категориям:</b>",
        "month_inc_cats": "\n<b>💰 Доходы по категориям:</b>",
        "month_tx_list": "\n━━━━━━━━━━━━━━━━━━━━\n<b>📜 Список операций за месяц:</b>",
        "subs_title": "🔄 <b>Мои подписки</b>",
        "subs_meta": "👤 Аккаунт: <code>{username}</code> (синхронизировано с сайтом)\n",
        "subs_empty": "Подписок пока нет. Нажмите <b>«➕ Добавить подписку»</b>, чтобы создать первую.",
        "subs_due_today": " — <b>списание сегодня!</b>",
        "subs_due_days": " — <b>через {days} дн.</b>",
        "subs_line_dates": "   📅 Списание: <code>{b_date}</code> | След.: <code>{n_date}</code>",
        "sub_enter_title": "➕ <b>Новая подписка</b>\n\nВведите название подписки (например: <code>Netflix</code>):",
        "sub_title_empty": "Название не может быть пустым. Введите название подписки:",
        "sub_enter_amount": "Подписка: <b>{title}</b>\nВведите сумму подписки в сумах (например: <code>45000</code>):",
        "sub_invalid_amount": "Пожалуйста, введите корректную сумму подписки:",
        "sub_choose_date": "📅 Выберите дату списания подписки:",
        "sub_enter_manual_date": "Введите дату списания в формате <b>ДД.ММ.ГГГГ</b> (например: <code>17.12.2026</code>):",
        "sub_saved": (
            "✅ <b>Подписка сохранена и синхронизирована с сайтом!</b>\n\n"
            "• <b>Название:</b> {title}\n"
            "• <b>Сумма:</b> {amount} сум\n"
            "• <b>Дата списания:</b> {b_date}\n"
            "• <b>Следующий платёж:</b> {n_date}"
        ),
        "sub_not_found": "Подписка не найдена",
        "sub_paid_toast": "Оплачено! След. платёж: {dt}",
        "sub_paid_msg": "✅ Подписка <b>{title}</b> продлена. Следующая дата списания: <code>{dt}</code>.",
        "fallback_hint": "Воспользуйтесь кнопками меню внизу или напишите операцию текстом (например: <code>Такси 15000</code>).",
    },
    "uz": {
        "choose_lang": "🌐 <b>Interfeys tilini tanlang / Выберите язык интерфейса:</b>",
        "lang_set": "✅ O‘zbek tili tanlandi.",
        "welcome_back": (
            "👋 Qaytganingiz bilan! Ulangan akkauntlar: {names}\n\n"
            "Pastdagi menyudan amal tanlang yoki operatsiyani matn ko‘rinishida yuboring (masalan: <code>Taksi 15000</code>)."
        ),
        "welcome_auth": (
            "👋 <b>FinancePro Bot'ga xush kelibsiz!</b>\n\n"
            "ℹ️ <i>Hisob yaratish uchun https://jamshid077.pythonanywhere.com/ saytiga kiring "
            "va yangi akkaunt yarating, shundan so‘ng ushbu Telegram-botdan foydalanishingiz mumkin.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🔑 <b>Agar sizda akkaunt mavjud bo‘lsa, akkauntingiz loginini yozing:</b>"
        ),
        "need_login": "Iltimos, /start buyrug‘i orqali akkauntga kiring.",
        "logout_done": (
            "Akkaunt ushbu chatdan muvaffaqiyatli uzildi (parolni o‘zgartirish uchun boshlang‘ich ulanish saqlandi). "
            "Qayta kirish uchun /start yozing."
        ),
        "logout_none": "Siz avtorizatsiyadan o‘tmagansiz. Kirish uchun /start yozing.",
        "btn_balance": "💳 Balans",
        "btn_expense": "🔴 Chiqim qo‘shish",
        "btn_income": "🟢 Kirim qo‘shish",
        "btn_history": "📅 Tarix va hisobot",
        "btn_subs": "🔄 Obunalarim",
        "btn_account": "⚙️ Hisob",
        "btn_change_pass": "🔐 Parolni o‘zgartirish",
        "btn_change_lang": "🌐 Tilni o‘zgartirish (RU)",
        "btn_cancel": "❌ Bekor qilish",
        "btn_close": "❌ Yopish",
        "btn_today": "📅 Bugun ({d})",
        "btn_yesterday": "⏮ Kecha ({d})",
        "btn_manual_date": "✏️ Sanani kiritish",
        "btn_month": "📊 Joriy oy bo‘yicha",
        "btn_add_sub": "➕ Obuna qo‘shish",
        "btn_pay_sub": "✅ «{title}»ni to‘lash (+30 kun)",
        "action_cancelled": "Amal bekor qilindi.",
        "login_empty": "Login bo‘sh bo‘lishi mumkin emas. <b>Loginni</b> kiriting:",
        "enter_password": "<b>Parolingizni</b> kiriting:",
        "auth_success": "✅ <b>{username}</b> akkaunti ushbu Telegram'ga muvaffaqiyatli ulandi!",
        "auth_fail": "❌ Login yoki parol noto‘g‘ri.\n<b>Loginni</b> qayta kiriting:",
        "choose_cat_expense": "🔴 Chiqim kategoriyasini tanlang:",
        "choose_cat_income": "🟢 Kirim kategoriyasini tanlang:",
        "other_cat": "Boshqa",
        "enter_amount": "Kategoriya: <b>{cat}</b>\n\nEndi operatsiya summasini so‘mda kiriting (masalan: <code>15000</code>):",
        "invalid_amount": "Iltimos, summa uchun to‘g‘ri son kiriting:",
        "choose_tx_date": "📅 Tranzaksiya sanasini tanlang:",
        "enter_manual_date": "Sanani <b>KK.OO.YYYY</b> formatida kiriting (masalan: <code>17.12.2026</code>):",
        "invalid_date": "Sana formati noto‘g‘ri. <b>KK.OO.YYYY</b> ko‘rinishida kiriting (masalan: <code>17.12.2026</code>):",
        "tx_saved": (
            "{icon} <b>Operatsiya saqlandi!</b>\n\n"
            "• <b>Turi:</b> {op_type}\n"
            "• <b>Kategoriya:</b> {cat}\n"
            "• <b>Summa:</b> {amount} so‘m\n"
            "• <b>Sana:</b> {dt}"
        ),
        "op_expense": "Chiqim",
        "op_income": "Kirim",
        "balance_msg": "💳 <b>Joriy balans:</b>\n💰 <code>{amount} so‘m</code>",
        "account_msg": "👤 <b>Hisob:</b> <code>{username}</code>\nUzish uchun /logout buyrug‘idan foydalaning.",
        "pass_title": "🔐 <b>{username} akkaunti parolini o‘zgartirish</b>\n\nYangi parolni kiriting (kamida {min_len} ta belgi):",
        "pass_short": "❌ Parol juda qisqa. Kamida <b>{min_len}</b> ta belgi kiriting:",
        "pass_locked": (
            "🔒 <b>{username} akkaunti parolini ushbu chatdan o‘zgartirib bo‘lmaydi.</b>\n"
            "Parolni faqat akkaunt dastlab ulangan Telegram-chat orqali o‘zgartirish mumkin."
        ),
        "pass_locked_alert": "Parolni faqat dastlabki ulangan chat orqali o‘zgartirish mumkin",
        "pass_updated": "✅ <b>{username} akkaunti paroli muvaffaqiyatli yangilandi!</b>",
        "choose_pass_user": "🔐 <b>Parolini o‘zgartirmoqchi bo‘lgan akkauntni tanlang:</b>",
        "account_not_linked": "Akkaunt ushbu chatga ulanmagan",
        "account_not_found": "❌ Akkaunt topilmadi. /start orqali kiring.",
        "session_expired": "Sessiya yakunlandi. Menyudan qaytadan boshlang.",
        "choose_period": "📅 <b>Kirim va chiqimlarni ko‘rish davrini tanlang:</b>",
        "day_hist_title": "📅 <b>{dt} sanasi uchun tarix</b> (<code>{username}</code>)\n\n",
        "day_hist_empty": "Tanlangan kun uchun operatsiyalar topilmadi.",
        "day_income": "🟢 Kirimlar: <code>+{amount} so‘m</code>",
        "day_expense": "🔴 Chiqimlar: <code>-{amount} so‘m</code>",
        "day_net": "📊 Kunlik yakun: <code>{sign}{amount} so‘m</code>",
        "month_title": "📊 <b>Joriy oy statistikasi</b>",
        "month_period": "🗓 Davr: <code>{period}</code>",
        "month_meta": "👤 Akkaunt: <code>{username}</code> | Operatsiyalar: <b>{count}</b>\n",
        "month_empty": "Joriy oy uchun hali operatsiyalar yo‘q.",
        "month_balance": "⚖️ Oylik balans: <code>{sign}{amount} so‘m</code>",
        "month_exp_cats": "\n<b>🏷 Kategoriyalar bo‘yicha chiqimlar:</b>",
        "month_inc_cats": "\n<b>💰 Kategoriyalar bo‘yicha kirimlar:</b>",
        "month_tx_list": "\n━━━━━━━━━━━━━━━━━━━━\n<b>📜 Oy davomidagi operatsiyalar ro‘yxati:</b>",
        "subs_title": "🔄 <b>Obunalarim</b>",
        "subs_meta": "👤 Akkaunt: <code>{username}</code> (sayt bilan sinxronlangan)\n",
        "subs_empty": "Obunalar hali yo‘q. Birinchisini yaratish uchun <b>«➕ Obuna qo‘shish»</b> tugmasini bosing.",
        "subs_due_today": " — <b>bugun yechiladi!</b>",
        "subs_due_days": " — <b>{days} kundan keyin</b>",
        "subs_line_dates": "   📅 Yechilish: <code>{b_date}</code> | Keyingi: <code>{n_date}</code>",
        "sub_enter_title": "➕ <b>Yangi obuna</b>\n\nObuna nomini kiriting (masalan: <code>Netflix</code>):",
        "sub_title_empty": "Nom bo‘sh bo‘lishi mumkin emas. Obuna nomini kiriting:",
        "sub_enter_amount": "Obuna: <b>{title}</b>\nObuna summasini so‘mda kiriting (masalan: <code>45000</code>):",
        "sub_invalid_amount": "Iltimos, obuna uchun to‘g‘ri summa kiriting:",
        "sub_choose_date": "📅 Obuna yechilish sanasini tanlang:",
        "sub_enter_manual_date": "Yechilish sanasini <b>KK.OO.YYYY</b> formatida kiriting (masalan: <code>17.12.2026</code>):",
        "sub_saved": (
            "✅ <b>Obuna saqlandi va sayt bilan sinxronlandi!</b>\n\n"
            "• <b>Nomi:</b> {title}\n"
            "• <b>Summa:</b> {amount} so‘m\n"
            "• <b>Yechilish sanasi:</b> {b_date}\n"
            "• <b>Keyingi to‘lov:</b> {n_date}"
        ),
        "sub_not_found": "Obuna topilmadi",
        "sub_paid_toast": "To‘landi! Keyingi to‘lov: {dt}",
        "sub_paid_msg": "✅ <b>{title}</b> obunasi uzaytirildi. Keyingi yechilish sanasi: <code>{dt}</code>.",
        "fallback_hint": "Pastdagi menyu tugmalaridan foydalaning yoki operatsiyani matn bilan yozing (masalan: <code>Taksi 15000</code>).",
    },
}


def get_lang(chat_id):
    state = user_states.get(chat_id)
    if state and state.get("lang") in ("ru", "uz"):
        return state["lang"]
    return None


def ensure_lang(chat_id):
    lang = get_lang(chat_id)
    if lang:
        return lang
    user_states.setdefault(chat_id, {})["lang"] = "ru"
    return "ru"


def t_str(chat_id, key, **kwargs):
    lang = ensure_lang(chat_id)
    template = TEXTS.get(lang, TEXTS["ru"]).get(key, TEXTS["ru"].get(key, ""))
    return template.format(**kwargs) if kwargs else template


def get_language_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    b_ru = types.InlineKeyboardButton("🇷🇺 Русский", callback_data="set_bot_lang_ru")
    b_uz = types.InlineKeyboardButton("🇺🇿 O‘zbekcha", callback_data="set_bot_lang_uz")
    markup.add(b_ru, b_uz)
    return markup


def get_main_keyboard(chat_id):
    lang = ensure_lang(chat_id)
    tr = TEXTS[lang]
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    b1 = types.KeyboardButton(tr["btn_balance"])
    b2 = types.KeyboardButton(tr["btn_expense"])
    b3 = types.KeyboardButton(tr["btn_income"])
    b4 = types.KeyboardButton(tr["btn_history"])
    b5 = types.KeyboardButton(tr["btn_subs"])
    b6 = types.KeyboardButton(tr["btn_account"])
    keyboard.add(b1, b4)
    keyboard.add(b2, b3)
    keyboard.add(b5, b6)
    return keyboard


def sync_starter_chat_id(user_obj, current_chat_id):
    changed = False
    if getattr(user_obj, "starter_telegram_chat_id", None) is None:
        if user_obj.telegram_chat_id is not None:
            user_obj.starter_telegram_chat_id = user_obj.telegram_chat_id
        else:
            user_obj.starter_telegram_chat_id = current_chat_id
        changed = True
    if user_obj.telegram_chat_id != current_chat_id:
        user_obj.telegram_chat_id = current_chat_id
        changed = True
    return changed


def get_users_by_chat_id(chat_id):
    with app.app_context():
        users = User.query.filter_by(telegram_chat_id=chat_id).order_by(User.id.asc()).all()
        changed = False
        for u in users:
            if getattr(u, "starter_telegram_chat_id", None) is None and u.telegram_chat_id is not None:
                u.starter_telegram_chat_id = u.telegram_chat_id
                changed = True
        if changed:
            db.session.commit()
        return users


def get_user_by_chat_id(chat_id):
    users = get_users_by_chat_id(chat_id)
    return users[0] if users else None


def format_sum(val):
    return f"{float(val or 0.0):,.0f}".replace(",", " ")


def format_category_label(chat_id, cat_name):
    lang = ensure_lang(chat_id)
    if lang == "uz":
        return CAT_NAME_UZ.get(cat_name, cat_name)
    return cat_name


def parse_amount_text(raw_text):
    clean_val = (raw_text or "").strip().replace(" ", "").replace(".", "").replace(",", "").lower()
    multiplier = 1000 if ("k" in clean_val or "к" in clean_val) else 1
    clean_val = re.sub(r"[^\d]", "", clean_val)
    if not clean_val:
        raise ValueError("Empty amount")
    amount = float(clean_val) * multiplier
    if amount <= 0:
        raise ValueError("Non-positive amount")
    return amount


def parse_date_dot(raw_text):
    parts = (raw_text or "").strip().split(".")
    if len(parts) != 3:
        raise ValueError("Invalid date format")
    return date(int(parts[2]), int(parts[1]), int(parts[0]))


def continue_after_lang_selected(chat_id, edit_message_id=None):
    users = get_users_by_chat_id(chat_id)
    if users:
        names = ", ".join(f"<b>{u.username}</b>" for u in users)
        msg = t_str(chat_id, "welcome_back", names=names)
        if edit_message_id:
            try:
                bot.delete_message(chat_id, edit_message_id)
            except Exception:
                pass
        bot.send_message(
            chat_id,
            msg,
            parse_mode="HTML",
            reply_markup=get_main_keyboard(chat_id),
        )
    else:
        lang = ensure_lang(chat_id)
        user_states[chat_id] = {"step": "auth_username", "lang": lang}
        msg = t_str(chat_id, "welcome_auth")
        if edit_message_id:
            try:
                bot.edit_message_text(
                    msg,
                    chat_id,
                    edit_message_id,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
                return
            except Exception:
                pass
        bot.send_message(
            chat_id,
            msg,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=types.ReplyKeyboardRemove(),
        )


def send_subscriptions_section(chat_id, user, edit_message_id=None):
    with app.app_context():
        subs = Subscription.query.filter_by(user_id=user.id).order_by(Subscription.billing_date.asc()).all()
        sub_items = [
            {
                "id": s.id,
                "title": s.title,
                "amount": float(s.amount or 0.0),
                "billing_date": s.billing_date,
                "next_date": s.billing_date + timedelta(days=30) if s.billing_date else None,
            }
            for s in subs
        ]

    today = date.today()
    lines = [
        t_str(chat_id, "subs_title"),
        t_str(chat_id, "subs_meta", username=user.username),
    ]

    if not sub_items:
        lines.append(t_str(chat_id, "subs_empty"))
    else:
        for idx, s in enumerate(sub_items, start=1):
            b_date_str = s["billing_date"].strftime("%d.%m.%Y") if s["billing_date"] else "—"
            n_date_str = s["next_date"].strftime("%d.%m.%Y") if s["next_date"] else "—"
            days_left = (s["billing_date"] - today).days if s["billing_date"] else None
            hint = ""
            if days_left == 0:
                hint = t_str(chat_id, "subs_due_today")
            elif days_left is not None and 0 < days_left <= 3:
                hint = t_str(chat_id, "subs_due_days", days=days_left)

            lines.append(
                f"{idx}. 📌 <b>{s['title']}</b> — <code>{format_sum(s['amount'])}</code>{hint}\n"
                + t_str(chat_id, "subs_line_dates", b_date=b_date_str, n_date=n_date_str)
            )

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton(t_str(chat_id, "btn_add_sub"), callback_data="sub_add_start"))
    for s in sub_items[:8]:
        markup.add(
            types.InlineKeyboardButton(
                t_str(chat_id, "btn_pay_sub", title=s["title"]),
                callback_data=f"sub_pay_{s['id']}",
            )
        )
    markup.add(types.InlineKeyboardButton(t_str(chat_id, "btn_close"), callback_data="cancel_op"))

    text_body = "\n".join(lines)
    if edit_message_id:
        try:
            bot.edit_message_text(text_body, chat_id, edit_message_id, parse_mode="HTML", reply_markup=markup)
            return
        except Exception:
            pass

    bot.send_message(chat_id, text_body, parse_mode="HTML", reply_markup=markup)


def show_sub_date_buttons(chat_id):
    today_str = date.today().strftime("%d.%m")
    yesterday_str = (date.today() - timedelta(days=1)).strftime("%d.%m")

    markup = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton(t_str(chat_id, "btn_today", d=today_str), callback_data="sub_date_today")
    b2 = types.InlineKeyboardButton(t_str(chat_id, "btn_yesterday", d=yesterday_str), callback_data="sub_date_yesterday")
    b3 = types.InlineKeyboardButton(t_str(chat_id, "btn_manual_date"), callback_data="sub_date_manual")
    b4 = types.InlineKeyboardButton(t_str(chat_id, "btn_cancel"), callback_data="cancel_op")
    markup.add(b1, b2)
    markup.add(b3)
    markup.add(b4)

    bot.send_message(chat_id, t_str(chat_id, "sub_choose_date"), reply_markup=markup)


def save_new_subscription(chat_id, user, title, amount, billing_date):
    with app.app_context():
        sub = Subscription(
            title=title,
            amount=amount,
            billing_date=billing_date,
            icon_type="preset",
            icon_value="bi-play-btn-fill",
            color="primary",
            user_id=user.id,
        )
        db.session.add(sub)
        db.session.commit()

    next_pay = (billing_date + timedelta(days=30)).strftime("%d.%m.%Y")
    bot.send_message(
        chat_id,
        t_str(
            chat_id,
            "sub_saved",
            title=title,
            amount=format_sum(amount),
            b_date=billing_date.strftime("%d.%m.%Y"),
            n_date=next_pay,
        ),
        parse_mode="HTML",
        reply_markup=get_main_keyboard(chat_id),
    )


def send_day_history(chat_id, user, target_date):
    with app.app_context():
        txs = (
            Transaction.query.filter_by(user_id=user.id, date=target_date)
            .order_by(Transaction.id.asc())
            .all()
        )

    date_str = target_date.strftime("%d.%m.%Y")
    if not txs:
        bot.send_message(
            chat_id,
            t_str(chat_id, "day_hist_title", dt=date_str, username=user.username)
            + t_str(chat_id, "day_hist_empty"),
            parse_mode="HTML",
            reply_markup=get_main_keyboard(chat_id),
        )
        return

    income_total = sum(float(t.amount or 0.0) for t in txs if t.type == "Доход")
    expense_total = sum(float(t.amount or 0.0) for t in txs if t.type != "Доход")
    net_total = income_total - expense_total

    lines = [t_str(chat_id, "day_hist_title", dt=date_str, username=user.username).rstrip("\n")]
    for idx, t in enumerate(txs, start=1):
        is_inc = t.type == "Доход"
        icon = "🟢" if is_inc else "🔴"
        sign = "+" if is_inc else "-"
        cat_label = format_category_label(chat_id, t.category)
        lines.append(f"{idx}. {icon} <b>{cat_label}</b>: <code>{sign}{format_sum(t.amount)}</code>")

    lines.append("\n━━━━━━━━━━━━━━━━━━━━")
    lines.append(t_str(chat_id, "day_income", amount=format_sum(income_total)))
    lines.append(t_str(chat_id, "day_expense", amount=format_sum(expense_total)))
    net_sign = "+" if net_total > 0 else ""
    lines.append(t_str(chat_id, "day_net", sign=net_sign, amount=format_sum(net_total)))

    bot.send_message(
        chat_id,
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=get_main_keyboard(chat_id),
    )


def send_month_stats_and_history(chat_id, user):
    today = date.today()
    first_day = today.replace(day=1)

    with app.app_context():
        txs = (
            Transaction.query.filter(
                Transaction.user_id == user.id,
                Transaction.date >= first_day,
                Transaction.date <= today,
            )
            .order_by(Transaction.date.desc(), Transaction.id.desc())
            .all()
        )

    period_label = f"{first_day.strftime('%d.%m.%Y')} — {today.strftime('%d.%m.%Y')}"

    if not txs:
        bot.send_message(
            chat_id,
            "\n".join(
                [
                    t_str(chat_id, "month_title"),
                    t_str(chat_id, "month_period", period=period_label),
                    t_str(chat_id, "month_meta", username=user.username, count=0),
                    t_str(chat_id, "month_empty"),
                ]
            ),
            parse_mode="HTML",
            reply_markup=get_main_keyboard(chat_id),
        )
        return

    income_total = sum(float(t.amount or 0.0) for t in txs if t.type == "Доход")
    expense_total = sum(float(t.amount or 0.0) for t in txs if t.type != "Доход")
    net_total = income_total - expense_total

    exp_by_cat = {}
    inc_by_cat = {}
    for t in txs:
        amt = float(t.amount or 0.0)
        if t.type == "Доход":
            inc_by_cat[t.category] = inc_by_cat.get(t.category, 0.0) + amt
        else:
            exp_by_cat[t.category] = exp_by_cat.get(t.category, 0.0) + amt

    net_sign = "+" if net_total > 0 else ""
    summary_lines = [
        t_str(chat_id, "month_title"),
        t_str(chat_id, "month_period", period=period_label),
        t_str(chat_id, "month_meta", username=user.username, count=len(txs)),
        t_str(chat_id, "day_income", amount=format_sum(income_total)),
        t_str(chat_id, "day_expense", amount=format_sum(expense_total)),
        t_str(chat_id, "month_balance", sign=net_sign, amount=format_sum(net_total)),
    ]

    if exp_by_cat:
        summary_lines.append(t_str(chat_id, "month_exp_cats"))
        for cat_name, amt in sorted(exp_by_cat.items(), key=lambda x: x[1], reverse=True):
            pct = (amt / expense_total * 100) if expense_total > 0 else 0
            summary_lines.append(
                f"• 🔴 <b>{format_category_label(chat_id, cat_name)}</b>: <code>{format_sum(amt)}</code> ({pct:.0f}%)"
            )

    if inc_by_cat:
        summary_lines.append(t_str(chat_id, "month_inc_cats"))
        for cat_name, amt in sorted(inc_by_cat.items(), key=lambda x: x[1], reverse=True):
            summary_lines.append(
                f"• 🟢 <b>{format_category_label(chat_id, cat_name)}</b>: <code>+{format_sum(amt)}</code>"
            )

    history_header = t_str(chat_id, "month_tx_list")
    tx_lines = []
    for idx, t in enumerate(txs, start=1):
        is_inc = t.type == "Доход"
        icon = "🟢" if is_inc else "🔴"
        sign = "+" if is_inc else "-"
        d_str = t.date.strftime("%d.%m")
        tx_lines.append(
            f"{idx}. <code>{d_str}</code> {icon} <b>{format_category_label(chat_id, t.category)}</b>: <code>{sign}{format_sum(t.amount)}</code>"
        )

    full_text = "\n".join(summary_lines) + history_header + "\n" + "\n".join(tx_lines)
    if len(full_text) <= MAX_TG_MSG_LEN:
        bot.send_message(
            chat_id,
            full_text,
            parse_mode="HTML",
            reply_markup=get_main_keyboard(chat_id),
        )
        return

    bot.send_message(
        chat_id,
        "\n".join(summary_lines),
        parse_mode="HTML",
        reply_markup=get_main_keyboard(chat_id),
    )

    chunk = [history_header.lstrip("\n")]
    for line in tx_lines:
        if len("\n".join(chunk)) + len(line) + 1 > MAX_TG_MSG_LEN:
            bot.send_message(chat_id, "\n".join(chunk), parse_mode="HTML")
            chunk = [line]
        else:
            chunk.append(line)
    if chunk:
        bot.send_message(chat_id, "\n".join(chunk), parse_mode="HTML")


def show_history_day_buttons(chat_id):
    today_str = date.today().strftime("%d.%m")
    yesterday_str = (date.today() - timedelta(days=1)).strftime("%d.%m")

    markup = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton(t_str(chat_id, "btn_today", d=today_str), callback_data="hist_today")
    b2 = types.InlineKeyboardButton(t_str(chat_id, "btn_yesterday", d=yesterday_str), callback_data="hist_yesterday")
    b3 = types.InlineKeyboardButton(t_str(chat_id, "btn_manual_date"), callback_data="hist_manual")
    b4 = types.InlineKeyboardButton(t_str(chat_id, "btn_month"), callback_data="hist_month")
    b5 = types.InlineKeyboardButton(t_str(chat_id, "btn_cancel"), callback_data="cancel_op")
    markup.add(b1, b2)
    markup.add(b3, b4)
    markup.add(b5)

    bot.send_message(
        chat_id,
        t_str(chat_id, "choose_period"),
        parse_mode="HTML",
        reply_markup=markup,
    )


def prompt_new_password(chat_id, message_id, target_user):
    lang = ensure_lang(chat_id)
    user_states[chat_id] = {
        "step": "wait_new_password",
        "lang": lang,
        "target_user_id": target_user.id,
        "target_username": target_user.username,
    }
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton(text=t_str(chat_id, "btn_cancel"), callback_data="cancel_op"))
    bot.edit_message_text(
        t_str(chat_id, "pass_title", username=target_user.username, min_len=MIN_PASSWORD_LEN),
        chat_id,
        message_id,
        parse_mode="HTML",
        reply_markup=markup,
    )


@bot.message_handler(commands=["start"])
def send_welcome(message):
    chat_id = message.chat.id
    current_lang = get_lang(chat_id) or "ru"
    user_states[chat_id] = {"step": "choose_lang", "lang": current_lang}
    bot.send_message(
        chat_id,
        TEXTS[current_lang]["choose_lang"],
        parse_mode="HTML",
        reply_markup=get_language_keyboard(),
    )


@bot.message_handler(commands=["logout"])
def process_logout(message):
    chat_id = message.chat.id
    with app.app_context():
        users = User.query.filter_by(telegram_chat_id=chat_id).all()
        if users:
            for u in users:
                if getattr(u, "starter_telegram_chat_id", None) is None and u.telegram_chat_id is not None:
                    u.starter_telegram_chat_id = u.telegram_chat_id
                u.telegram_chat_id = None
            db.session.commit()
            lang = ensure_lang(chat_id)
            user_states[chat_id] = {"lang": lang}
            bot.send_message(
                chat_id,
                t_str(chat_id, "logout_done"),
                reply_markup=types.ReplyKeyboardRemove(),
            )
        else:
            bot.send_message(chat_id, t_str(chat_id, "logout_none"))


def show_category_buttons(chat_id, user, op_type):
    with app.app_context():
        categories = Category.query.filter_by(user_id=user.id).all()
        markup = types.InlineKeyboardMarkup(row_width=2)
        buttons = []
        for cat in categories:
            btn_label = format_category_label(chat_id, cat.name)
            buttons.append(types.InlineKeyboardButton(text=btn_label, callback_data=f"cat_{cat.id}"))

        if not buttons:
            other_label = t_str(chat_id, "other_cat")
            buttons.append(types.InlineKeyboardButton(text=other_label, callback_data="cat_other"))

        markup.add(*buttons)
        markup.add(types.InlineKeyboardButton(text=t_str(chat_id, "btn_cancel"), callback_data="cancel_op"))

    title = t_str(chat_id, "choose_cat_expense") if op_type == "Расход" else t_str(chat_id, "choose_cat_income")
    bot.send_message(chat_id, title, reply_markup=markup)


def show_date_buttons(chat_id):
    today_str = date.today().strftime("%d.%m")
    yesterday_str = (date.today() - timedelta(days=1)).strftime("%d.%m")

    markup = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton(t_str(chat_id, "btn_today", d=today_str), callback_data="date_today")
    b2 = types.InlineKeyboardButton(t_str(chat_id, "btn_yesterday", d=yesterday_str), callback_data="date_yesterday")
    b3 = types.InlineKeyboardButton(t_str(chat_id, "btn_manual_date"), callback_data="date_manual")
    b4 = types.InlineKeyboardButton(t_str(chat_id, "btn_cancel"), callback_data="cancel_op")
    markup.add(b1, b2)
    markup.add(b3)
    markup.add(b4)

    bot.send_message(chat_id, t_str(chat_id, "choose_tx_date"), reply_markup=markup)


@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    chat_id = call.message.chat.id
    data = call.data

    if data in ("set_bot_lang_ru", "set_bot_lang_uz"):
        new_lang = "ru" if data == "set_bot_lang_ru" else "uz"
        user_states[chat_id] = {"lang": new_lang}
        bot.answer_callback_query(call.id, TEXTS[new_lang]["lang_set"])
        continue_after_lang_selected(chat_id, edit_message_id=call.message.message_id)
        return

    if data == "toggle_bot_lang":
        current_lang = ensure_lang(chat_id)
        new_lang = "uz" if current_lang == "ru" else "ru"
        user_states[chat_id] = {"lang": new_lang}
        bot.answer_callback_query(call.id, TEXTS[new_lang]["lang_set"])
        try:
            bot.delete_message(chat_id, call.message.message_id)
        except Exception:
            pass
        bot.send_message(
            chat_id,
            TEXTS[new_lang]["lang_set"],
            reply_markup=get_main_keyboard(chat_id),
        )
        return

    if data == "cancel_op":
        lang = ensure_lang(chat_id)
        user_states[chat_id] = {"lang": lang}
        try:
            bot.delete_message(chat_id, call.message.message_id)
        except Exception:
            pass
        bot.send_message(chat_id, t_str(chat_id, "action_cancelled"), reply_markup=get_main_keyboard(chat_id))
        return

    if data == "sub_add_start":
        user = get_user_by_chat_id(chat_id)
        if not user:
            bot.send_message(chat_id, t_str(chat_id, "need_login"))
            return
        lang = ensure_lang(chat_id)
        user_states[chat_id] = {"step": "wait_sub_title", "lang": lang}
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            t_str(chat_id, "sub_enter_title"),
            chat_id,
            call.message.message_id,
            parse_mode="HTML",
        )
        return

    if data in ["sub_date_today", "sub_date_yesterday"]:
        user = get_user_by_chat_id(chat_id)
        state = user_states.get(chat_id, {})
        if not user or "sub_title" not in state or "sub_amount" not in state:
            bot.send_message(chat_id, t_str(chat_id, "session_expired"))
            return
        b_date = date.today() if data == "sub_date_today" else (date.today() - timedelta(days=1))
        title = state["sub_title"]
        amount = state["sub_amount"]
        user_states[chat_id] = {"lang": ensure_lang(chat_id)}
        bot.answer_callback_query(call.id)
        try:
            bot.delete_message(chat_id, call.message.message_id)
        except Exception:
            pass
        save_new_subscription(chat_id, user, title, amount, b_date)
        return

    if data == "sub_date_manual":
        if chat_id in user_states and "sub_amount" in user_states[chat_id]:
            user_states[chat_id]["step"] = "wait_sub_manual_date"
            bot.answer_callback_query(call.id)
            bot.edit_message_text(
                t_str(chat_id, "sub_enter_manual_date"),
                chat_id,
                call.message.message_id,
                parse_mode="HTML",
            )
        return

    if data.startswith("sub_pay_"):
        user = get_user_by_chat_id(chat_id)
        if not user:
            bot.send_message(chat_id, t_str(chat_id, "need_login"))
            return
        try:
            sub_id = int(data.replace("sub_pay_", ""))
        except ValueError:
            return

        with app.app_context():
            sub_obj = Subscription.query.filter_by(id=sub_id, user_id=user.id).first()
            if not sub_obj:
                bot.answer_callback_query(call.id, t_str(chat_id, "sub_not_found"), show_alert=True)
                return
            sub_obj.billing_date = sub_obj.billing_date + timedelta(days=30)
            db.session.commit()
            next_str = sub_obj.billing_date.strftime("%d.%m.%Y")
            sub_title = sub_obj.title

        bot.answer_callback_query(call.id, t_str(chat_id, "sub_paid_toast", dt=next_str), show_alert=False)
        send_subscriptions_section(chat_id, user, edit_message_id=call.message.message_id)
        bot.send_message(
            chat_id,
            t_str(chat_id, "sub_paid_msg", title=sub_title, dt=next_str),
            parse_mode="HTML",
        )
        return

    if data in ["hist_today", "hist_yesterday"]:
        user = get_user_by_chat_id(chat_id)
        if not user:
            bot.send_message(chat_id, t_str(chat_id, "need_login"))
            return
        target_date = date.today() if data == "hist_today" else (date.today() - timedelta(days=1))
        user_states[chat_id] = {"lang": ensure_lang(chat_id)}
        bot.answer_callback_query(call.id)
        try:
            bot.delete_message(chat_id, call.message.message_id)
        except Exception:
            pass
        send_day_history(chat_id, user, target_date)
        return

    if data == "hist_month":
        user = get_user_by_chat_id(chat_id)
        if not user:
            bot.send_message(chat_id, t_str(chat_id, "need_login"))
            return
        user_states[chat_id] = {"lang": ensure_lang(chat_id)}
        bot.answer_callback_query(call.id)
        try:
            bot.delete_message(chat_id, call.message.message_id)
        except Exception:
            pass
        send_month_stats_and_history(chat_id, user)
        return

    if data == "hist_manual":
        user_states[chat_id] = {"step": "wait_history_date", "lang": ensure_lang(chat_id)}
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            t_str(chat_id, "enter_manual_date"),
            chat_id,
            call.message.message_id,
            parse_mode="HTML",
        )
        return

    if data == "profile_change_password":
        users = get_users_by_chat_id(chat_id)
        if not users:
            bot.answer_callback_query(call.id, t_str(chat_id, "need_login"), show_alert=True)
            bot.send_message(chat_id, t_str(chat_id, "need_login"))
            return

        bot.answer_callback_query(call.id)
        if len(users) == 1:
            u = users[0]
            if getattr(u, "starter_telegram_chat_id", None) != chat_id:
                bot.send_message(
                    chat_id,
                    t_str(chat_id, "pass_locked", username=u.username),
                    parse_mode="HTML",
                )
                return
            prompt_new_password(chat_id, call.message.message_id, u)
        else:
            markup = types.InlineKeyboardMarkup(row_width=1)
            for u in users:
                role_tag = " (Admin)" if getattr(u, "is_admin", False) else ""
                lock_tag = "" if getattr(u, "starter_telegram_chat_id", None) == chat_id else " 🔒"
                markup.add(
                    types.InlineKeyboardButton(
                        text=f"👤 {u.username}{role_tag}{lock_tag}",
                        callback_data=f"pass_user_{u.id}",
                    )
                )
            markup.add(types.InlineKeyboardButton(text=t_str(chat_id, "btn_cancel"), callback_data="cancel_op"))
            bot.edit_message_text(
                t_str(chat_id, "choose_pass_user"),
                chat_id,
                call.message.message_id,
                parse_mode="HTML",
                reply_markup=markup,
            )
        return

    if data.startswith("pass_user_"):
        try:
            selected_id = int(data.replace("pass_user_", ""))
        except ValueError:
            return

        with app.app_context():
            target_user = User.query.filter_by(id=selected_id, telegram_chat_id=chat_id).first()
            if (
                target_user
                and getattr(target_user, "starter_telegram_chat_id", None) is None
                and target_user.telegram_chat_id is not None
            ):
                target_user.starter_telegram_chat_id = target_user.telegram_chat_id
                db.session.commit()

        if not target_user:
            bot.answer_callback_query(call.id, t_str(chat_id, "account_not_linked"), show_alert=True)
            return

        if getattr(target_user, "starter_telegram_chat_id", None) != chat_id:
            bot.answer_callback_query(
                call.id,
                t_str(chat_id, "pass_locked_alert"),
                show_alert=True,
            )
            bot.send_message(
                chat_id,
                t_str(chat_id, "pass_locked", username=target_user.username),
                parse_mode="HTML",
            )
            return

        bot.answer_callback_query(call.id)
        prompt_new_password(chat_id, call.message.message_id, target_user)
        return

    if data.startswith("cat_"):
        raw_cat = data.replace("cat_", "")
        if raw_cat == "other":
            cat_name = "Прочее"
            cat_display = t_str(chat_id, "other_cat")
        else:
            try:
                cat_id = int(raw_cat)
            except ValueError:
                return
            with app.app_context():
                cat_obj = db.session.get(Category, cat_id)
                cat_name = cat_obj.name if cat_obj else "Прочее"
            cat_display = format_category_label(chat_id, cat_name)

        lang = ensure_lang(chat_id)
        if chat_id not in user_states:
            user_states[chat_id] = {"lang": lang}
        user_states[chat_id]["lang"] = lang
        user_states[chat_id]["category"] = cat_name
        user_states[chat_id]["step"] = "wait_amount"

        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton(text=t_str(chat_id, "btn_cancel"), callback_data="cancel_op"))

        bot.edit_message_text(
            t_str(chat_id, "enter_amount", cat=cat_display),
            chat_id,
            call.message.message_id,
            parse_mode="HTML",
            reply_markup=markup,
        )
        return

    if data in ["date_today", "date_yesterday"]:
        target_date = date.today() if data == "date_today" else (date.today() - timedelta(days=1))
        state = user_states.get(chat_id, {})
        user = get_user_by_chat_id(chat_id)

        if not state or not user:
            bot.send_message(chat_id, t_str(chat_id, "session_expired"))
            return

        op_type = state.get("type", "Расход")
        category_name = state.get("category", "Прочее")
        amount = state.get("amount", 0.0)

        with app.app_context():
            new_t = Transaction(
                type=op_type,
                category=category_name,
                amount=amount,
                date=target_date,
                user_id=user.id,
            )
            db.session.add(new_t)
            db.session.commit()

        user_states[chat_id] = {"lang": ensure_lang(chat_id)}
        try:
            bot.delete_message(chat_id, call.message.message_id)
        except Exception:
            pass

        icon = "🟢" if op_type == "Доход" else "🔴"
        op_label = t_str(chat_id, "op_income") if op_type == "Доход" else t_str(chat_id, "op_expense")
        cat_label = format_category_label(chat_id, category_name)
        bot.send_message(
            chat_id,
            t_str(
                chat_id,
                "tx_saved",
                icon=icon,
                op_type=op_label,
                cat=cat_label,
                amount=format_sum(amount),
                dt=target_date.strftime("%d.%m.%Y"),
            ),
            parse_mode="HTML",
            reply_markup=get_main_keyboard(chat_id),
        )
        return

    if data == "date_manual":
        if chat_id in user_states:
            user_states[chat_id]["step"] = "wait_manual_date"
            bot.edit_message_text(
                t_str(chat_id, "enter_manual_date"),
                chat_id,
                call.message.message_id,
                parse_mode="HTML",
            )
        return


@bot.message_handler(func=lambda message: True)
def handle_text_messages(message):
    chat_id = message.chat.id
    text_val = (message.text or "").strip()

    if chat_id in user_states and user_states[chat_id].get("step") == "choose_lang":
        bot.send_message(
            chat_id,
            TEXTS[ensure_lang(chat_id)]["choose_lang"],
            parse_mode="HTML",
            reply_markup=get_language_keyboard(),
        )
        return

    lang = ensure_lang(chat_id)
    tr = TEXTS[lang]
    user = get_user_by_chat_id(chat_id)

    if chat_id in user_states and user_states[chat_id].get("step") == "auth_username":
        if not text_val:
            bot.send_message(chat_id, tr["login_empty"], parse_mode="HTML")
            return
        user_states[chat_id]["username"] = text_val
        user_states[chat_id]["step"] = "auth_password"
        bot.send_message(chat_id, tr["enter_password"], parse_mode="HTML")
        return

    if chat_id in user_states and user_states[chat_id].get("step") == "auth_password":
        entered_username = user_states[chat_id]["username"].strip()
        with app.app_context():
            found_user = (
                User.query.filter(db.func.lower(User.username) == entered_username.lower()).first()
                if entered_username
                else None
            )
            if found_user and verify_and_upgrade_password(found_user, message.text):
                sync_starter_chat_id(found_user, chat_id)
                db.session.commit()
                user_states[chat_id] = {"lang": lang}
                bot.send_message(
                    chat_id,
                    tr["auth_success"].format(username=found_user.username),
                    parse_mode="HTML",
                    reply_markup=get_main_keyboard(chat_id),
                )
            else:
                user_states[chat_id] = {"step": "auth_username", "lang": lang}
                bot.send_message(chat_id, tr["auth_fail"], parse_mode="HTML")
        return

    if not user:
        bot.send_message(chat_id, tr["need_login"])
        return

    menu_buttons = {
        tr["btn_balance"],
        tr["btn_expense"],
        tr["btn_income"],
        tr["btn_history"],
        tr["btn_subs"],
        tr["btn_account"],
    }
    if text_val in menu_buttons:
        user_states[chat_id] = {"lang": lang}

    if chat_id in user_states and user_states[chat_id].get("step") == "wait_sub_title":
        if not text_val:
            bot.send_message(chat_id, tr["sub_title_empty"])
            return
        user_states[chat_id]["sub_title"] = text_val
        user_states[chat_id]["step"] = "wait_sub_amount"
        bot.send_message(chat_id, tr["sub_enter_amount"].format(title=text_val), parse_mode="HTML")
        return

    if chat_id in user_states and user_states[chat_id].get("step") == "wait_sub_amount":
        try:
            amount = parse_amount_text(text_val)
        except ValueError:
            bot.send_message(chat_id, tr["sub_invalid_amount"])
            return
        user_states[chat_id]["sub_amount"] = amount
        user_states[chat_id]["step"] = "wait_sub_date"
        show_sub_date_buttons(chat_id)
        return

    if chat_id in user_states and user_states[chat_id].get("step") == "wait_sub_manual_date":
        try:
            b_date = parse_date_dot(text_val)
        except ValueError:
            bot.send_message(chat_id, tr["invalid_date"], parse_mode="HTML")
            return
        state = user_states[chat_id]
        title = state["sub_title"]
        amount = state["sub_amount"]
        user_states[chat_id] = {"lang": lang}
        save_new_subscription(chat_id, user, title, amount, b_date)
        return

    if chat_id in user_states and user_states[chat_id].get("step") == "wait_history_date":
        try:
            hist_date = parse_date_dot(text_val)
        except ValueError:
            bot.send_message(chat_id, tr["invalid_date"], parse_mode="HTML")
            return

        user_states[chat_id] = {"lang": lang}
        send_day_history(chat_id, user, hist_date)
        return

    if chat_id in user_states and user_states[chat_id].get("step") == "wait_new_password":
        new_pass = message.text or ""
        if len(new_pass) < MIN_PASSWORD_LEN:
            bot.send_message(
                chat_id,
                tr["pass_short"].format(min_len=MIN_PASSWORD_LEN),
                parse_mode="HTML",
            )
            return

        target_user_id = user_states[chat_id].get("target_user_id", user.id)
        with app.app_context():
            found_user = User.query.filter_by(id=target_user_id).first()
            if not found_user:
                user_states[chat_id] = {"lang": lang}
                bot.send_message(chat_id, tr["account_not_found"])
                return
            if (
                getattr(found_user, "starter_telegram_chat_id", None) is None
                and found_user.telegram_chat_id is not None
            ):
                found_user.starter_telegram_chat_id = found_user.telegram_chat_id
                db.session.commit()

            if getattr(found_user, "starter_telegram_chat_id", None) != chat_id:
                user_states[chat_id] = {"lang": lang}
                bot.send_message(
                    chat_id,
                    tr["pass_locked"].format(username=found_user.username),
                    parse_mode="HTML",
                )
                return

            updated_name = found_user.username
            found_user.password = generate_password_hash(new_pass)
            db.session.commit()

        user_states[chat_id] = {"lang": lang}
        bot.send_message(
            chat_id,
            tr["pass_updated"].format(username=updated_name),
            parse_mode="HTML",
            reply_markup=get_main_keyboard(chat_id),
        )
        return

    if chat_id in user_states and user_states[chat_id].get("step") == "wait_amount":
        try:
            amount = parse_amount_text(text_val)
            user_states[chat_id]["amount"] = amount
            user_states[chat_id]["step"] = "wait_date"
            show_date_buttons(chat_id)
            return
        except ValueError:
            bot.send_message(chat_id, tr["invalid_amount"])
            return

    if chat_id in user_states and user_states[chat_id].get("step") == "wait_manual_date":
        try:
            manual_date = parse_date_dot(text_val)
        except ValueError:
            bot.send_message(chat_id, tr["invalid_date"], parse_mode="HTML")
            return

        state = user_states[chat_id]
        op_type = state.get("type", "Расход")
        category_name = state.get("category", "Прочее")
        amount = state.get("amount", 0.0)

        with app.app_context():
            new_t = Transaction(
                type=op_type,
                category=category_name,
                amount=amount,
                date=manual_date,
                user_id=user.id,
            )
            db.session.add(new_t)
            db.session.commit()

        user_states[chat_id] = {"lang": lang}
        icon = "🟢" if op_type == "Доход" else "🔴"
        op_label = tr["op_income"] if op_type == "Доход" else tr["op_expense"]
        cat_label = format_category_label(chat_id, category_name)
        bot.send_message(
            chat_id,
            tr["tx_saved"].format(
                icon=icon,
                op_type=op_label,
                cat=cat_label,
                amount=format_sum(amount),
                dt=manual_date.strftime("%d.%m.%Y"),
            ),
            parse_mode="HTML",
            reply_markup=get_main_keyboard(chat_id),
        )
        return

    if text_val == tr["btn_subs"]:
        send_subscriptions_section(chat_id, user)
        return

    if text_val == tr["btn_history"]:
        show_history_day_buttons(chat_id)
        return

    if text_val == tr["btn_expense"]:
        user_states[chat_id] = {"type": "Расход", "step": "wait_category", "lang": lang}
        show_category_buttons(chat_id, user, "Расход")
        return

    if text_val == tr["btn_income"]:
        user_states[chat_id] = {"type": "Доход", "step": "wait_category", "lang": lang}
        show_category_buttons(chat_id, user, "Доход")
        return

    if text_val == tr["btn_balance"]:
        with app.app_context():
            txs = Transaction.query.filter_by(user_id=user.id).all()
            total_balance = sum(t.amount if t.type == "Доход" else -t.amount for t in txs)
            bot.send_message(
                chat_id,
                tr["balance_msg"].format(amount=format_sum(total_balance)),
                parse_mode="HTML",
            )
            return

    if text_val == tr["btn_account"]:
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton(
                text=tr["btn_change_pass"],
                callback_data="profile_change_password",
            )
        )
        markup.add(
            types.InlineKeyboardButton(
                text=tr["btn_change_lang"],
                callback_data="toggle_bot_lang",
            )
        )
        bot.send_message(
            chat_id,
            tr["account_msg"].format(username=user.username),
            parse_mode="HTML",
            reply_markup=markup,
        )
        return

    raw_lower = text_val.lower()
    is_income = raw_lower.startswith("доход ") or raw_lower.startswith("daromad ") or raw_lower.startswith("kirim ")
    clean_text = (
        re.sub(r"^(доход|daromad|kirim)\s+", "", text_val, flags=re.IGNORECASE).strip()
        if is_income
        else text_val
    )

    match = re.search(r"(\d[\d\s.,]*)\s*(k|к|тыс|ming)?$", clean_text, flags=re.IGNORECASE)
    if match:
        amount_part = match.group(1).replace(" ", "").replace(".", "").replace(",", "")
        multiplier_part = match.group(2)
        try:
            amount = float(amount_part)
            if multiplier_part and multiplier_part.lower() in ["k", "к", "тыс", "ming"]:
                amount *= 1000
            category_name = clean_text[: match.start()].strip() or "Прочее"
            op_type = "Доход" if is_income else "Расход"

            with app.app_context():
                new_t = Transaction(
                    type=op_type,
                    category=category_name.capitalize(),
                    amount=amount,
                    date=date.today(),
                    user_id=user.id,
                )
                db.session.add(new_t)
                db.session.commit()

            icon = "🟢" if is_income else "🔴"
            op_label = tr["op_income"] if is_income else tr["op_expense"]
            cat_label = format_category_label(chat_id, category_name.capitalize())
            bot.send_message(
                chat_id,
                tr["tx_saved"].format(
                    icon=icon,
                    op_type=op_label,
                    cat=cat_label,
                    amount=format_sum(amount),
                    dt=date.today().strftime("%d.%m.%Y"),
                ),
                parse_mode="HTML",
            )
            return
        except ValueError:
            pass

    bot.send_message(chat_id, tr["fallback_hint"], parse_mode="HTML")


def process_telegram_update(raw_json: str):
    update = telebot.types.Update.de_json(raw_json)
    bot.process_new_updates([update])