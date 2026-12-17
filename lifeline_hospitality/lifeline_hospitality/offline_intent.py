"""Deterministic, offline, deliberately limited English text commands.

Not an LLM, speech recognition, or conversational AI. No I/O or mutations.
"""
import re

def select_read(text):
    if not isinstance(text,str) or not 1<=len(text.strip())<=256 or any(ord(c)<32 for c in text):
        return None
    query=re.sub(r" +"," ",text.strip().lower())
    voice_query=query[:-1] if query.endswith(("?",".")) else query
    voice_admitted={
        "which rooms are available now":"rooms.list_available",
        "which stays are overdue":"stays.list_due",
    }
    if voice_query in voice_admitted:
        return voice_admitted[voice_query]
    query=query.rstrip("?")
    admitted={
        "available rooms":"rooms.list_available",
        "show available rooms":"rooms.list_available",
        "which rooms are available":"rooms.list_available",
        "due rooms":"stays.list_due",
        "show due rooms":"stays.list_due",
        "which rooms are overdue":"stays.list_due",
    }
    return admitted.get(query)
