from __future__ import annotations

CATEGORIES = {
    "study": "📊 Учёба",
    "work": "💼 Работа",
    "development": "🧠 Развитие",
    "personal": "🏠 Личное",
    "health": "💪 Здоровье",
    "other": "📌 Другое",
}

PRIORITIES = {
    "low": "🟢 low",
    "medium": "🟡 medium",
    "high": "🔴 high",
    "urgent": "🔥 urgent",
}

DURATIONS = {
    "15": ("15 мин", 15),
    "30": ("30 мин", 30),
    "45": ("45 мин", 45),
    "60": ("1 час", 60),
    "120": ("2 часа", 120),
    "180": ("3 часа", 180),
}

REMINDERS = {
    "10": ("За 10 минут", 10),
    "30": ("За 30 минут", 30),
    "60": ("За 1 час", 60),
    "120": ("За 2 часа", 120),
    "morning": ("Утром в день дедлайна", None),
    "none": ("Без напоминания", None),
}

TIME_OPTIONS = [f"{hour:02d}:00" for hour in range(8, 24)]
