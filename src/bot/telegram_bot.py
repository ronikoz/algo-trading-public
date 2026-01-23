from io import BytesIO
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)


class TelegramBot:
    def __init__(self, token: str, chat_id: str, service) -> None:
        self.token = token
        self.chat_id = int(chat_id) if chat_id else None
        self.service = service
        self.application = None
        self.chat_state: Dict[int, Dict[str, object]] = {}
        self.pending_action: Dict[int, str] = {}

    def build(self) -> None:
        if not self.token:
            return

        self.application = ApplicationBuilder().token(self.token).build()
        self.application.add_handler(CommandHandler("start", self._handle_menu))
        self.application.add_handler(CommandHandler("menu", self._handle_menu))
        self.application.add_handler(CommandHandler("status", self._handle_status))
        self.application.add_handler(
            CommandHandler("opportunities", self._handle_opportunities)
        )
        self.application.add_handler(CommandHandler("signals", self._handle_signals))
        self.application.add_handler(CommandHandler("alerts", self._handle_alerts))
        self.application.add_handler(
            CommandHandler("chart", self._handle_chart_command)
        )
        self.application.add_handler(CommandHandler("add", self._handle_add_command))
        self.application.add_handler(
            CommandHandler("remove", self._handle_remove_command)
        )
        self.application.add_handler(CallbackQueryHandler(self._handle_callback))
        self.application.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_text)
        )

    def run(self) -> None:
        if not self.token:
            return
        if not self.application:
            self.build()
        if self.application:
            self.application.run_polling()

    def send_alert(self, message: str, ticker: Optional[str] = None) -> None:
        if not self.token or not self.chat_id:
            return

        payload = {
            "chat_id": self.chat_id,
            "text": message,
            "parse_mode": "Markdown",
        }
        if ticker:
            payload["reply_markup"] = _inline_alert_markup(ticker)
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        data = urllib.parse.urlencode(payload).encode("utf-8")
        try:
            with urllib.request.urlopen(url, data=data, timeout=10):
                return
        except Exception:
            return

    def _authorized(self, update: Update) -> bool:
        if self.chat_id is None:
            return True
        if update.effective_chat is None:
            return False
        return update.effective_chat.id == self.chat_id

    def _state(self, chat_id: int) -> Dict[str, object]:
        if chat_id not in self.chat_state:
            self.chat_state[chat_id] = {"ticker": "SPY", "page": 0}
        return self.chat_state[chat_id]

    def _main_menu_keyboard(self) -> InlineKeyboardMarkup:
        keyboard = [
            [InlineKeyboardButton("Opportunities", callback_data="opps")],
            [
                InlineKeyboardButton("Signals", callback_data="signals|last"),
                InlineKeyboardButton("Chart", callback_data="chart|last|6m"),
            ],
            [InlineKeyboardButton("Universe", callback_data="universe|0")],
            [
                InlineKeyboardButton("Alerts", callback_data="alerts"),
                InlineKeyboardButton("Status", callback_data="status"),
            ],
        ]
        return InlineKeyboardMarkup(keyboard)

    def _opportunities_keyboard(
        self, opportunities: List[Dict[str, object]]
    ) -> InlineKeyboardMarkup:
        rows = []
        for result in opportunities:
            ticker = str(result["ticker"])
            rows.append(
                [
                    InlineKeyboardButton(
                        f"{ticker} Signals", callback_data=f"signals|{ticker}"
                    ),
                    InlineKeyboardButton(
                        f"{ticker} Chart", callback_data=f"chart|{ticker}|6m"
                    ),
                ]
            )
        rows.append([InlineKeyboardButton("Menu", callback_data="menu")])
        return InlineKeyboardMarkup(rows)

    def _universe_keyboard(
        self, symbols: List[str], page: int, page_size: int = 10
    ) -> InlineKeyboardMarkup:
        total_pages = max(1, (len(symbols) + page_size - 1) // page_size)
        page = max(0, min(page, total_pages - 1))
        start = page * page_size
        end = start + page_size
        rows = []

        for symbol in symbols[start:end]:
            rows.append(
                [
                    InlineKeyboardButton(
                        f"Remove {symbol}", callback_data=f"remove|{symbol}"
                    )
                ]
            )

        nav_row = []
        if page > 0:
            nav_row.append(
                InlineKeyboardButton("Prev", callback_data=f"universe|{page - 1}")
            )
        if page < total_pages - 1:
            nav_row.append(
                InlineKeyboardButton("Next", callback_data=f"universe|{page + 1}")
            )
        if nav_row:
            rows.append(nav_row)

        rows.append(
            [
                InlineKeyboardButton("Add", callback_data="add_prompt"),
                InlineKeyboardButton("Menu", callback_data="menu"),
            ]
        )
        return InlineKeyboardMarkup(rows)

    async def _handle_menu(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        await update.message.reply_text(
            "Main Menu", reply_markup=self._main_menu_keyboard()
        )

    async def _handle_status(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        await update.message.reply_text(self.service.status_text())

    async def _handle_opportunities(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        await self._send_opportunities(update, context)

    async def _handle_signals(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        ticker = context.args[0].upper() if context.args else None
        if not ticker:
            await update.message.reply_text("Usage: /signals TICKER")
            return
        self._state(update.effective_chat.id)["ticker"] = ticker
        await update.message.reply_text(self.service.signals_text(ticker))

    async def _handle_alerts(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        await update.message.reply_text(self.service.alerts_text())

    async def _handle_chart_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        ticker = context.args[0].upper() if context.args else None
        range_key = context.args[1].lower() if len(context.args) > 1 else "6m"
        if not ticker:
            await update.message.reply_text("Usage: /chart TICKER [3m|6m|1y]")
            return
        await self._send_chart(update.effective_chat.id, ticker, range_key)

    async def _handle_add_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        if not context.args:
            await update.message.reply_text("Usage: /add TICKER")
            return
        for token in " ".join(context.args).replace(",", " ").split():
            self.service.add_to_universe(token)
        await update.message.reply_text("Universe updated.")

    async def _handle_remove_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        if not context.args:
            await update.message.reply_text("Usage: /remove TICKER")
            return
        for token in " ".join(context.args).replace(",", " ").split():
            self.service.remove_from_universe(token)
        await update.message.reply_text("Universe updated.")

    async def _handle_callback(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.callback_query:
            return
        query = update.callback_query
        await query.answer()
        action, payload, extra = self._parse_callback(query.data)
        chat_id = query.message.chat_id if query.message else None
        if chat_id is None:
            return
        state = self._state(chat_id)

        if action == "menu":
            await query.message.reply_text(
                "Main Menu", reply_markup=self._main_menu_keyboard()
            )
            return
        if action == "status":
            await query.message.reply_text(self.service.status_text())
            return
        if action == "alerts":
            await query.message.reply_text(self.service.alerts_text())
            return
        if action == "opps":
            await self._send_opportunities(update, context, query)
            return
        if action == "signals":
            ticker = payload or str(state.get("ticker", "SPY"))
            if ticker == "last":
                ticker = str(state.get("ticker", "SPY"))
            state["ticker"] = ticker
            await query.message.reply_text(self.service.signals_text(ticker))
            return
        if action == "chart":
            ticker = payload or str(state.get("ticker", "SPY"))
            if ticker == "last":
                ticker = str(state.get("ticker", "SPY"))
            range_key = extra or "6m"
            state["ticker"] = ticker
            await self._send_chart(chat_id, ticker, range_key)
            return
        if action == "universe":
            page = int(payload or 0)
            await self._send_universe(query.message, page)
            return
        if action == "remove":
            self.service.remove_from_universe(payload)
            await self._send_universe(query.message, 0)
            return
        if action == "add_prompt":
            self.pending_action[chat_id] = "add"
            await query.message.reply_text("Send a ticker to add:")
            return

    async def _handle_text(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._authorized(update) or not update.message:
            return
        chat_id = update.effective_chat.id
        if self.pending_action.get(chat_id) == "add":
            tickers = update.message.text.replace(",", " ").split()
            for ticker in tickers:
                self.service.add_to_universe(ticker)
            self.pending_action.pop(chat_id, None)
            await update.message.reply_text("Universe updated.")
            await self._send_universe(update.message, 0)

    async def _send_opportunities(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        query=None,
    ) -> None:
        results = self.service.get_latest_opportunities(limit=10)
        if not results:
            target = query.message if query else update.message
            if target:
                await target.reply_text("No opportunities available.")
            return
        lines = ["Top Opportunities"]
        for idx, result in enumerate(results, start=1):
            suggestion = result["suggestion"]
            lines.append(
                f"{idx}. {result['ticker']} - {result['score']:.1f} ({suggestion.action})"
            )
        message = "\n".join(lines)
        keyboard = self._opportunities_keyboard(results)
        target = query.message if query else update.message
        if target:
            await target.reply_text(message, reply_markup=keyboard)

    async def _send_universe(self, message, page: int) -> None:
        symbols = self.service.list_universe()
        if not symbols:
            await message.reply_text("Universe is empty.")
            return
        keyboard = self._universe_keyboard(symbols, page)
        await message.reply_text(f"Universe (page {page + 1})", reply_markup=keyboard)

    async def _send_chart(self, chat_id: int, ticker: str, range_key: str) -> None:
        if not self.application:
            return
        try:
            image_bytes = self.service.chart_bytes(ticker, range_key)
            caption = self.service.signals_text(ticker)
            keyboard = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "Signals", callback_data=f"signals|{ticker}"
                        ),
                        InlineKeyboardButton("Menu", callback_data="menu"),
                    ],
                    [
                        InlineKeyboardButton("3m", callback_data=f"chart|{ticker}|3m"),
                        InlineKeyboardButton("6m", callback_data=f"chart|{ticker}|6m"),
                        InlineKeyboardButton("1y", callback_data=f"chart|{ticker}|1y"),
                    ],
                ]
            )
            await self.application.bot.send_photo(
                chat_id=chat_id,
                photo=BytesIO(image_bytes),
                caption=caption,
                reply_markup=keyboard,
            )
        except Exception:
            await self.application.bot.send_message(
                chat_id=chat_id, text="Chart generation failed."
            )

    def _parse_callback(
        self, data: Optional[str]
    ) -> Tuple[str, Optional[str], Optional[str]]:
        if not data:
            return "", None, None
        parts = data.split("|")
        action = parts[0]
        payload = parts[1] if len(parts) > 1 else None
        extra = parts[2] if len(parts) > 2 else None
        return action, payload, extra


def _inline_alert_markup(ticker: str) -> str:
    markup = {
        "inline_keyboard": [
            [
                {"text": "Signals", "callback_data": f"signals|{ticker}"},
                {"text": "Chart", "callback_data": f"chart|{ticker}|6m"},
            ],
            [{"text": "Menu", "callback_data": "menu"}],
        ]
    }
    return json_dumps(markup)


def json_dumps(payload: Dict[str, object]) -> str:
    import json

    return json.dumps(payload)
