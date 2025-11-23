import os
import json

import telebot
from telebot import types
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta

# ========= إعداد المتغيرات =========
# نقرأ من متغيّرات البيئة أولاً (للعمل على Railway)
# وإذا لم توجد، نستعمل القيم المكتوبة (للعمل على اللابتوب)

BOT_TOKEN = os.environ.get(
    "BOT_TOKEN",
    "8486394309:AAH0aeu_DKm5_QOMa5AhjzlOCezbElvyVgQ"
)

SPREADSHEET_ID = os.environ.get(
    "SPREADSHEET_ID",
    "10BaF30mrXTj18d5YDnQKnOQanymbpVznqt0Ee5U2V6U"
)

# هذا اسم ملف الخدمة عند العمل محلياً فقط
SERVICE_ACCOUNT_FILE = "service_account.json"

SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ========= إعداد أوقات العمل =========
# من 9 صباحاً حتى 1 بعد منتصف الليل

START_HOUR = 9   # 09:00
END_HOUR = 1     # 01:00 (اليوم التالي)

def within_working_hours():
    now = datetime.now()
    hour = now.hour
    # الفترة من 9 صباحاً حتى 1 صباحاً:
    # من 09:00 إلى 23:59 ثم من 00:00 إلى 00:59
    if (hour >= START_HOUR) or (hour < END_HOUR):
        return True
    return False

# ========= الحصول على Credentials =========

def get_credentials():
    """
    إذا كنا على Railway نقرأ JSON من متغيّر البيئة SERVICE_ACCOUNT_JSON
    وإذا كنا محلياً نقرأ من الملف service_account.json
    """
    sa_json = os.environ.get("SERVICE_ACCOUNT_JSON")
    if sa_json:
        info = json.loads(sa_json)
        return Credentials.from_service_account_info(info, scopes=SCOPES)
    else:
        return Credentials.from_service_account_file(
            SERVICE_ACCOUNT_FILE, scopes=SCOPES
        )

# ========= الاتصال بجوجل شيت =========

def get_sheet():
    creds = get_credentials()
    client = gspread.authorize(creds)
    sheet = client.open_by_key(SPREADSHEET_ID).sheet1
    return sheet

def load_events():
    sheet = get_sheet()
    return sheet.get_all_records()

# ========= تحويل التاريخ =========

def parse_date(value):
    """تحويل التاريخ من Google Sheets إلى datetime.date"""

    # إذا كان التاريخ رقم (نظام جوجل)
    if isinstance(value, (int, float)):
        base = datetime(1899, 12, 30)
        return (base + timedelta(days=float(value))).date()

    s = str(value).strip()
    if not s:
        return None

    # كل الصيغ المحتملة لقراءة التاريخ
    formats = [
        "%Y-%m-%d",   # 2025-11-23
        "%d/%m/%Y",   # 23/11/2025
        "%d-%m-%Y",   # 23-11-2025
        "%Y/%m/%d",   # 2025/11/23
        "%m/%d/%Y",   # 11/23/2025
        "%m-%d-%Y"    # 11-23-2025
    ]

    for fmt in formats:
        try:
            return datetime.strptime(s, fmt).date()
        except:
            pass

    return None

# ========= جلب فعاليات حسب اليوم =========

def get_events_for_day(offset):
    today = datetime.now().date()
    target_date = today + timedelta(days=offset)

    events = load_events()
    result = []

    for e in events:
        event_date = parse_date(e.get("التاريخ", ""))
        if event_date == target_date:
            result.append(e)

    return target_date, result

# ========= تنسيق النص =========

def format_events(events, date):
    if not events:
        return f"لا توجد فعاليات في {date}"

    txt = f"فعاليات {date}:\n\n"

    for i, e in enumerate(events, start=1):
        txt += f"{i}) {e.get('اسم الفعالية','بدون اسم')}\n"
        txt += f" - النوع: {e.get('نوع الفعالية','-')}\n"
        txt += f" - القائم عليها: {e.get('القائم على الفعالية','-')}\n"
        txt += f" - المكان: {e.get('المكان','-')}\n"
        txt += f" - الساعة: {e.get('الساعة','-')}\n"
        txt += "-----------------------\n"

    return txt

# ========= واجهة البوت =========

def main_menu():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("فعاليات اليوم")
    kb.add("فعاليات أمس")
    kb.add("فعاليات الغد")
    return kb

@bot.message_handler(commands=["start", "help"])
def welcome(message):
    bot.send_message(
        message.chat.id,
        "أهلاً بك في بوت فعاليات مديرية الثقافة في حلب\n\n"
        "أوقات العمل من 9 صباحًا حتى 1 بعد منتصف الليل.\n"
        "اختر أحد الخيارات:",
        reply_markup=main_menu()
    )

@bot.message_handler(func=lambda m: True)
def handle(message):

    # أول شيء نتحقق: هل نحن ضمن أوقات العمل؟
    if not within_working_hours():
        bot.send_message(
            message.chat.id,
            "البوت خارج أوقات العمل حاليًا.\nأوقات العمل من 9 صباحًا حتى 1 بعد منتصف الليل."
        )
        return

    if message.text == "فعاليات اليوم":
        date, events = get_events_for_day(0)
        bot.send_message(message.chat.id, format_events(events, date), reply_markup=main_menu())
        return

    if message.text == "فعاليات أمس":
        date, events = get_events_for_day(-1)
        bot.send_message(message.chat.id, format_events(events, date), reply_markup=main_menu())
        return

    if message.text == "فعاليات الغد":
        date, events = get_events_for_day(1)
        bot.send_message(message.chat.id, format_events(events, date), reply_markup=main_menu())
        return

    bot.send_message(
        message.chat.id,
        "لم أفهم الطلب، اختر من القائمة.",
        reply_markup=main_menu()
    )

print("البوت الآن متصل بـ Google Sheets ويعمل...")
bot.infinity_polling()
