from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
OWNER_ID = 8949872235

SPECIAL_MUTE_GROUP_ID = -1003960855529

SPECIAL_MUTE_ALLOWED_USERS = {
    *_elisha_get_owner_ids(),
    8989510262,
    6015326504,
    8426068937,
}



def can_manage_group_mute(user_id: int, group_id: int | None = None) -> bool:
    if _elisha_is_owner(user_id):
        return True

    if group_id == SPECIAL_MUTE_GROUP_ID:
        return user_id in SPECIAL_MUTE_ALLOWED_USERS
    return False


async def can_manage_group_moderation(
    bot,
    chat_id: int,
    user_id: int | None,
    sender_chat_id: int | None = None,
) -> bool:
    """
    Moderation permission policy.

    Special group keeps its existing hard-coded permission behavior.

    Other groups allow:
      - bot owner
      - group creator
      - Telegram administrators with restrict permission
      - anonymous administrators posting as the group itself
    """
    # ELISHA_MOD_ALL_GROUPS_V98: Bot Owner + Group Creator + Admins (can_restrict_members) in ALL groups!
    if _elisha_is_owner(user_id):
        return True

    if sender_chat_id == chat_id:
        return True

    if user_id is None:
        return False

    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
    except Exception:
        return False

    st = str(getattr(getattr(member, "status", ""), "value", getattr(member, "status", ""))).lower().rsplit(".", 1)[-1]
    if st in ("creator", "owner"):
        return True
    if st != "administrator":
        return False
    return bool(getattr(member, "can_restrict_members", False))
