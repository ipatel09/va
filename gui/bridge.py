"""
HIK — Python ↔ Electron WebSocket bridge.
Runs a WebSocket server on 127.0.0.1:8765 for GUI communication.
Sends state updates, receives UI events (click, keyboard, settings).
"""

import json
import asyncio
import threading
from typing import Optional, Set, Dict, Any, Callable

from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class GUIBridge:
    """
    WebSocket bridge between Python backend and Electron frontend.

    Features:
    - asyncio WebSocket server on localhost
    - Thread-safe broadcast() for state updates
    - Client connection tracking
    - JSON message protocol
    - Background event loop in separate thread
    - Message handler registration
    """

    def __init__(self):
        self._host = get_config("gui.ws_host", "127.0.0.1")
        self._port = get_config("gui.ws_port", 8765)

        self._clients: Set = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._server = None
        self._running = False

        # Registered message handlers
        self._handlers: Dict[str, Callable] = {}

        logger.info(f"GUIBridge initialized — ws://{self._host}:{self._port}")

    @property
    def client_count(self) -> int:
        """Number of connected GUI clients."""
        return len(self._clients)

    @property
    def is_running(self) -> bool:
        """Whether the WebSocket server is running."""
        return self._running

    def on_message(self, msg_type: str, handler: Callable) -> None:
        """
        Register a handler for a message type from the frontend.

        Args:
            msg_type: Message type string (e.g., "wake_trigger", "settings_change").
            handler: Function(data_dict) to call when this message arrives.
        """
        self._handlers[msg_type] = handler
        logger.debug(f"Message handler registered: {msg_type}")

    def start(self):
        """Start the WebSocket server in a background thread."""
        if self._running:
            logger.warning("GUIBridge already running")
            return

        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("GUIBridge started")

    def stop(self):
        """Stop the WebSocket server cleanly."""
        self._running = False
        # _serve()'s while-loop will exit on next iteration (0.5s max),
        # then _run_loop will close the loop naturally.
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("GUIBridge stopped")

    def broadcast(self, msg_type: str, data: Optional[Dict[str, Any]] = None):
        """
        Broadcast a message to all connected GUI clients.
        Thread-safe — can be called from any thread.

        Args:
            msg_type: Message type (e.g., "state_change", "response", "error").
            data: Optional data payload.
        """
        message = json.dumps({
            "type": msg_type,
            "data": data or {},
        })

        if self._loop and self._running:
            asyncio.run_coroutine_threadsafe(
                self._broadcast_async(message), self._loop
            )

    async def _broadcast_async(self, message: str):
        """Send message to all connected clients."""
        if not self._clients:
            return

        disconnected = set()
        for ws in self._clients:
            try:
                await ws.send(message)
            except Exception:
                disconnected.add(ws)

        # Remove disconnected clients
        self._clients -= disconnected

    def _run_loop(self):
        """Run the asyncio event loop in a background thread."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._running = True

        # Suppress noisy websockets library logs (handshake rejections
        # from non-WebSocket HTTP requests hitting the port)
        import logging
        logging.getLogger("websockets").setLevel(logging.CRITICAL)
        logging.getLogger("websockets.server").setLevel(logging.CRITICAL)

        try:
            self._loop.run_until_complete(self._serve())
        except Exception as e:
            logger.error(f"GUIBridge loop error: {e}")
        finally:
            self._running = False
            self._loop.close()

    async def _serve(self):
        """Start the WebSocket server and run until stopped."""
        try:
            import websockets

            # Try configured port first, then hunt for an open one
            max_attempts = 10
            for attempt in range(max_attempts):
                port = self._port + attempt
                try:
                    self._server = await websockets.serve(
                        self._handle_client,
                        self._host,
                        port,
                    )
                    # Update port if we had to shift
                    if port != self._port:
                        logger.info(f"Port {self._port} busy, using {port} instead")
                        self._port = port
                    logger.info(f"WebSocket server listening on ws://{self._host}:{port}")
                    break
                except OSError as e:
                    if attempt < max_attempts - 1:
                        logger.debug(f"Port {port} busy, trying {port + 1}")
                        continue
                    else:
                        logger.error(f"No available ports in range {self._port}-{port}")
                        return

            # Keep running until stopped
            while self._running:
                await asyncio.sleep(0.5)

            # Clean shutdown: close server, then stop loop
            self._server.close()
            await self._server.wait_closed()

        except ImportError:
            logger.warning(
                "websockets not installed — GUI bridge disabled. "
                "pip install websockets"
            )
        except Exception as e:
            logger.error(f"WebSocket server error: {e}")

    async def _handle_client(self, websocket, path=None):
        """Handle a new WebSocket client connection."""
        self._clients.add(websocket)
        logger.info(f"GUI client connected (total: {len(self._clients)})")

        try:
            async for message in websocket:
                try:
                    data = json.loads(message)
                    msg_type = data.get("type", "")
                    payload = data.get("data", {})

                    logger.debug(f"GUI message: {msg_type}")

                    # Route to registered handler
                    if msg_type in self._handlers:
                        try:
                            self._handlers[msg_type](payload)
                        except Exception as e:
                            logger.error(f"Handler error for '{msg_type}': {e}")
                    else:
                        logger.debug(f"No handler for message type: {msg_type}")

                except json.JSONDecodeError:
                    logger.warning(f"Invalid JSON from GUI: {message[:100]}")

        except Exception as e:
            logger.debug(f"GUI client disconnected: {e}")
        finally:
            self._clients.discard(websocket)
            logger.info(f"GUI client disconnected (total: {len(self._clients)})")

    # ─── Convenience Methods ───

    def send_state(self, state: str, extra: Optional[dict] = None):
        """Send a state change to the GUI."""
        data = {"state": state}
        if extra:
            data.update(extra)
        self.broadcast("state_change", data)

    def send_response(self, text: str, is_user: bool = False):
        """Send a text response to display in the GUI."""
        self.broadcast("response", {
            "text": text,
            "is_user": is_user,
        })

    def send_error(self, message: str):
        """Send an error notification to the GUI."""
        self.broadcast("error", {"message": message})

    def send_status(self, status: dict):
        """Send system status update to the GUI."""
        self.broadcast("status", status)

    def get_status(self) -> dict:
        """Get bridge status."""
        return {
            "is_running": self._running,
            "host": self._host,
            "port": self._port,
            "clients": self.client_count,
        }
