from app.db.memory_store import MemoryStore


def is_memory_mode() -> bool:
    return MemoryStore.memory_mode


def enable_memory_mode() -> None:
    MemoryStore.memory_mode = True
