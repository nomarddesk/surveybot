import os
import asyncio
import json
import logging
import warnings
from pathlib import Path

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.constants import ChatAction
from telegram.warnings import PTBUserWarning
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)
import telegram.error

# ---------- CONFIG ----------
BOT_TOKEN = os.environ.get("BOT_TOKEN")

admin_env = os.environ.get("ADMIN_IDS", "0")
ADMIN_IDS = [int(x.strip()) for x in admin_env.split(",") if x.strip().isdigit()]

USERS_FILE = Path("users.json")
warnings.filterwarnings("ignore", category=PTBUserWarning)

MTN_TASK_1 = os.environ.get("MTN_TASK_1", "https://example.com")
MTN_TASK_2 = os.environ.get("MTN_TASK_2", "https://example.com")
GLO_TASK_1 = os.environ.get("GLO_TASK_1", "https://example.com")
GLO_TASK_2 = os.environ.get("GLO_TASK_2", "https://example.com")
AIRTEL_TASK_1 = os.environ.get("AIRTEL_TASK_1", "https://example.com")
AIRTEL_TASK_2 = os.environ.get("AIRTEL_TASK_2", "https://example.com")

REMINDER_IMAGE_URL = "https://raw.githubusercontent.com/nomarddesk/surveybot/main/reference_images/ChatGPT%20Image%20Dec%2013%2C%202026%2C%2007_49_37%20PM.png"

# ---------- STATE CONSTANTS ----------
(
    SELECT_NETWORK,
    SHOW_OFFER_1,
    WAIT_PROOF_1,
    SHOW_OFFER_2,
    WAIT_PROOF_2,
    SELECT_GIFT,
    WAIT_CONTACT
) = range(7)

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- FILE STORAGE (USERS) ----------
def load_users() -> set:
    if USERS_FILE.exists():
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_user(user_id: int):
    users = load_users()
    users.add(user_id)
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(users), f)

# ---------- CLEAN CHAT HELPER ----------
async def clean_previous_messages(context: ContextTypes.DEFAULT_TYPE, chat_id: int):
    msgs = context.user_data.get("msgs_to_delete", [])
    for msg_id in msgs:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except Exception:
            pass
    context.user_data["msgs_to_delete"] = []

# ---------- USER FLOW ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    save_user(update.effective_user.id)
    context.user_data["msgs_to_delete"] = []
    
    msg1 = await update.message.reply_text(
        "🚀 Welcome to the Daily Airdrop Mission!\n\n"
        "You are one step away to earn up to NGN300,000.\n"
        "Select your network to begin Task 1:"
    )
    keyboard = [
        [
            InlineKeyboardButton("🟡 MTN", callback_data="net_mtn"),
            InlineKeyboardButton("🟢 GLO", callback_data="net_glo"),
            InlineKeyboardButton("🔴 AIRTEL", callback_data="net_airtel"),
        ]
    ]
    msg2 = await update.message.reply_text("Choose your network 👇", reply_markup=InlineKeyboardMarkup(keyboard))
    context.user_data["msgs_to_delete"].extend([msg1.message_id, msg2.message_id])
    return SELECT_NETWORK

async def start_mission_from_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Triggered when user clicks 'Start New Mission' on a reminder."""
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    
    context.user_data.clear()
    context.user_data["msgs_to_delete"] = []
    
    try:
        await query.message.delete()
    except Exception:
        pass

    msg1 = await context.bot.send_message(
        chat_id=chat_id,
        text="🚀 Welcome back to the Daily Airdrop Mission!\n\n"
             "You are one step away to earn up to NGN300,000.\n"
             "Select your network to begin Task 1:"
    )
    keyboard = [
        [
            InlineKeyboardButton("🟡 MTN", callback_data="net_mtn"),
            InlineKeyboardButton("🟢 GLO", callback_data="net_glo"),
            InlineKeyboardButton("🔴 AIRTEL", callback_data="net_airtel"),
        ]
    ]
    msg2 = await context.bot.send_message(
        chat_id=chat_id,
        text="Choose your network 👇",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    context.user_data["msgs_to_delete"].extend([msg1.message_id, msg2.message_id])
    return SELECT_NETWORK

async def network_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id

    network = query.data.replace("net_", "")
    context.user_data["network"] = network

    if network == "mtn":
        offer_url = MTN_TASK_1
    elif network == "glo":
        offer_url = GLO_TASK_1
    else:
        offer_url = AIRTEL_TASK_1

    await clean_previous_messages(context, chat_id)

    msg1 = await context.bot.send_message(chat_id=chat_id, text=f"✅ Network Locked: {network.upper()}\n\n⏳ Loading Task 1...")
    context.user_data["msgs_to_delete"].append(msg1.message_id)
    
    await asyncio.sleep(1)

    msg2 = await context.bot.send_message(
        chat_id=chat_id,
        text="📸 How to complete this mission:\n1. Click the link and verify.\n2. Confirm the subscription.\n3. Upload the SMS proof here."
    )
    context.user_data["msgs_to_delete"].append(msg2.message_id)
    
    try:
        p1 = await context.bot.send_photo(chat_id=chat_id, photo="https://raw.githubusercontent.com/nomarddesk/surveybot/main/reference_images/subscription_page_example.png", caption="Step 1: Verify your number")
        context.user_data["msgs_to_delete"].append(p1.message_id)
        await asyncio.sleep(4)
        
        p2 = await context.bot.send_photo(chat_id=chat_id, photo="https://raw.githubusercontent.com/nomarddesk/surveybot/main/reference_images/success_page_example.png", caption="Step 2: Success page")
        context.user_data["msgs_to_delete"].append(p2.message_id)
        await asyncio.sleep(4)
        
        p3 = await context.bot.send_photo(chat_id=chat_id, photo="https://raw.githubusercontent.com/nomarddesk/surveybot/main/reference_images/sms_proof_example.png", caption="Step 3: SMS Proof")
        context.user_data["msgs_to_delete"].append(p3.message_id)
        await asyncio.sleep(2)
    except Exception as e:
        logger.warning(f"Could not send images: {e}")

    keyboard = [[InlineKeyboardButton("👉 START TASK 1 NOW", url=offer_url)]]
    msg3 = await context.bot.send_message(
        chat_id=chat_id,
        text="⚠️ Note: Ensure you have up to NGN250 airtime balance for verification.\n\nClick the button below to open your Task 1 link:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    context.user_data["msgs_to_delete"].append(msg3.message_id)

    asyncio.create_task(countdown_offer_1(context, chat_id, offer_url))
    return SHOW_OFFER_1

async def countdown_offer_1(context: ContextTypes.DEFAULT_TYPE, chat_id: int, url: str):
    keyboard = [[InlineKeyboardButton("🚀 Go to Task 1 Link", url=url)]]
    msg = await context.bot.send_message(
        chat_id=chat_id,
        text="⏳ Task 1 Ending Soon:\nTime remaining: 30s",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    context.user_data["msgs_to_delete"].append(msg.message_id)
    
    for i in range(29, -1, -1):
        await asyncio.sleep(1)
        try:
            await msg.edit_text(text=f"⏳ Task 1 Ending Soon:\nTime remaining: {i}s", reply_markup=InlineKeyboardMarkup(keyboard))
        except Exception:
            break 

    keyboard_done = [[InlineKeyboardButton("📸 I HAVE COMPLETED TASK 1", callback_data="done_task_1")]]
    try:
        await msg.edit_text(
            text="⏰ Time is up!\n\nIf you have the SMS confirmation, click below to submit it.",
            reply_markup=InlineKeyboardMarkup(keyboard_done),
        )
    except Exception:
        pass

async def ask_for_proof_1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    
    await clean_previous_messages(context, chat_id)
    
    msg = await context.bot.send_message(chat_id=chat_id, text="📤 Upload your SMS confirmation screenshot for Task 1.")
    context.user_data["msgs_to_delete"].append(msg.message_id)
    return WAIT_PROOF_1

async def receive_proof_1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    photo = update.message.photo[-1]
    network = context.user_data.get('network', 'unknown')
    chat_id = update.effective_chat.id

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=photo.file_id,
                caption=f"📸 TASK 1 PROOF from {user.full_name} (@{user.username})\nNetwork: {network}",
            )
        except Exception as e:
            logger.error(f"Failed to send proof to admin {admin_id}: {e}")

    await clean_previous_messages(context, chat_id)
    
    msg = await update.message.reply_text("⏳ Verifying Task 1 submission... Please wait.")
    await asyncio.sleep(5)
    try:
        await msg.edit_text("⏳ Verifying Task 1... Cross-checking with network provider.")
    except Exception:
        pass
    await asyncio.sleep(5)

    if network == "mtn":
        task_2_url = MTN_TASK_2
    elif network == "glo":
        task_2_url = GLO_TASK_2
    else:
        task_2_url = AIRTEL_TASK_2

    keyboard = [[InlineKeyboardButton("🚀 COMPLETE BONUS TASK TO VERIFY INSTANTLY", callback_data="start_task_2")]]
    
    msg = await update.message.reply_text(
        "⚠️ Verification Pending: High traffic detected on Task 1.\n\n"
        "To bypass the queue and secure your reward instantly, you must complete this quick Bonus Task (Task 2).",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    context.user_data["msgs_to_delete"].append(msg.message_id)
    return SHOW_OFFER_2

async def start_task_2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    
    network = context.user_data.get("network", "unknown")
    
    if network == "mtn":
        offer_url = MTN_TASK_2
    elif network == "glo":
        offer_url = GLO_TASK_2
    else:
        offer_url = AIRTEL_TASK_2

    await clean_previous_messages(context, chat_id)

    keyboard = [[InlineKeyboardButton("👉 START TASK 2 NOW", url=offer_url)]]
    msg = await context.bot.send_message(
        chat_id=chat_id,
        text="⚠️ Note: Same as before, ensure you have airtime balance to verify.\n\nClick the button below to open your Task 2 link:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    context.user_data["msgs_to_delete"].append(msg.message_id)

    asyncio.create_task(countdown_offer_2(context, chat_id, offer_url))
    return SHOW_OFFER_2

async def countdown_offer_2(context: ContextTypes.DEFAULT_TYPE, chat_id: int, url: str):
    keyboard = [[InlineKeyboardButton("🚀 Go to Task 2 Link", url=url)]]
    msg = await context.bot.send_message(
        chat_id=chat_id,
        text="⏳ Bonus Task Ending Soon:\nTime remaining: 30s",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    context.user_data["msgs_to_delete"].append(msg.message_id)
    
    for i in range(29, -1, -1):
        await asyncio.sleep(1)
        try:
            await msg.edit_text(text=f"⏳ Bonus Task Ending Soon:\nTime remaining: {i}s", reply_markup=InlineKeyboardMarkup(keyboard))
        except Exception:
            break 

    keyboard_done = [[InlineKeyboardButton("📸 I HAVE COMPLETED TASK 2", callback_data="done_task_2")]]
    try:
        await msg.edit_text(
            text="⏰ Time is up!\n\nIf you have the SMS confirmation for Task 2, click below.",
            reply_markup=InlineKeyboardMarkup(keyboard_done),
        )
    except Exception:
        pass

async def ask_for_proof_2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    
    await clean_previous_messages(context, chat_id)
    
    msg = await context.bot.send_message(chat_id=chat_id, text="📤 Upload your SMS confirmation screenshot for Task 2.")
    context.user_data["msgs_to_delete"].append(msg.message_id)
    return WAIT_PROOF_2

async def receive_proof_2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    photo = update.message.photo[-1]
    network = context.user_data.get('network', 'unknown')
    chat_id = update.effective_chat.id

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=photo.file_id,
                caption=f"📸 TASK 2 PROOF from {user.full_name} (@{user.username})\nNetwork: {network}",
            )
        except Exception as e:
            logger.error(f"Failed to send proof to admin {admin_id}: {e}")

    await clean_previous_messages(context, chat_id)

    await update.message.reply_text("✅ Both tasks received! We are finalizing your reward...")
    await asyncio.sleep(2)

    await update.message.reply_text("🎁 Congratulations! You qualify for a reward.\n\nWhich gift do you prefer?")
    keyboard = [
        [
            InlineKeyboardButton("💰 Cash up to ₦10,000", callback_data="gift_cash"),
            InlineKeyboardButton("📱 Airtime worth ₦10,000", callback_data="gift_airtime"),
        ]
    ]
    await update.message.reply_text("Choose your reward 👇", reply_markup=InlineKeyboardMarkup(keyboard))
    return SELECT_GIFT

async def gift_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    choice = "Cash" if query.data == "gift_cash" else "Airtime"
    context.user_data["gift"] = choice

    try:
        await query.edit_message_text(
            f"🎁 You chose {choice}.\n\n"
            "Please share your mobile number so we can credit your reward."
        )
    except telegram.error.BadRequest:
        pass

    contact_button = KeyboardButton("📞 Share my number", request_contact=True)
    reply_markup = ReplyKeyboardMarkup([[contact_button]], one_time_keyboard=True, resize_keyboard=True)
    await query.message.reply_text("Tap the button below to share your number 👇", reply_markup=reply_markup)
    return WAIT_CONTACT

async def receive_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    contact = update.message.contact
    phone = contact.phone_number if contact else "not provided"

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=f"📞 CONTACT from {update.effective_user.full_name}:\n"
                     f"Phone: {phone}\n"
                     f"Gift: {context.user_data.get('gift', 'unknown')}",
            )
        except Exception as e:
            logger.error(f"Failed to send contact to admin {admin_id}: {e}")

    # Remove the reply keyboard (Share Button) immediately
    await update.message.reply_text(
        "✅ Thank you! Your details have been received.\n\n"
        "⏳ We will verify your submission within 24 hours. "
        "You will receive a confirmation message once your reward is processed.",
        reply_markup=ReplyKeyboardRemove()
    )

    job_queue = context.application.job_queue
    job_queue.run_once(
        send_2hr_reminder,
        when=2 * 3600,  # 2 hours
        chat_id=update.effective_chat.id,
        name=f"reminder_{update.effective_chat.id}",
    )
    return ConversationHandler.END

# ---------- REMINDER JOBS ----------
async def trigger_reminder(chat_id, context):
    try:
        # 1. "hi,"
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        await asyncio.sleep(1)
        await context.bot.send_message(chat_id=chat_id, text="hi,")
        await asyncio.sleep(2)

        # 2. "hello,"
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        await context.bot.send_message(chat_id=chat_id, text="hello,")
        await asyncio.sleep(2)

        # 3. "you have one more change"
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        await context.bot.send_message(chat_id=chat_id, text="you have one more change")
        await asyncio.sleep(2)

        # 4. "verify your number now."
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        await context.bot.send_message(chat_id=chat_id, text="verify your number now.")
        await asyncio.sleep(2)

        # 5. Send the image with the button
        await context.bot.send_photo(
            chat_id=chat_id,
            photo=REMINDER_IMAGE_URL,
            caption="💰 We give away a total of NGN1,000,000 daily!\n\nEnter for a chance to win now for free. No charges apply.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🚀 Start New Mission", callback_data="restart_mission")]])
        )
    except Exception as e:
        logger.error(f"Failed to send reminder: {e}")

async def send_2hr_reminder(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    await trigger_reminder(job.chat_id, context)

async def cmd_test_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Testing the reminder now...")
    await trigger_reminder(update.effective_chat.id, context)

async def daily_broadcast(context: ContextTypes.DEFAULT_TYPE):
    users = load_users()
    logger.info(f"Starting daily broadcast to {len(users)} users.")
    
    for user_id in users:
        try:
            await trigger_reminder(user_id, context)
            await asyncio.sleep(0.1)
        except Exception:
            pass

# ---------- ERROR HANDLER ----------
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log the error and optionally notify the user."""
    if isinstance(context.error, telegram.error.Conflict):
        logger.warning("⚠️ 409 Conflict: Two bot instances are running! Please stop the extra bot.")
    else:
        logger.error(msg="Exception while handling an update:", exc_info=context.error)

# ---------- MAIN ----------
def main() -> None:
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN environment variable is missing!")
        return
        
    application = Application.builder().token(BOT_TOKEN).build()

    user_conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CallbackQueryHandler(start_mission_from_reminder, pattern="^restart_mission$")
        ],
        states={
            SELECT_NETWORK: [CallbackQueryHandler(network_chosen, pattern="^net_")],
            SHOW_OFFER_1: [CallbackQueryHandler(ask_for_proof_1, pattern="^done_task_1$")],
            WAIT_PROOF_1: [MessageHandler(filters.PHOTO, receive_proof_1)],
            SHOW_OFFER_2: [CallbackQueryHandler(start_task_2, pattern="^start_task_2$"), CallbackQueryHandler(ask_for_proof_2, pattern="^done_task_2$")],
            WAIT_PROOF_2: [MessageHandler(filters.PHOTO, receive_proof_2)],
            SELECT_GIFT: [CallbackQueryHandler(gift_chosen, pattern="^gift_")],
            WAIT_CONTACT: [MessageHandler(filters.CONTACT, receive_contact)],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )

    application.add_handler(user_conv)
    application.add_handler(CommandHandler("test_reminder", cmd_test_reminder))
    
    # Register the error handler to catch 409 Conflicts gracefully
    application.add_error_handler(error_handler)

    job_queue = application.job_queue
    if job_queue:
        job_queue.run_repeating(daily_broadcast, interval=86400, first=60)

    logger.info("Bot is running...")
    application.run_polling()

if __name__ == "__main__":
    main()
