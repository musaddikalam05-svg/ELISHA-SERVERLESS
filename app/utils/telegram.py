


def user_mention(user_id: int, name: str) -> str:
    """Create a clickable Telegram mention using user ID + name."""
    safe_name = (
        str(name)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
    return f'<a href="tg://user?id={int(user_id)}">{safe_name}</a>'


def emoji_user_mention(user_id: int, emoji: str) -> str:
    """Create an emoji-only clickable Telegram mention."""
    safe_emoji = str(emoji)
    return f'<a href="tg://user?id={int(user_id)}">{safe_emoji}</a>'


async def send_user_mention(bot, chat_id: int, user_id: int, name: str, message: str = ""):
    """Send a group message with a clickable user mention."""
    mention = user_mention(user_id, name)
    text = f"{mention} {message}".strip()

    return await bot.send_message(
        chat_id=chat_id,
        text=text,
        parse_mode="HTML",
    )
