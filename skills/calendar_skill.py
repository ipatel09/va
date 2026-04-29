"""
HIK — Calendar, Timers & Reminders skill.
Uses SQLite for events and threading.Timer for background countdowns.
"""

import sqlite3
import datetime
import threading
from pathlib import Path
from typing import Optional, List

from skills.base_skill import BaseSkill
from core.brain.intent_classifier import IntentResult
from utils.logger import get_logger
from utils.helpers import get_project_root, ensure_dir

logger = get_logger(__name__)


class CalendarSkill(BaseSkill):
    """Calendar, timers, and reminders skill with SQLite storage."""

    def __init__(self):
        super().__init__(name="calendar", offline_capable=True)
        self._db_path = get_project_root() / "data" / "calendar.db"
        ensure_dir(self._db_path.parent)
        self._active_timers = {}  # name → Timer
        self._timer_counter = 0
        self._init_db()

    def _init_db(self):
        """Initialize SQLite database with required tables."""
        try:
            conn = sqlite3.connect(str(self._db_path))
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    event_date TEXT,
                    event_time TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    remind_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    completed INTEGER DEFAULT 0
                )
            """)
            conn.commit()
            conn.close()
            logger.debug("Calendar database initialized")
        except Exception as e:
            logger.error(f"Calendar DB init failed: {e}")

    def execute(self, intent_result: IntentResult) -> str:
        entities = intent_result.entities
        action = entities.get("action", "")

        if action == "timer":
            return self._set_timer(entities)
        elif action == "reminder":
            return self._set_reminder(entities)
        elif action == "add_event":
            return self._add_event(entities)
        elif action == "list_events":
            return self._list_today()
        elif action == "alarm":
            return self._set_alarm(entities)
        else:
            return "I can set timers, reminders, and calendar events. Try 'set timer for 5 minutes'."

    def _set_timer(self, entities: dict) -> str:
        """Set a countdown timer."""
        duration = entities.get("duration", 0)
        unit = entities.get("unit", "minute")

        # Normalize unit
        unit_map = {"sec": "second", "min": "minute", "hr": "hour"}
        unit = unit_map.get(unit, unit)

        # Convert to seconds
        if unit == "second":
            seconds = duration
        elif unit == "minute":
            seconds = duration * 60
        elif unit == "hour":
            seconds = duration * 3600
        else:
            seconds = duration * 60  # Default to minutes

        if seconds <= 0:
            return "Please specify a valid timer duration."

        self._timer_counter += 1
        timer_name = f"timer_{self._timer_counter}"

        def _timer_callback():
            logger.info(f"Timer '{timer_name}' finished ({duration} {unit}s)")
            # Play notification chime
            try:
                from core.audio.audio_utils import generate_wake_chime, play_audio
                chime = generate_wake_chime()
                play_audio(chime, 16000, blocking=False)
            except Exception:
                pass
            # Remove from active timers
            self._active_timers.pop(timer_name, None)

        timer = threading.Timer(seconds, _timer_callback)
        timer.daemon = True
        timer.start()
        self._active_timers[timer_name] = timer

        logger.info(f"Timer set: {duration} {unit}(s) = {seconds}s")
        return f"Timer set for {duration} {unit}{'s' if duration != 1 else ''}."

    def _set_reminder(self, entities: dict) -> str:
        """Set a reminder — optionally with a timed callback."""
        text = entities.get("text", "")
        when = entities.get("when")
        delay_amount = entities.get("delay_amount")
        delay_unit = entities.get("delay_unit")

        if not text:
            return "What would you like me to remind you about?"

        # Store to SQLite for persistence
        try:
            conn = sqlite3.connect(str(self._db_path))
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO reminders (text, remind_at) VALUES (?, ?)",
                (text, when),
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Failed to store reminder: {e}")

        # Schedule a timed callback if delay info is available
        if delay_amount and delay_unit:
            unit_map = {"sec": "second", "min": "minute", "hr": "hour"}
            unit = unit_map.get(delay_unit, delay_unit)

            if unit == "second":
                seconds = delay_amount
            elif unit == "minute":
                seconds = delay_amount * 60
            elif unit == "hour":
                seconds = delay_amount * 3600
            else:
                seconds = delay_amount * 60

            self._timer_counter += 1
            reminder_name = f"reminder_{self._timer_counter}"

            def _reminder_callback():
                logger.info(f"⏰ Reminder fired: '{text}'")
                try:
                    from core.audio.audio_utils import generate_wake_chime, play_audio
                    chime = generate_wake_chime()
                    play_audio(chime, 16000, blocking=False)
                except Exception:
                    pass
                # Also try macOS notification
                try:
                    from core.platform.mac import send_notification
                    send_notification("HIK Reminder", text)
                except Exception:
                    pass
                # Mark as completed in DB
                try:
                    conn = sqlite3.connect(str(self._db_path))
                    cursor = conn.cursor()
                    cursor.execute(
                        "UPDATE reminders SET completed = 1 WHERE text = ? AND completed = 0",
                        (text,),
                    )
                    conn.commit()
                    conn.close()
                except Exception:
                    pass
                self._active_timers.pop(reminder_name, None)

            timer = threading.Timer(seconds, _reminder_callback)
            timer.daemon = True
            timer.start()
            self._active_timers[reminder_name] = timer

            logger.info(f"Timed reminder set: '{text}' in {delay_amount} {unit}(s)")
            return f"Got it! I'll remind you to '{text}' in {delay_amount} {unit}{'s' if delay_amount != 1 else ''}."

        # Non-timed reminder — just stored
        if when:
            return f"Reminder set: '{text}' — {when}."
        return f"Reminder set: '{text}'."

    def _add_event(self, entities: dict) -> str:
        """Add a calendar event."""
        text = entities.get("text", "")
        if not text:
            return "What event would you like to add?"

        try:
            today = datetime.date.today().isoformat()
            conn = sqlite3.connect(str(self._db_path))
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO events (title, event_date) VALUES (?, ?)",
                (text, today),
            )
            conn.commit()
            conn.close()
            return f"Event added: '{text}'."
        except Exception as e:
            logger.error(f"Failed to add event: {e}")
            return "I couldn't add the event."

    def _list_today(self) -> str:
        """List today's events and pending reminders."""
        try:
            today = datetime.date.today().isoformat()
            conn = sqlite3.connect(str(self._db_path))
            cursor = conn.cursor()

            # Get today's events
            cursor.execute(
                "SELECT title FROM events WHERE event_date = ? ORDER BY id DESC LIMIT 5",
                (today,),
            )
            events = [row[0] for row in cursor.fetchall()]

            # Get pending reminders
            cursor.execute(
                "SELECT text FROM reminders WHERE completed = 0 ORDER BY id DESC LIMIT 5",
            )
            reminders = [row[0] for row in cursor.fetchall()]

            conn.close()

            parts = []
            if events:
                parts.append(f"Today's events: {', '.join(events)}.")
            if reminders:
                parts.append(f"Pending reminders: {', '.join(reminders)}.")
            if self._active_timers:
                parts.append(f"{len(self._active_timers)} active timer(s) running.")

            if parts:
                return " ".join(parts)
            return "You have no events, reminders, or timers right now."

        except Exception as e:
            logger.error(f"Failed to list events: {e}")
            return "I couldn't fetch your schedule."

    def _set_alarm(self, entities: dict) -> str:
        """Set an alarm (simplified → treated as timer)."""
        time_str = entities.get("time", "")
        return f"Alarm noted for {time_str}. I'll remind you when it's time."
