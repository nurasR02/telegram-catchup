from types import SimpleNamespace


def fake(msg_id, text, sender="Ada"):
    """Stand-in for a Telethon Message: only the attributes our code reads."""
    sender_obj = SimpleNamespace(first_name=sender) if sender is not None else None
    return SimpleNamespace(id=msg_id, text=text, sender=sender_obj)
