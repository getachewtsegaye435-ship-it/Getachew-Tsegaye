import os
import sqlite3
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ContextTypes, filters
)

TOKEN = os.getenv("BOT_TOKEN")
DB_PATH = os.getenv("DB_PATH", "good_investor.db")

QUIZZES = [
    {
        "question": "Which of these is a good way to protect your online account?",
        "options": ["Share your password with friends", "Use a strong, unique password", "Use the same password everywhere"],
        "answer": 1,
        "explanation": "A strong, unique password helps protect your account."
    },
    {
        "question": "What should you do if an online task asks you to pay a fee to unlock earnings?",
        "options": ["Pay immediately", "Borrow money to pay", "Stop and check carefully; legitimate work should explain fees clearly"],
        "answer": 2,
        "explanation": "Be cautious of jobs that require payment to release promised earnings."
    },
    {
        "question": "Which information should you keep private?",
        "options": ["Your bot password or login code", "A public quiz score", "A general study topic"],
        "answer": 0,
        "explanation": "Never share passwords, login codes, or bot tokens."
    },
    {
        "question": "What does a budget help you do?",
        "options": ["Track income and spending", "Guarantee profit", "Avoid keeping records"],
        "answer": 0,
        "explanation": "A budget helps plan and monitor money coming in and going out."
    },
    {
        "question": "What is the safest way to handle a suspicious link?",
        "options": ["Open it quickly", "Forward it to everyone", "Do not open it; verify the sender first"],
        "answer": 2,
        "explanation": "Verify unexpected links before opening them."
    },
]

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY, name TEXT NOT NULL, points INTEGER NOT NULL DEFAULT 0
    )""")
    conn.commit()
    return conn

def register_user(user):
    with connect() as conn:
        conn.execute(
            "INSERT INTO users(user_id, name, points) VALUES(?,?,0) "
            "ON CONFLICT(user_id) DO UPDATE SET name=excluded.name",
            (user.id, user.full_name)
        )

def add_points(user, points):
    with connect() as conn:
        conn.execute("UPDATE users SET points=points+? WHERE user_id=?", (points, user.id))

def get_points(user_id):
    with connect() as conn:
        row = conn.execute("SELECT points FROM users WHERE user_id=?", (user_id,)).fetchone()
        return row[0] if row else 0

def get_leaderboard():
    with connect() as conn:
        return conn.execute(
            "SELECT name, points FROM users ORDER BY points DESC, name ASC LIMIT 10"
        ).fetchall()

def menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🧠 Take Quiz", callback_data="start_quiz")],
        [InlineKeyboardButton("⭐ My Points", callback_data="my_points"),
         InlineKeyboardButton("🏆 Leaderboard", callback_data="leaderboard")],
        [InlineKeyboardButton("ℹ️ Help", callback_data="help")]
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    register_user(update.effective_user)
    await update.message.reply_text(
        f"Welcome to Good Investor, {update.effective_user.first_name}!\\n\\n"
        "Answer short quizzes and collect points for correct answers. "
        "Points are for learning and are not cash or withdrawable money.",
        reply_markup=menu()
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "How it works:\\n"
        "1. Tap Take Quiz.\\n"
        "2. Choose one answer for each question.\\n"
        "3. Earn 10 points for each correct answer.\\n\\n"
        "Points are learning scores only. Never share passwords, verification codes, or bot tokens."
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    register_user(user)
    data = query.data

    if data == "start_quiz":
        context.user_data["quiz_index"] = 0
        context.user_data["quiz_score"] = 0
        await send_question(query, context)
    elif data == "my_points":
        points = get_points(user.id)
        await query.edit_message_text(
            f"⭐ Your Good Investor points: {points}\\n\\nPoints are not cash and cannot be withdrawn.",
            reply_markup=menu()
        )
    elif data == "leaderboard":
        rows = get_leaderboard()
        if not rows:
            msg = "No scores yet. Be the first to take a quiz!"
        else:
            msg = "🏆 Good Investor Leaderboard\\n\\n" + "\\n".join(
                f"{i}. {name}: {points} points" for i, (name, points) in enumerate(rows, 1)
            )
        await query.edit_message_text(msg, reply_markup=menu())
    elif data == "help":
        await query.edit_message_text(
            "Tap Take Quiz to answer questions. You receive 10 points for each correct answer. "
            "These are learning points only, not money.",
            reply_markup=menu()
        )
    elif data.startswith("answer:"):
        parts = data.split(":")
        selected = int(parts[1])
        index = context.user_data.get("quiz_index", 0)
        if index >= len(QUIZZES):
            await query.edit_message_text("This quiz has finished.", reply_markup=menu())
            return
        item = QUIZZES[index]
        if selected == item["answer"]:
            context.user_data["quiz_score"] = context.user_data.get("quiz_score", 0) + 10
            result = "✅ Correct! +10 points."
        else:
            result = "❌ Not quite. No points this time."
        result += "\\n" + item["explanation"]
        context.user_data["quiz_index"] = index + 1
        await query.edit_message_text(result)
        await send_question(query, context)

async def send_question(query, context):
    index = context.user_data.get("quiz_index", 0)
    if index >= len(QUIZZES):
        score = context.user_data.get("quiz_score", 0)
        if score:
            add_points(query.from_user, score)
        await query.message.reply_text(
            f"🎉 Quiz completed!\\nYou earned {score} points.\\n"
            f"Your total: {get_points(query.from_user.id)} points.",
            reply_markup=menu()
        )
        return
    item = QUIZZES[index]
    keyboard = [
        [InlineKeyboardButton(option, callback_data=f"answer:{i}")]
        for i, option in enumerate(item["options"])
    ]
    await query.message.reply_text(
        f"Question {index + 1}/{len(QUIZZES)}\\n\\n{item['question']}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def unknown_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Please use the buttons below or send /start.", reply_markup=menu())

def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing. Set it as a private environment secret.")
    logging.basicConfig(level=logging.INFO)
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, unknown_text))
    print("Good Investor quiz bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
