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
    InputMediaPhoto,
)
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

LINKS_FILE = Path("links.json")
USERS_FILE = Path("users.json")
warnings.filterwarnings("ignore", category=PTBUserWarning)

DEFAULT_LINKS = {
    "mtn_1": "https://example.com/mtn-task1",
    "mtn_2": "https://example.com/mtn-task2",
    "glo_1": "https://example.com/glo-task1",
    "glo_2": "https://example.com/glo-task2",
    "airtel_1": "https://example.com/airtel-task1",
    "airtel_2": "https://example.com/airtel-task2",
}

# ⚠️ YOUR RAW GITHUB IMAGE LINKS
REMINDER_IMAGE_URL = "https://raw.githubusercontent.com/nomarddesk/surveybot/main/reference_images/ChatGPT%20Image%20Dec%2013%2C%202026%2C%2007_49_37%20PM.png"

REMINDER_TEXT = (
    "💰 **We give away a total of NGN1,000,000 daily!**\n\n"
    "Enter for a chance to win now for free. No charges apply. "
    "Just verify your network with us to get started."
)

# ---------- STATE CONSTANTS ----------
(
    SELECT_NETWORK,
    SHOW_OFFER_1,
    WAIT_PROOF_1,
    SHOW_OFFER_2,
    WAIT_PROOF_2,
    SELECT_GIFT,
    WAIT_CONTACT,
    ADMIN_MENU,
    ADMIN_WAIT_URL
) = range(9)

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- FILE STORAGE ----------
def load_links() -> dict:
    if LINKS_FILE.exists():
        with open(LINKS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    save_links(DEFAULT_LINKS)
    return DEFAULT_LINKS.copy()

def save_links(links: dict) -> None:
    with open(LINKS_FILE, "w", encoding="utf-8") as f:
        json.dump(links, f, indent=2)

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

links = load_links()

# ---------- USER FLOW ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    save_user(update.effective_user.id)
    
    await update.message.reply_text(
        "🚀 **Welcome to the Daily Airdrop Mission!**\n\n"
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
    await update.message.reply_text("Choose your network 👇", reply_markup=InlineKeyboardMarkup(keyboard))
    return SELECT_NETWORK

async def network_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    network = query.data.replace("net_", "")
    context.user_data["network"] = network
    offer_url = links.get(f"{network}_1", "#")

    # Catch BadRequest if user taps twice or message was deleted
    try:
        await query.edit_message_text(f"✅ Network Locked: **{network.upper()}**\n\n⏳ Loading Task 1...")
    except telegram.error.BadRequest:
        await context.bot.send_message(chat_id=query.message.chat_id, text=f"✅ Network Locked: **{network.upper()}**\n\n⏳ Loading Task 1...")
    
    await asyncio.sleep(1)

    await context.bot.send_message(
        chat_id=query.message.chat_id,
        text="📸 **How to complete this mission:**\n1. Click the link and verify.\n2. Confirm the subscription.\n3. Upload the SMS proof here."
    )
    
    try:
        media_group = [
            InputMediaPhoto(media="https://raw.githubusercontent.com/nomarddesk/surveybot/main/reference_images/subscription_page_example.png", caption="Step 1: Verify your number"),
            InputMediaPhoto(media="https://raw.githubusercontent.com/nomarddesk/surveybot/main/reference_images/success_page_example.png", caption="Step 2: Success page"),
            InputMediaPhoto(media="https://raw.githubusercontent.com/nomarddesk/surveybot/main/reference_images/sms_proof_example.png", caption="Step 3: SMS Proof")
        ]
        await context.bot.send_media_group(chat_id=query.message.chat_id, media=media_group)
    except Exception as e:
        logger.warning(f"Could not send images: {e}")

    await context.bot.send_message(
        chat_id=query.message.chat_id,
        text=(
            f"🔗 **TASK 1 LINK:** {offer_url}\n\n"
            "⚠️ **Note:** Ensure you have up to NGN250 airtime balance for verification."
        )
    )

    asyncio.create_task(countdown_offer_1(context, query.message.chat_id, offer_url))
    return SHOW_OFFER_1

async def countdown_offer_1(context: ContextTypes.DEFAULT_TYPE, chat_id: int, url: str):
    msg = await context.bot.send_message(
        chat_id=chat_id,
        text=f"⏳ **Task 1 Ending Soon:**\n{url}\n\nTime remaining: 30s"
    )
    
    for i in range(29, -1, -1):
        await asyncio.sleep(1)
        try:
            await msg.edit_text(text=f"⏳ **Task 1 Ending Soon:**\n{url}\n\nTime remaining: {i}s")
        except Exception:
            break 

    keyboard = [[InlineKeyboardButton("📸 I HAVE COMPLETED TASK 1", callback_data="done_task_1")]]
    try:
        await msg.edit_text(
            text="⏰ **Time is up!**\n\nIf you have the SMS confirmation, click below to submit it.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    except Exception:
        await context.bot.send_message(
            chat_id=chat_id,
            text="⏰ **Time is up!**\n\nIf you have the SMS confirmation, click below to submit it.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

async def ask_for_proof_1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    
    try:
        await query.edit_message_text("📤 Upload your **SMS confirmation screenshot** for Task 1.")
    except telegram.error.BadRequest:
        await context.bot.send_message(chat_id=query.message.chat_id, text="📤 Upload your **SMS confirmation screenshot** for Task 1.")
        
    return WAIT_PROOF_1

async def receive_proof_1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    photo = update.message.photo[-1]
    network = context.user_data.get('network', 'unknown')

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=photo.file_id,
                caption=f"📸 **TASK 1 PROOF** from {user.full_name} (@{user.username})\nNetwork: {network}",
            )
        except Exception as e:
            logger.error(f"Failed to send proof to admin {admin_id}: {e}")

    msg = await update.message.reply_text("⏳ **Verifying Task 1 submission...** Please wait.")
    await asyncio.sleep(5)
    try:
        await msg.edit_text("⏳ **Verifying Task 1...** Cross-checking with network provider.")
    except Exception:
        pass
    await asyncio.sleep(5)

    task_2_url = links.get(f"{network}_2", "#")
    keyboard = [[InlineKeyboardButton("🚀 COMPLETE BONUS TASK TO VERIFY INSTANTLY", callback_data="start_task_2")]]
    
    await update.message.reply_text(
        "⚠️ **Verification Pending:** High traffic detected on Task 1.\n\n"
        "To bypass the queue and secure your reward instantly, you must complete this quick **Bonus Task (Task 2)**.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return SHOW_OFFER_2

async def start_task_2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    
    network = context.user_data.get("network", "unknown")
    offer_url = links.get(f"{network}_2", "#")

    try:
        await query.edit_message_text(
            f"🔗 **TASK 2 LINK:** {offer_url}\n\n"
            "⚠️ **Note:** Same as before, ensure you have airtime balance to verify."
        )
    except telegram.error.BadRequest:
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=f"🔗 **TASK 2 LINK:** {offer_url}\n\n"
            "⚠️ **Note:** Same as before, ensure you have airtime balance to verify."
        )
    
    asyncio.create_task(countdown_offer_2(context, query.message.chat_id, offer_url))
    return SHOW_OFFER_2

async def countdown_offer_2(context: ContextTypes.DEFAULT_TYPE, chat_id: int, url: str):
    msg = await context.bot.send_message(
        chat_id=chat_id,
        text=f"⏳ **Bonus Task Ending Soon:**\n{url}\n\nTime remaining: 30s"
    )
    
    for i in range(29, -1, -1):
        await asyncio.sleep(1)
        try:
            await msg.edit_text(text=f"⏳ **Bonus Task Ending Soon:**\n{url}\n\nTime remaining: {i}s")
        except Exception:
            break 

    keyboard = [[InlineKeyboardButton("📸 I HAVE COMPLETED TASK 2", callback_data="done_task_2")]]
    try:
        await msg.edit_text(
            text="⏰ **Time is up!**\n\nIf you have the SMS confirmation for Task 2, click below.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    except Exception:
        await context.bot.send_message(
            chat_id=chat_id,
            text="⏰ **Time is up!**\n\nIf you have the SMS confirmation for Task 2, click below.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

async def ask_for_proof_2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    
    try:
        await query.edit_message_text("📤 Upload your **SMS confirmation screenshot** for Task 2.")
    except telegram.error.BadRequest:
        await context.bot.send_message(chat_id=query.message.chat_id, text="📤 Upload your **SMS confirmation screenshot** for Task 2.")
        
    return WAIT_PROOF_2

async def receive_proof_2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    photo = update.message.photo[-1]
    network = context.user_data.get('network', 'unknown')

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=photo.file_id,
                caption=f"📸 **TASK 2 PROOF** from {user.full_name} (@{user.username})\nNetwork: {network}",
            )
        except Exception as e:
            logger.error(f"Failed to send proof to admin {admin_id}: {e}")

    await update.message.reply_text("✅ **Both tasks received!** We are finalizing your reward...")
    await asyncio.sleep(2)

    await update.message.reply_text("🎁 **Congratulations! You qualify for a reward.**\n\nWhich gift do you prefer?")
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
            f"🎁 You chose **{choice}**.\n\n"
            "Please share your mobile number so we can credit your reward."
        )
    except telegram.error.BadRequest:
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=f"🎁 You chose **{choice}**.\n\n"
            "Please share your mobile number so we can credit your reward."
        )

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
                text=f"📞 **CONTACT** from {update.effective_user.full_name}:\n"
                     f"Phone: {phone}\n"
                     f"Gift: {context.user_data.get('gift', 'unknown')}",
            )
        except Exception as e:
            logger.error(f"Failed to send contact to admin {admin_id}: {e}")

    await update.message.reply_text(
        "✅ Thank you! Your details have been received.\n\n"
        "⏳ We will verify your submission within **24 hours**. "
        "You will receive a confirmation message once your reward is processed."
    )

    job_queue = context.application.job_queue
    job_queue.run_once(
        send_2hr_reminder,
        when=2 * 3600,
        chat_id=update.effective_chat.id,
        name=f"reminder_{update.effective_chat.id}",
    )
    return ConversationHandler.END

# ---------- REMINDER JOBS ----------
async def send_2hr_reminder(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    try:
        await context.bot.send_photo(
            chat_id=job.chat_id,
            photo=REMINDER_IMAGE_URL,
            caption=REMINDER_TEXT,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🚀 Start New Mission", callback_data="net_mtn")]])
        )
    except Exception as e:
        logger.error(f"Failed to send 2hr reminder: {e}")

async def daily_broadcast(context: ContextTypes.DEFAULT_TYPE):
    users = load_users()
    logger.info(f"Starting daily broadcast to {len(users)} users.")
    
    for user_id in users:
        try:
            await context.bot.send_photo(
                chat_id=user_id,
                photo=REMINDER_IMAGE_URL,
                caption=REMINDER_TEXT,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🚀 Start New Mission", callback_data="net_mtn")]])
            )
            await asyncio.sleep(0.1)
        except Exception:
            pass

# ---------- ADMIN PANEL ----------
async def admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ You are not authorised.")
        return ConversationHandler.END

    keyboard = [
        [InlineKeyboardButton("MTN Task 1", callback_data="edit_mtn_1"), InlineKeyboardButton("MTN Task 2", callback_data="edit_mtn_2")],
        [InlineKeyboardButton("GLO Task 1", callback_data="edit_glo_1"), InlineKeyboardButton("GLO Task 2", callback_data="edit_glo_2")],
        [InlineKeyboardButton("AIRTEL Task 1", callback_data="edit_airtel_1"), InlineKeyboardButton("AIRTEL Task 2", callback_data="edit_airtel_2")],
        [InlineKeyboardButton("Done", callback_data="admin_done")],
    ]
    await update.message.reply_text("🛠 **Admin Panel** – choose which link to edit:", reply_markup=InlineKeyboardMarkup(keyboard))
    return ADMIN_MENU

async def admin_edit_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "admin_done":
        try:
            await query.edit_message_text("✅ Admin panel closed.")
        except telegram.error.BadRequest:
            pass
        return ConversationHandler.END

    link_key = query.data.replace("edit_", "")
    context.user_data["admin_edit_link"] = link_key
    
    try:
        await query.edit_message_text(f"✏️ Send the new URL for **{link_key.replace('_', ' ').upper()}**.")
    except telegram.error.BadRequest:
        await context.bot.send_message(chat_id=query.message.chat_id, text=f"✏️ Send the new URL for **{link_key.replace('_', ' ').upper()}**.")
        
    return ADMIN_WAIT_URL

async def admin_save_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    new_url = update.message.text.strip()
    link_key = context.user_data.get("admin_edit_link")

    if not link_key:
        await update.message.reply_text("❌ Something went wrong. Use /admin again.")
        return ConversationHandler.END

    links[link_key] = new_url
    save_links(links)
    await update.message.reply_text(f"✅ Link for **{link_key.replace('_', ' ').upper()}** updated to:\n{new_url}")
    return await admin_start(update, context)

# ---------- MAIN ----------
def main() -> None:
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN environment variable is missing!")
        return
        
    application = Application.builder().token(BOT_TOKEN).build()

    user_conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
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

    admin_conv = ConversationHandler(
        entry_points=[CommandHandler("admin", admin_start)],
        states={
            ADMIN_MENU: [CallbackQueryHandler(admin_edit_choice, pattern="^(edit_|admin_done)")],
            ADMIN_WAIT_URL: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_save_link)],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )

    application.add_handler(user_conv)
    application.add_handler(admin_conv)

    job_queue = application.job_queue
    if job_queue:
        job_queue.run_repeating(daily_broadcast, interval=86400, first=60)

    logger.info("Bot is running...")
    application.run_polling()

if __name__ == "__main__":
    main()
