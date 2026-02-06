import asyncio
import sqlite3
import random
import time
from aiogram import Bot, Dispatcher, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

TOKEN = "8177254589:AAH71yOCpc5W8S8lpDxkf9O_2V66rYa6t0g"
OWNER_ID = 7175662178

bot = Bot(token=TOKEN)
dp = Dispatcher()

# ================= БАЗА =================
db = sqlite3.connect("users.db", check_same_thread=False)
sql = db.cursor()

sql.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    balance INTEGER
)
""")

sql.execute("""
CREATE TABLE IF NOT EXISTS mines_games (
    user_id INTEGER PRIMARY KEY,
    mines TEXT,
    opened TEXT,
    bet INTEGER
)
""")

sql.execute("""
CREATE TABLE IF NOT EXISTS daily (
    user_id INTEGER PRIMARY KEY,
    last_time INTEGER
)
""")
db.commit()

DAILY_AMOUNT = 5
DAILY_COOLDOWN = 24*60*60  # 24 часа

# ================= ФУНКЦИИ =================
def get_balance(uid):
    sql.execute("SELECT balance FROM users WHERE user_id=?", (uid,))
    r = sql.fetchone()
    if not r:
        sql.execute("INSERT INTO users (user_id,balance) VALUES (?,?)",(uid,5))
        db.commit()
        return 5
    return r[0]

def set_balance(uid,val):
    sql.execute("UPDATE users SET balance=? WHERE user_id=?", (val,uid))
    db.commit()

def can_take_daily(uid):
    sql.execute("SELECT last_time FROM daily WHERE user_id=?", (uid,))
    r = sql.fetchone()
    now = int(time.time())
    if not r:
        sql.execute("INSERT INTO daily (user_id,last_time) VALUES (?,?)",(uid,0))
        db.commit()
        return True,0
    last = r[0]
    if now-last >= DAILY_COOLDOWN:
        return True,0
    return False, DAILY_COOLDOWN-(now-last)

def take_daily(uid):
    now = int(time.time())
    sql.execute("UPDATE daily SET last_time=? WHERE user_id=?", (now,uid))
    set_balance(uid,get_balance(uid)+DAILY_AMOUNT)
    db.commit()

def custom_round(value):
    return int(value) if value-int(value)<0.6 else int(value)+1

# ================= КЛАВИАТУРЫ =================
def mines_keyboard(opened):
    buttons=[]
    for i in range(25):
        if i in opened:
            buttons.append(InlineKeyboardButton(text="▫️", callback_data="none"))
        else:
            buttons.append(InlineKeyboardButton(text="❓", callback_data=f"cell_{i}"))
    inline_keyboard = [buttons[i:i+5] for i in range(0,25,5)]
    inline_keyboard.append([InlineKeyboardButton(text="💰 Забрать выигрыш", callback_data="take")])
    return InlineKeyboardMarkup(inline_keyboard=inline_keyboard)

def spin_keyboard(symbols):
    inline_keyboard = [[InlineKeyboardButton(text=s, callback_data="x") for s in symbols]]
    return InlineKeyboardMarkup(inline_keyboard=inline_keyboard)

# ================= СТАРТ =================
@dp.message(lambda m: m.text=="/start")
async def start(message: types.Message):
    await message.answer(
        "Приветствую тебя в игровом боте ФеняДеп!\n"
        "Здесь ты можешь поиграть в разные игры!\n"
        "Удачи тебе в выигрышах!"
    )

# ================= МИНЫ =================
@dp.message(lambda m: m.text.lower().startswith("мины"))
async def start_mines(m: types.Message):
    try: bet=int(m.text.split()[1])
    except: return
    uid=m.from_user.id; nick=m.from_user.first_name; bal=get_balance(uid)
    if bet<5:
        await m.answer(f"❌ {nick}, минимальная ставка — 5 феников!"); return
    if bet>bal:
        await m.answer(f"❌ {nick}, недостаточно феников!"); return

    # Списываем ставку сразу
    set_balance(uid, bal-bet)

    mines=random.sample(range(25),7)
    sql.execute("DELETE FROM mines_games WHERE user_id=?",(uid,))
    sql.execute("INSERT INTO mines_games (user_id,mines,opened,bet) VALUES (?,?,?,?)",
                (uid, ",".join(map(str,mines)), "", bet))
    db.commit()
    await m.answer(f"💣 {nick}, ты начал игру «Минное поле»\n💰 Ставка: {bet} феников\n📈 Выигрыш: 0", reply_markup=mines_keyboard([]))

@dp.callback_query(lambda c: c.data.startswith("cell_"))
async def click_cell(c: types.CallbackQuery):
    uid=c.from_user.id; nick=c.from_user.first_name; idx=int(c.data.split("_")[1])
    sql.execute("SELECT mines,opened,bet FROM mines_games WHERE user_id=?",(uid,))
    r=sql.fetchone()
    if not r: return
    mines=list(map(int,r[0].split(",")))
    opened=list(map(int,r[1].split(","))) if r[1] else []
    bet=r[2]
    if idx in opened: return

    if idx in mines:
        sql.execute("DELETE FROM mines_games WHERE user_id=?",(uid,))
        db.commit()
        buttons=[]
        for i in range(25):
            buttons.append(InlineKeyboardButton(text="💣" if i in mines else "▫️", callback_data="none"))
        kb=InlineKeyboardMarkup(inline_keyboard=[buttons[i:i+5] for i in range(0,25,5)])
        await c.message.edit_text(f"💥 Неудача! {nick} ты проиграл {bet} феников!", reply_markup=kb)
        return

    opened.append(idx)
    profit = custom_round(bet * 0.2 * len(opened))
    sql.execute("UPDATE mines_games SET opened=? WHERE user_id=?", (",".join(map(str,opened)),uid))
    db.commit()
    await c.message.edit_text(f"💣 Минное поле\n📈 Текущий выигрыш: {profit}", reply_markup=mines_keyboard(opened))

@dp.callback_query(lambda c: c.data=="take")
async def take_win(c: types.CallbackQuery):
    uid=c.from_user.id; nick=c.from_user.first_name
    sql.execute("SELECT opened,bet FROM mines_games WHERE user_id=?",(uid,))
    r=sql.fetchone()
    if not r: return
    opened=list(map(int,r[0].split(","))) if r[0] else []
    bet=r[1]

    profit = custom_round(bet * 0.2 * len(opened))
    set_balance(uid, get_balance(uid) + bet + profit)  # возвращаем ставку + прирост

    sql.execute("DELETE FROM mines_games WHERE user_id=?",(uid,))
    db.commit()
    await c.message.edit_text(f"💰 {nick}, ты забрал {bet + profit} феников!")

# ================= СПИН =================
@dp.message(lambda m: m.text.lower().startswith("спин"))
async def spin(m: types.Message):
    try: bet=int(m.text.split()[1])
    except: return
    uid=m.from_user.id; nick=m.from_user.first_name; bal=get_balance(uid)
    if bet<5:
        await m.answer(f"❌ {nick}, минимальная ставка — 5 феников!"); return
    if bet>bal:
        await m.answer(f"❌ {nick}, недостаточно феников!"); return
    msg = await m.answer("🎰 Спин...", reply_markup=spin_keyboard(["❓","❓","❓"]))
    symbols=["💩","🔥","💎"]
    for _ in range(6):
        s=[random.choice(symbols) for _ in range(3)]
        try: await msg.edit_text("🎰 Спин...", reply_markup=spin_keyboard(s))
        except: pass
        await asyncio.sleep(0.5)
    r=random.random()
    if r<=0.35: sym=random.choice(symbols); mult={"💩":1.1,"🔥":1.5,"💎":3}[sym]
    elif r<=0.75: sym=random.choice(symbols); mult={"💩":0.7,"🔥":1.2,"💎":1.7}[sym]
    else:
        set_balance(uid,bal-bet)
        await msg.edit_text(f"❌ Неудача! {nick} ты проиграл {bet} феников\nПопробуй еще!")
        return
    win=round(bet*mult)
    if win<bet:
        set_balance(uid,bal-bet)
        await msg.edit_text(f"❌ Неудача! {nick} ты проиграл {bet} феников\nПопробуй еще!")
        return
    set_balance(uid,bal-bet+win)
    await msg.edit_text(f"🎉 Тебе повезло {nick}! Ты выиграл {win} феников!")

# ================= БАЛАНС =================
@dp.message(lambda m: m.text.lower() in ["баланс","б"])
async def balance(m: types.Message):
    await m.answer(f"💰 {m.from_user.first_name}, баланс: {get_balance(m.from_user.id)} феников")

# ================= ПЕРЕДАЧА =================
@dp.message(lambda m: m.text.lower().startswith(("п ","передать ")))
async def transfer_coins(m: types.Message):
    sender_id=m.from_user.id; sender_nick=m.from_user.first_name; sender_balance=get_balance(sender_id)
    if not m.reply_to_message:
        await m.answer(f"{sender_nick}, выбери, кому ты хочешь передать феники"); return
    try: amount=int(m.text.split()[1])
    except: return
    if amount<=0: await m.answer(f"❌ {sender_nick}, укажи корректную сумму!"); return
    if amount>sender_balance: await m.answer(f"❌ {sender_nick}, недостаточно феников!"); return
    receiver=m.reply_to_message.from_user; receiver_id=receiver.id; receiver_nick=receiver.first_name
    set_balance(sender_id,sender_balance-amount)
    set_balance(receiver_id,get_balance(receiver_id)+amount)
    await m.answer(f"{sender_nick}, ты передал {amount} феников {receiver_nick}!")

# ================= УКРАСТЬ =================
@dp.message(lambda m: m.text.lower().startswith("украсть"))
async def steal_coins(m: types.Message):
    if m.from_user.id != OWNER_ID: return
    if not m.reply_to_message: return
    try: amount=int(m.text.split()[1])
    except: return
    target=m.reply_to_message.from_user
    target_balance=get_balance(target.id)
    stolen=min(amount,target_balance)
    if stolen<=0: return
    set_balance(target.id,target_balance-stolen)
    set_balance(m.from_user.id,get_balance(m.from_user.id)+stolen)
    await m.answer(f"Господин {m.from_user.first_name}, вы украли {stolen} феников у {target.first_name}!")

# ================= СТОП =================
@dp.message(lambda m: m.text.lower()=="стоп" and m.from_user.id==OWNER_ID)
async def stop_bot(m: types.Message):
    await m.answer("Бот остановлен по команде хозяина!")
    exit()

# ================= ДФЕНИКИ =================
@dp.message(lambda m: m.text.lower()=="дфеники")
async def daily_feni(m: types.Message):
    uid=m.from_user.id; nick=m.from_user.first_name
    can_take, wait=can_take_daily(uid)
    if can_take:
        take_daily(uid)
        await m.answer(f"💰 {nick}, ты получил {DAILY_AMOUNT} феников!")
    else:
        hours = wait//3600; minutes=(wait%3600)//60; seconds=wait%60
        await m.answer(f"❌ {nick}, ты уже получил свои феники! Возвращайся через {hours}ч {minutes}м {seconds}с")

# ================= ФУТБОЛ =================
@dp.message(lambda m: m.text.lower().startswith("футбол"))
async def football_game(m: types.Message):
    try:
        bet = int(m.text.split()[1])
    except:
        return
    uid = m.from_user.id
    nick = m.from_user.first_name
    bal = get_balance(uid)

    if bet < 5:
        await m.answer(f"❌ {nick}, минимальная ставка — 5 феников!")
        return
    if bet > bal:
        await m.answer(f"❌ {nick}, недостаточно феников!")
        return

    # Списываем ставку сразу
    set_balance(uid, bal-bet)

    # Сначала кидаем мяч ⚽️
    kick_msg = await m.answer("⚽️")

    # Ждём 3 секунды
    await asyncio.sleep(3)

    # Генерируем исход (гол или промах)
    goal = random.random() < 0.5  # 50% шанс

    if goal:
        profit = custom_round(bet * 0.2)
        total_win = bet + profit
        set_balance(uid, get_balance(uid) + total_win)
        await kick_msg.edit_text(f"⚽️ Гол! {nick}, ты забил мяч и выиграл {total_win} феников!")
    else:
        await kick_msg.edit_text(f"⚽️ Промах! {nick}, мяч не попал, ты проиграл {bet} феников!")

# ================= ПРОМОКОДЫ =================
# Структура: "код": [кол-во оставшихся использований, награда]
PROMO_CODES = {
    "кушайфеники": [10, 5],
    "рич": [1, 10000],
    "СтрипухаКороль": [3, 100]
}

# Создадим таблицу для отслеживания использований промокодов пользователями
sql.execute("""
CREATE TABLE IF NOT EXISTS promo_used (
    user_id INTEGER,
    promo_code TEXT
)
""")
db.commit()

@dp.message(lambda m: m.text.lower().startswith(("промокод ", "промо ")))
async def use_promo(m: types.Message):
    uid = m.from_user.id
    nick = m.from_user.first_name
    try:
        code = m.text.split()[1]
    except:
        return

    # Проверяем, существует ли промокод
    if code not in PROMO_CODES:
        await m.answer(f"{nick}, промокод не найден!")
        return

    # Проверяем, использовал ли пользователь этот промокод раньше
    sql.execute("SELECT * FROM promo_used WHERE user_id=? AND promo_code=?", (uid, code))
    if sql.fetchone():
        await m.answer(f"{nick} ошибка, нельзя использовать промокод повторно!")
        return

    # Проверяем, остались ли использования промокода
    if PROMO_CODES[code][0] <= 0:
        await m.answer(f"{nick}, промокод уже исчерпан!")
        return

    # Начисляем феники
    amount = PROMO_CODES[code][1]
    set_balance(uid, get_balance(uid) + amount)

    # Отмечаем пользователя как использовавшего промокод
    sql.execute("INSERT INTO promo_used (user_id, promo_code) VALUES (?,?)", (uid, code))
    db.commit()

    # Уменьшаем количество оставшихся использований промокода
    PROMO_CODES[code][0] -= 1

    await m.answer(f"{nick}, поздравляю, ты получил {amount}!")

# ================= RUN =================
if __name__=="__main__":
    asyncio.run(dp.start_polling(bot))
