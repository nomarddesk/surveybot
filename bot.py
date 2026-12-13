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

# ---------- CONFIG (Reads from Railway Environment Variables) ----------
BOT_TOKEN = os.environ.get("BOT_TOKEN")

# Parse ADMIN_IDS in case you put multiple comma-separated IDs in Railway
admin_env = os.environ.get("ADMIN_IDS", "0")
ADMIN_IDS = [int(x.strip()) for x in admin_env.split(",") if x.strip().isdigit()]

LINKS_FILE = Path("links.json")

# Hide the "per_message" warning from the logs
warnings.filterwarnings("ignore", category=PTBUserWarning)

# Default links (admin can change them later)
DEFAULT_LINKS = {
    "mtn": "https://example.com/mtn-offer",
    "glo": "https://example.com/glo-offer",
    "airtel": "https://example.com/airtel-offer",
}

# ---------- STATE CONSTANTS ----------
(
    SELECT_NETWORK,
    SHOW_OFFER,
    WAIT_PROOF,
    WAIT_SMS_PROOF,
    SELECT_GIFT,
    WAIT_CONTACT,
    ADMIN_MENU,
    ADMIN_WAIT_URL
) = range(8)

# ---------- LOGGING ----------
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ---------- LINK STORAGE ----------
def load_links() -> dict:
    if LINKS_FILE.exists():
        with open(LINKS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    save_links(DEFAULT_LINKS)
    return DEFAULT_LINKS.copy()

def save_links(links: dict) -> None:
    with open(LINKS_FILE, "w", encoding="utf-8") as f:
        json.dump(links, f, indent=2)

links = load_links()

# ---------- HELPER: DELETE MESSAGE AFTER DELAY ----------
async def delete_later(bot, chat_id: int, message_id: int, delay: int):
    await asyncio.sleep(delay)
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception:
        pass   # message already deleted or bot lacks permission

# ---------- USER FLOW ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Entry point – welcome message + network buttons."""
    await update.message.reply_text(
        "🎉 You’re one step away to earn up to NGN300,000!\n\n"
        "Please select your mobile network:"
    )

    keyboard = [
        [
            InlineKeyboardButton("MTN", callback_data="net_mtn"),
            InlineKeyboardButton("GLO", callback_data="net_glo"),
            InlineKeyboardButton("AIRTEL", callback_data="net_airtel"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "Choose your network 👇", reply_markup=reply_markup
    )
    return SELECT_NETWORK

async def network_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """User picked a network – remove buttons, show offer link."""
    query = update.callback_query
    await query.answer()

    network = query.data.replace("net_", "")          # mtn / glo / airtel
    context.user_data["network"] = network
    offer_url = links.get(network, "#")

    # Remove the network buttons
    await query.edit_message_text(
        f"✅ You selected **{network.upper()}**.\n\n"
        f"🔗 Verify your network here: {offer_url}\n\n"
        "⚠️ **Note:** Please make sure you have up to NGN250 airtime balance "
        "to participate in this game offer.\n\n"
        "📌 Visit our sponsor website, register your number and verify, "
        "then submit a screenshot of the successful subscription here."
    )

    # Send example image, then delete it after 3 seconds
    example_caption = "📸 Example of the screenshot you need to submit."
    try:
        img_msg = await context.bot.send_photo(
            chat_id=query.message.chat_id,
            photo="https://i.imgur.com/example.png",   # <-- REPLACE WITH YOUR IMAGE URL
            caption=example_caption,
        )
        asyncio.create_task(
            delete_later(context.bot, query.message.chat_id, img_msg.message_id, 3)
        )
    except Exception as e:
        logger.warning("Could not send example image: %s", e)

    # Show the offer link again with a 30‑second countdown
    asyncio.create_task(
        countdown_offer(context, query.message.chat_id, offer_url)
    )

    return SHOW_OFFER

async def countdown_offer(context: ContextTypes.DEFAULT_TYPE, chat_id: int, url: str):
    """Edit a message every second to show a 30‑s countdown."""
    msg = await context.bot.send_message(
        chat_id=chat_id,
        text=f"⏳ Offer link: {url}\n\nTime remaining: 30s",
    )
    for i in range(29, -1, -1):
        await asyncio.sleep(1)
        try:
            await msg.edit_text(
                text=f"⏳ Offer link: {url}\n\nTime remaining: {i}s"
            )
        except Exception:
            break   # message deleted or edited externally

    # When countdown ends, show the “I have done it” button
    keyboard = [[InlineKeyboardButton("✅ I have done it", callback_data="done_proof")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    try:
        await msg.edit_text(
            text="⏰ Time is up! If you have completed the offer, press the button below.",
            reply_markup=reply_markup,
        )
    except Exception:
        await context.bot.send_message(
            chat_id=chat_id,
            text="⏰ Time is up! If you have completed the offer, press the button below.",
            reply_markup=reply_markup,
        )

async def ask_for_proof(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """User pressed ‘I have done it’ – ask for proof screenshot."""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "📤 Please upload your **proof of subscription** (screenshot)."
    )
    return WAIT_PROOF

async def receive_proof(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """First screenshot received – forward to admin, then ask for SMS proof."""
    user = update.effective_user
    photo = update.message.photo[-1]   # highest resolution

    # Forward to all admins
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=photo.file_id,
                caption=f"📸 Proof from {user.full_name} (@{user.username})\n"
                        f"Network: {context.user_data.get('network', 'unknown')}",
            )
        except Exception as e:
            logger.error(f"Failed to send proof to admin {admin_id}: {e}")

    await update.message.reply_text(
        "🎉 Congratulations! We are verifying you…"
    )
    await asyncio.sleep(2)

    await update.message.reply_text(
        "📨 Now please upload the **SMS confirmation screenshot**."
    )
    return WAIT_SMS_PROOF

async def receive_sms_proof(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Second screenshot (SMS) received – forward to admin, then gift choice."""
    user = update.effective_user
    photo = update.message.photo[-1]

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=photo.file_id,
                caption=f"📨 SMS proof from {user.full_name} (@{user.username})",
            )
        except Exception as e:
            logger.error(f"Failed to send SMS proof to admin {admin_id}: {e}")

    await update.message.reply_text(
        "✅ Your reward is on its way!\n\n"
        "Which gift do you prefer?"
    )

    keyboard = [
        [
            InlineKeyboardButton("💰 Cash up to ₦10,000", callback_data="gift_cash"),
            InlineKeyboardButton("📱 Airtime worth ₦10,000", callback_data="gift_airtime"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "Choose your reward 👇", reply_markup=reply_markup
    )
    return SELECT_GIFT

async def gift_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """User selected cash or airtime – ask for mobile number."""
    query = update.callback_query
    await query.answer()

    choice = "Cash" if query.data == "gift_cash" else "Airtime"
    context.user_data["gift"] = choice

    await query.edit_message_text(
        f"🎁 You chose **{choice}**.\n\n"
        "Please share your mobile number so we can credit your reward."
    )
    # Ask for contact
    contact_button = KeyboardButton("📞 Share my number", request_contact=True)
    reply_markup = ReplyKeyboardMarkup(
        [[contact_button]], one_time_keyboard=True, resize_keyboard=True
    )
    await query.message.reply_text(
        "Tap the button below to share your number 👇",
        reply_markup=reply_markup,
    )
    return WAIT_CONTACT

async def receive_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """User shared contact – send 24‑hr verification message and schedule reminder."""
    contact = update.message.contact
    phone = contact.phone_number if contact else "not provided"

    # Forward contact to admin
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=f"📞 Contact from {update.effective_user.full_name} (@{update.effective_user.username}):\n"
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

    # Schedule a 2‑hour reminder (in seconds: 2 * 3600)
    job_queue = context.application.job_queue
    job_queue.run_once(
        send_reminder,
        when=2 * 3600,
        chat_id=update.effective_chat.id,
        name=f"reminder_{update.effective_chat.id}",
    )

    return ConversationHandler.END

async def send_reminder(context: ContextTypes.DEFAULT_TYPE):
    """Job that fires 2 hours later."""
    job = context.job
    await context.bot.send_message(
        chat_id=job.chat_id,
        text="⏰ Reminder: You can do the campaign again now to earn more!",
    )

# ---------- ADMIN PANEL ----------
async def admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Only the admin can use /admin."""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ You are not authorised.")
        return ConversationHandler.END

    keyboard = [
        [InlineKeyboardButton("Edit MTN link", callback_data="edit_mtn")],
        [InlineKeyboardButton("Edit GLO link", callback_data="edit_glo")],
        [InlineKeyboardButton("Edit AIRTEL link", callback_data="edit_airtel")],
        [InlineKeyboardButton("Done", callback_data="admin_done")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "🛠 **Admin Panel** – choose which link to edit:",
        reply_markup=reply_markup,
    )
    return ADMIN_MENU

async def admin_edit_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Admin pressed a network button – ask for new URL."""
    query = update.callback_query
    await query.answer()

    if query.data == "admin_done":
        await query.edit_message_text("✅ Admin panel closed.")
        return ConversationHandler.END

    network = query.data.replace("edit_", "")
    context.user_data["admin_edit_network"] = network

    await query.edit_message_text(
        f"✏️ Send the new **{network.upper()}** link (URL)."
    )
    return ADMIN_WAIT_URL

async def admin_save_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Save the new URL sent by admin."""
    new_url = update.message.text.strip()
    network = context.user_data.get("admin_edit_network")

    if not network:
        await update.message.reply_text("❌ Something went wrong. Use /admin again.")
        return ConversationHandler.END

    links[network] = new_url
    save_links(links)

    await update.message.reply_text(
        f"✅ Link for **{network.upper()}** updated to:\n{new_url}"
    )
    # Return to admin menu
    return await admin_start(update, context)

# ---------- MAIN ----------
def main() -> None:
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN environment variable is missing!")
        return
        
    application = Application.builder().token(BOT_TOKEN).build()

    # ---- User conversation ----
    user_conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            SELECT_NETWORK: [
                CallbackQueryHandler(network_chosen, pattern="^net_")
            ],
            SHOW_OFFER: [
                CallbackQueryHandler(ask_for_proof, pattern="^done_proof$")
            ],
            WAIT_PROOF: [
                MessageHandler(filters.PHOTO, receive_proof)
            ],
            WAIT_SMS_PROOF: [
                MessageHandler(filters.PHOTO, receive_sms_proof)
            ],
            SELECT_GIFT: [
                CallbackQueryHandler(gift_chosen, pattern="^gift_")
            ],
            WAIT_CONTACT: [
                MessageHandler(filters.CONTACT, receive_contact)
            ],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )

    # ---- Admin conversation ----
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

    logger.info("Bot is running...")
    application.run_polling()

if __name__ == "__main__":
    main()
