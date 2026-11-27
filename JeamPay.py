"""
JeamPay MoMo Wallet - Lab 3 (Python, Level 200)
Judah Ekow Affadu-Mensah | 2526402221
"""
import json
import traceback
from datetime import datetime
from pathlib import Path
import hashlib
import customtkinter as ctk
from CTkMessagebox import CTkMessagebox
from PIL import Image, ImageDraw          # only used to draw the eye icon

WINDOW_TITLE = "JeamPay"
DATA_FILE = "momo_data.json"
BASE_DIR = Path(__file__).resolve().parent

CURRENCY = "GH₵"
DAILY_SEND_LIMIT = 10000.00      # personal accounts, total sent per day
SAVINGS_MAX_FRACTION = 0.5      # savings: max single withdrawal = half the balance
MAX_PIN_ATTEMPTS = 3
NETWORKS = ["MTN", "Telecel", "AirtelTigo"]
CREDIT_KINDS = {"Deposit", "Received", "Interest"}

# --- Color Palette: (light mode, dark mode) ---
THEME = {
    "bg": ("#F5F9F6", "#0F172A"),         # page background
    "card": ("#FFFFFF", "#1E293B"),       # cards
    "primary_blue": ("#1E3A8A", "#2563EB"),
    "gold": ("#F59E0B", "#D97706"),
    "text_main": ("#2C3E50", "#F1F5F9"),
    "delete_color": "#DC2626",            # Red (money out / errors)
    "logout_color": "#EF4444",            # Red for logout
    "credit_color": "#16A34A",            # Green (money in)
    "muted": ("#64748B", "#94A3B8"),
    "border": ("#E2E8F0", "#334155"),
    "header_sub": "#BFD0F5",
}

def mode_index():
    """0 in light mode, 1 in dark mode."""
    return 1 if ctk.get_appearance_mode() == "Dark" else 0

def money(amount):
    return f"{CURRENCY} {amount:,.2f}"

# ----------------------------------------------------------------------------
# Exceptions
# ----------------------------------------------------------------------------
class WalletError(Exception):
    """Base class for every expected wallet problem."""

class ValidationError(WalletError):
    pass

class InsufficientFundsError(WalletError):
    pass

class InvalidPINError(WalletError):
    pass

class AccountLockedError(WalletError):
    pass

class LimitExceededError(WalletError):
    """Raised when a daily (or savings) limit would be broken."""

class DuplicateAccountError(WalletError):
    pass


# ----------------------------------------------------------------------------
# Validation helpers
# ----------------------------------------------------------------------------
def validate_name(text):
    text = " ".join(str(text).split())
    if not text:
        raise ValidationError("Enter the account holder's name.")
    if len(text) > 40:
        raise ValidationError("The name is too long (40 characters max).")
    return text

def validate_phone(text):
    text = str(text).strip().replace(" ", "")
    if not (text.isdigit() and len(text) == 10 and text.startswith("0")):
        raise ValidationError("Enter a valid 10-digit phone number, e.g. 0241234567.")
    return text

def validate_pin(text):
    text = str(text).strip()
    if not (text.isdigit() and len(text) == 4):
        raise ValidationError("The PIN must be exactly 4 digits.")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def parse_amount(text):
    try:
        value = float(str(text).replace(",", "").strip())
    except ValueError:
        raise ValidationError("Enter a valid amount, e.g. 50 or 25.50.") from None
    if not (0 < value < 1_000_000_000):
        raise ValidationError("The amount must be greater than zero.")
    return round(value, 2)

# ----------------------------------------------------------------------------
# Model: Accounts
# ----------------------------------------------------------------------------
class Transaction:
    def __init__(self, kind, amount, balance_after, note="", timestamp=None):
        self.kind = kind
        self.amount = round(float(amount), 2)
        self.balance_after = round(float(balance_after), 2)
        self.note = note
        self.timestamp = timestamp or datetime.now()

    @property
    def is_credit(self):
        return self.kind in CREDIT_KINDS

    def __str__(self):
        sign = "+" if self.is_credit else "-"
        note = f" | {self.note}" if self.note else ""
        return (f"{self.timestamp:%d %b %Y %H:%M} | {self.kind:<10} | "
                f"{sign}{CURRENCY}{self.amount:>10,.2f} | "
                f"Bal {CURRENCY}{self.balance_after:>11,.2f}{note}")

    def to_dict(self):
        return {"kind": self.kind, "amount": self.amount, "balance_after": self.balance_after, "note": self.note, "timestamp": self.timestamp.isoformat(timespec="seconds")}

    @classmethod
    def from_dict(cls, d):
        return cls(d["kind"], d["amount"], d["balance_after"], d.get("note", ""),
                   datetime.fromisoformat(d["timestamp"]))

class Account:
    TYPE = "account"
    LABEL = "Account"

    def __init__(self, name, phone, pin, balance=0.0, pin_is_hashed=False):
        self.name = validate_name(name)
        self.phone = validate_phone(phone)
        self.pin = pin if pin_is_hashed else validate_pin(pin)
        self.balance = round(float(balance), 2)
        self.locked = False
        self.failed_attempts = 0
        self.last_login = None
        self.history = []

    # -- PIN ---------------------------------------------------------------
    def verify_pin(self, entered):
        """Return True for a correct PIN; lock the account after 3 wrong tries."""
        if self.locked:
            raise AccountLockedError("This account is locked after too many wrong PIN attempts.")
        if hashlib.sha256(entered.encode("utf-8")).hexdigest() == self.pin:
            self.failed_attempts = 0
            return True
        self.failed_attempts += 1
        if self.failed_attempts >= MAX_PIN_ATTEMPTS:
            self.locked = True
            raise AccountLockedError("Too many wrong PIN attempts. This account is now locked.")
        left = MAX_PIN_ATTEMPTS - self.failed_attempts
        raise InvalidPINError(
            f"Incorrect PIN. {left} attempt{'s' if left != 1 else ''} left before the account locks.")

    def change_pin(self, old_pin, new_pin):
        """Change the PIN. The old PIN is checked like any other attempt."""
        new_pin = validate_pin(new_pin)
        self.verify_pin(old_pin)
        if new_pin == self.pin:
            raise ValidationError("Your new PIN must be different from the current one.")
        self.pin = new_pin

    # -- Money movement ----------------------------------------------------
    def _record(self, kind, amount, note):
        tx = Transaction(kind, amount, self.balance, note)
        self.history.append(tx)
        return tx

    def _check_debit(self, amount, kind):
        """Rules every debit must pass. Subclasses add their own on top."""
        if self.locked:
            raise AccountLockedError("This account is locked.")
        amount = parse_amount(amount)
        if amount > self.balance:
            raise InsufficientFundsError(f"Insufficient funds. Your balance is {money(self.balance)}.")
        return amount

    def deposit(self, amount, kind="Deposit", note=""):
        amount = parse_amount(amount)
        self.balance = round(self.balance + amount, 2)
        return self._record(kind, amount, note)

    def withdraw(self, amount, kind="Withdrawal", note=""):
        amount = self._check_debit(amount, kind)
        self.balance = round(self.balance - amount, 2)
        return self._record(kind, amount, note)

    def send(self, amount, to_phone, to_name=None):
        label = f"{to_name} ({to_phone})" if to_name else to_phone
        return self.withdraw(amount, kind="Send", note=f"To {label}")

    def limit_hint(self):
        return ""

    # -- Statement ---------------------------------------------------------
    def write_statement(self, folder=BASE_DIR):
        path = Path(folder) / f"statement_{self.phone}.txt"
        lines = [
            "JeamPay mini statement",
            f"{self.name} - {self.LABEL}",
            f"Phone: {self.phone}",
            f"Generated: {datetime.now():%d %b %Y %H:%M}",
            f"Balance: {money(self.balance)}",
            "-" * 78,
        ]
        lines += [str(tx) for tx in self.history] or ["No transactions yet."]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    # -- Persistence -------------------------------------------------------
    def to_dict(self):
        return {"type": self.TYPE, "name": self.name, "phone": self.phone,
                "pin": self.pin, "balance": self.balance, "locked": self.locked,
                "failed_attempts": self.failed_attempts,
                "last_login": self.last_login.isoformat(timespec="seconds") if self.last_login else None,
                "history": [t.to_dict() for t in self.history]}

class PersonalAccount(Account):
    TYPE = "personal"
    LABEL = "Personal Account"

    def sent_today(self):
        today = datetime.now().date()
        return round(sum(t.amount for t in self.history
                         if t.kind == "Send" and t.timestamp.date() == today), 2)

    def remaining_today(self):
        return max(0.0, round(DAILY_SEND_LIMIT - self.sent_today(), 2))

    def _check_debit(self, amount, kind):
        amount = super()._check_debit(amount, kind)
        if kind == "Send" and self.sent_today() + amount > DAILY_SEND_LIMIT:
            raise LimitExceededError(
                f"The daily send limit is {money(DAILY_SEND_LIMIT)}. "
                f"You can still send {money(self.remaining_today())} today.")
        return amount

    def limit_hint(self):
        return f"Left to send today: {money(self.remaining_today())}"

class MerchantAccount(Account):
    TYPE = "merchant"
    LABEL = "Merchant Account"

    def limit_hint(self):
        return "No daily send limit"

class SavingsAccount(Account):
    TYPE = "savings"
    LABEL = "Savings Account"

    def _check_debit(self, amount, kind):
        amount = super()._check_debit(amount, kind)
        limit = round(self.balance * SAVINGS_MAX_FRACTION, 2)
        if amount > limit:
            raise LimitExceededError(
                "A savings account can't pay out more than half its balance at once. "
                f"You can take out up to {money(limit)} right now.")
        return amount

    def add_interest(self, rate):
        """Credit interest. `rate` is a fraction: 0.05 means 5 %."""
        rate = float(rate)
        if rate <= 0:
            raise ValidationError("The interest rate must be greater than zero.")
        interest = round(self.balance * rate, 2)
        if interest <= 0:
            raise ValidationError("The balance is too small to earn interest at that rate.")
        return self.deposit(interest, kind="Interest", note=f"{rate * 100:g}% interest")

    def limit_hint(self):
        return f"Max single withdrawal: {money(self.balance * SAVINGS_MAX_FRACTION)}"


ACCOUNT_TYPES = {cls.TYPE: cls for cls in (PersonalAccount, MerchantAccount, SavingsAccount)}
ACCOUNT_CHOICES = {"Personal": PersonalAccount, "Merchant": MerchantAccount, "Savings": SavingsAccount}

def account_from_dict(d):
    cls = ACCOUNT_TYPES.get(d.get("type"), PersonalAccount)
    stored_pin = str(d["pin"])
    pin_is_hashed = (
        len(stored_pin) == 64
        and all(ch in "0123456789abcdef" for ch in stored_pin.lower())
    )

    acc = cls(
        d["name"],
        d["phone"],
        stored_pin,
        d.get("balance", 0),
        pin_is_hashed=pin_is_hashed
    )

    acc.locked = bool(d.get("locked", False))
    acc.failed_attempts = int(d.get("failed_attempts", 0))

    if d.get("last_login"):
        acc.last_login = datetime.fromisoformat(d["last_login"])

    acc.history = [
        Transaction.from_dict(t) for t in d.get("history", [])
    ]

    return acc


# ----------------------------------------------------------------------------
# Model: Wallet (all accounts + JSON storage)
# ----------------------------------------------------------------------------
class Wallet:
    def __init__(self, path):
        self.path = Path(path)
        self.accounts = []
        self.current_phone = None
        self.dark_mode = False
        self.load()

    def load(self):
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.accounts = [account_from_dict(a) for a in data["accounts"]]
                self.current_phone = data.get("current")
                self.dark_mode = bool(data.get("dark_mode", False))
            except (OSError, ValueError, KeyError, WalletError):
                self.accounts = []
                try:  # keep the unreadable file instead of overwriting it
                    self.path.replace(self.path.with_suffix(".bak"))
                except OSError:
                    pass
        if not self.accounts:
            self._seed()

    def _seed(self):
        main = PersonalAccount("Ama Mensah", "0241112222", "1234")
        main.deposit(500, note="Deposit")
        savings = SavingsAccount("Kofi Boateng", "0553334444", "1234")
        savings.deposit(200, note="Deposit")
        self.accounts = [main, savings]
        self.current_phone = main.phone
        self.save()

    def save(self):
        data = {"current": self.current_phone, "dark_mode": self.dark_mode,
                "accounts": [a.to_dict() for a in self.accounts]}
        try:
            self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError as exc:
            print(f"Could not save {self.path}: {exc}")

    def find(self, phone):
        return next((a for a in self.accounts if a.phone == phone), None)

    @property
    def current(self):
        return self.find(self.current_phone) or self.accounts[0]

    def register(self, name, phone, pin, type_label):
        cls = ACCOUNT_CHOICES.get(type_label)
        if cls is None:
            raise ValidationError("Choose an account type.")
        phone = validate_phone(phone)
        if self.find(phone):
            raise DuplicateAccountError(f"The phone number {phone} is already registered.")
        acc = cls(name, phone, pin)
        self.accounts.append(acc)
        return acc

    def transfer(self, sender, phone, amount):
        """Debit `sender`; credit the recipient too if they're registered here."""
        recipient = self.find(phone)
        sender.send(amount, phone, recipient.name if recipient else None)
        if recipient:
            recipient.deposit(amount, kind="Received", note=f"From {sender.name}")
        return recipient


# ----------------------------------------------------------------------------
# UI helpers
# ----------------------------------------------------------------------------
def F(size=14, weight="normal", **kw):
    """Create a font (must be called after the root window exists)."""
    return ctk.CTkFont(size=size, weight=weight, **kw)

def make_eye_icon(closed, size=26):
    """Eye icon drawn with Pillow, with a light-mode and a dark-mode version."""
    def draw(color):
        big = size * 4
        img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        w = max(2, big // 14)
        d.ellipse([big * 0.06, big * 0.27, big * 0.94, big * 0.73], outline=color, width=w)
        d.ellipse([big * 0.38, big * 0.38, big * 0.62, big * 0.62], fill=color)
        if closed:
            d.line([big * 0.14, big * 0.86, big * 0.86, big * 0.14], fill=color, width=w)
        return img.resize((size, size), Image.LANCZOS)

    return ctk.CTkImage(light_image=draw("#2C3E50"), dark_image=draw("#F1F5F9"), size=(size, size))

def msgbox_style():
    """Colours for CTkMessagebox (it needs plain colours, so pick by mode)."""
    i = mode_index()
    return dict(width=400, height=200, justify="right",
                fg_color=THEME["card"][i], bg_color=THEME["card"][i],
                border_color=THEME["border"][i],
                button_color=THEME["primary_blue"][i], button_hover_color="#16306F",
                button_text_color="#FFFFFF",
                text_color=THEME["text_main"][i], title_color=THEME["text_main"][i])

def center_on(window, parent, top_fraction=0.5):
    """Size a CTkToplevel to its content and centre it over `parent`."""
    window.update_idletasks()
    try:
        scale = parent._get_window_scaling()
    except Exception:
        scale = 1.0
    w, h = window.winfo_reqwidth(), window.winfo_reqheight()
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - w) // 2)
    y = parent.winfo_rooty() + max(0, int((parent.winfo_height() - h) * top_fraction))
    window.geometry(f"{round(w / scale)}x{round(h / scale)}+{x}+{y}")

class PinDialog(ctk.CTkToplevel):
    """Modal PIN prompt with masked input (CTkInputDialog cannot hide what is typed)."""

    def __init__(self, parent, title, prompt):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)
        self.configure(fg_color=THEME["bg"])
        self.result = None

        ctk.CTkLabel(self, text=prompt, font=F(13), text_color=THEME["text_main"],
                     wraplength=260).pack(padx=24, pady=(22, 10))
        self.entry = ctk.CTkEntry(self, width=200, height=40, show="*", justify="center",
                                  font=F(20, "bold"))
        self.entry.pack(pady=(0, 16))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=24, pady=(0, 20))
        row.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkButton(row, text="Cancel", height=38, corner_radius=12, fg_color=THEME["card"],
                      hover_color=THEME["border"], border_width=1, border_color=THEME["border"],
                      text_color=THEME["text_main"], font=F(14, "bold"),
                      command=self._cancel).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkButton(row, text="OK", height=38, corner_radius=12, fg_color=THEME["primary_blue"],
                      hover_color=("#16306F", "#1D4ED8"), text_color="#FFFFFF", font=F(14, "bold"),
                      command=self._ok).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        center_on(self, parent)
        self.after(100, self._take_focus)

    def _take_focus(self):
        try:
            if self.winfo_exists():
                self.lift()
                self.grab_set()
                self.entry.focus_force()
        except Exception:
            pass

    def _ok(self):
        self.result = self.entry.get().strip()
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()

    def get_pin(self):
        """Block until the dialog closes. Returns the PIN text, or None if cancelled."""
        self.wait_window(self)
        return self.result


# ----------------------------------------------------------------------------
# Application
# ----------------------------------------------------------------------------
class JeamPayApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(WINDOW_TITLE)
        try:
            scale = self._get_window_scaling()
        except Exception:
            scale = 1.0
        height = int(max(640, min(800, (self.winfo_screenheight() - 100) / scale)))
        self.geometry(f"400x{height}")
        self.page_h = height - 64   # height of a page: window minus the bottom bar
        self.resizable(1, 1)
        self.configure(fg_color=THEME["bg"])

        self.wallet = Wallet(BASE_DIR / DATA_FILE)
        ctk.set_appearance_mode("dark" if self.wallet.dark_mode else "light")
        self.balance_visible = False
        self.recent_open = True
        self._login_text = {}
        self.eye_open = make_eye_icon(False)
        self.eye_closed = make_eye_icon(True)

        self._build_ui()
        self._register_login(self.wallet.current)
        self.wallet.save()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------------------------------------------------------------- shell
    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        container = ctk.CTkFrame(self, fg_color=THEME["bg"], corner_radius=0)
        container.grid(row=0, column=0, sticky="nsew")
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.pages = {}
        for name, builder in (("home", self._build_home),
                              ("payments", self._build_payments),
                              ("more", self._build_more)):
            page = ctk.CTkFrame(container, fg_color=THEME["bg"], corner_radius=0)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = page
            builder(page)
        self._build_nav()
        self.show_page("home")

    def _build_nav(self):
        nav = ctk.CTkFrame(self, fg_color=THEME["card"], corner_radius=0, height=64)
        nav.grid(row=1, column=0, sticky="ew")
        self.nav_buttons = {}
        for col, (key, icon, label) in enumerate((("home", "⌂", "Home"),
                                                  ("payments", "₵", "Payments"),
                                                  ("more", "☰", "More"))):
            nav.grid_columnconfigure(col, weight=1)
            btn = ctk.CTkButton(nav, text=f"{icon}\n{label}", height=60, corner_radius=0,
                                fg_color="transparent", hover_color=THEME["bg"],
                                text_color=THEME["muted"], font=F(12),
                                command=lambda k=key: self.show_page(k))
            btn.grid(row=0, column=col, sticky="nsew")
            self.nav_buttons[key] = btn

    def show_page(self, name):
        self.pages[name].tkraise()
        for key, btn in self.nav_buttons.items():
            active = key == name
            btn.configure(text_color=THEME["primary_blue"] if active else THEME["muted"],
                          font=F(12, "bold" if active else "normal"))

    def _circle_button(self, parent, glyph, label, command, x, y, size=56, font_size=24):
        """Round icon button with a caption underneath, centred on x."""
        ctk.CTkButton(parent, text=glyph, width=size, height=size, corner_radius=size // 2,
                      fg_color=THEME["primary_blue"], hover_color=("#16306F", "#1D4ED8"),
                      text_color=THEME["gold"], font=F(font_size, "bold"),
                      command=command).place(x=x, y=y, anchor="n")
        ctk.CTkLabel(parent, text=label, font=F(11), justify="center",
                     text_color=THEME["text_main"]).place(x=x, y=y + size + 4, anchor="n")

    def _place_to_bottom(self, widget, y, margin=8):
        widget.place(relx=0.5, rely=1, y=-margin, anchor="s", relwidth=0.93,
                     relheight=(self.page_h - y - margin) / self.page_h)

    def _list_box(self, page, y):
        """A scrolling list that fills the page from `y` to the bottom."""
        box = ctk.CTkFrame(page, fg_color="transparent", corner_radius=0)
        self._place_to_bottom(box, y)
        lst = ctk.CTkScrollableFrame(box, fg_color="transparent", corner_radius=0)
        lst.pack(fill="both", expand=True)
        return box, lst

    def _fill_history(self, frame, transactions, empty_text="No transactions yet."):
        for child in frame.winfo_children():
            child.destroy()
        if not transactions:
            ctk.CTkLabel(frame, text=empty_text, font=F(13),
                         text_color=THEME["muted"]).pack(pady=24)
            return
        for tx in transactions:
            row = ctk.CTkFrame(frame, fg_color=THEME["card"], corner_radius=12)
            row.pack(fill="x", pady=3, padx=2)
            row.grid_columnconfigure(0, weight=1)
            note = tx.note if len(tx.note) <= 26 else tx.note[:25] + "…"
            title = f"{tx.kind} · {note}" if note else tx.kind
            ctk.CTkLabel(row, text=title, font=F(13, "bold"), anchor="w",
                         text_color=THEME["text_main"]).grid(row=0, column=0, sticky="w",
                                                             padx=12, pady=(7, 0))
            ctk.CTkLabel(row, text=f"{tx.timestamp:%d %b %Y, %H:%M}", font=F(11), anchor="w",
                         text_color=THEME["muted"]).grid(row=1, column=0, sticky="w",
                                                         padx=12, pady=(0, 7))
            sign, color = ("+", THEME["credit_color"]) if tx.is_credit else ("-", THEME["delete_color"])
            ctk.CTkLabel(row, text=f"{sign}{money(tx.amount)}", font=F(13, "bold"),
                         text_color=color).grid(row=0, column=1, rowspan=2, padx=12)

    # ----------------------------------------------------------------- home
    def _build_home(self, page):
        header = ctk.CTkFrame(page, fg_color=THEME["primary_blue"], corner_radius=0, height=214)
        header.place(x=0, y=0, relwidth=1)

        self.avatar = ctk.CTkLabel(header, text="", width=52, height=52, corner_radius=26,
                                   fg_color=THEME["gold"], text_color="#FFFFFF",
                                   font=F(24, "bold"))
        self.avatar.place(x=20, y=18)
        ctk.CTkLabel(header, text="Welcome,", font=F(14), text_color="#FFFFFF").place(x=92, y=14)
        self.lbl_name = ctk.CTkLabel(header, text="", font=F(18, "bold"), text_color="#FFFFFF")
        self.lbl_name.place(x=92, y=34)
        self.lbl_login = ctk.CTkLabel(header, text="", font=F(11), text_color=THEME["header_sub"])
        self.lbl_login.place(x=92, y=62)
        ctk.CTkButton(header, text="⏻", width=40, height=40, corner_radius=20,
                      fg_color="transparent", hover_color=("#2B4BA8", "#1D4ED8"),
                      border_width=2, border_color="#FFFFFF", text_color=THEME["gold"],
                      font=F(18, "bold"), command=self.logout).place(relx=1, x=-20, y=20, anchor="ne")

        ctk.CTkLabel(header, text="My Accounts", font=F(16, "bold"),
                     text_color="#FFFFFF").place(x=20, y=96)
        ctk.CTkButton(header, text="View Accounts", width=10, height=24,
                      fg_color="transparent", hover_color=("#2B4BA8", "#1D4ED8"),
                      text_color="#FFFFFF", font=F(14, "bold", underline=True),
                      command=self.open_account_picker).place(relx=1, x=-16, y=96, anchor="ne")

        # account card
        card = ctk.CTkFrame(
            page,
            fg_color=THEME["card"],
            bg_color=THEME["gold"],
            corner_radius=28,
            border_width=1.5,
            border_color=THEME["gold"],
            width=372,
            height=185)
        card.place(relx=0.5, y=134, anchor="n")
        self.lbl_type = ctk.CTkLabel(card, text="", font=F(15, "bold"), text_color=THEME["text_main"])
        self.lbl_type.place(x=20, y=12)
        self.lbl_phone = ctk.CTkLabel(card, text="", font=F(13, "bold"), text_color=THEME["gold"])
        self.lbl_phone.place(relx=1, x=-20, y=13, anchor="ne")

        bal_row = ctk.CTkFrame(card, fg_color="transparent")
        bal_row.place(relx=0.5, y=38, anchor="n")
        self.lbl_balance = ctk.CTkLabel(bal_row, text="", font=F(26, "bold"),
                                        text_color=THEME["text_main"])
        self.lbl_balance.grid(row=0, column=0)
        self.btn_eye = ctk.CTkButton(bal_row, text="", image=self.eye_closed, width=34, height=34,
                                     fg_color="transparent", hover_color=THEME["bg"],
                                     command=self.toggle_balance)
        self.btn_eye.grid(row=0, column=1, padx=(8, 0))
        self.lbl_hint = ctk.CTkLabel(card, text="", font=F(11), text_color=THEME["muted"])
        self.lbl_hint.place(relx=0.5, y=82, anchor="n")

        self._circle_button(card, "↗", "Share\nDetails", self.share_details, x=110, y=106, size=44, font_size=20)
        self._circle_button(card, "≡", "Last 10\nTransactions", self.open_last_ten, x=262, y=106, size=44, font_size=20)

        # quick access
        ctk.CTkLabel(page, text="Quick Access", font=F(16, "bold"),
                     text_color=THEME["text_main"]).place(x=22, y=326)
        ctk.CTkButton(page, text="View All", width=10, height=24, fg_color="transparent",
                      hover_color=THEME["bg"], text_color=THEME["primary_blue"],
                      font=F(14, "bold", underline=True),
                      command=lambda: self.show_page("payments")).place(relx=1, x=-18, y=324, anchor="ne")
        quick = (("⇄", "Transfers", self.open_send), ("↓", "Withdraw", self.open_withdraw),
                 ("☎", "Buy\nAirtime", self.open_airtime), ("+", "Deposit", self.open_deposit))
        for i, (glyph, label, cmd) in enumerate(quick):
            self._circle_button(page, glyph, label, cmd, x=55 + i * 97, y=346, size=50)

        # recent activities
        pill = ctk.CTkFrame(page, fg_color=THEME["border"], corner_radius=22, height=44)
        pill.place(relx=0.5, y=432, anchor="n", relwidth=0.93)
        ctk.CTkButton(pill, text="Recent Activities", width=190, height=36, corner_radius=18,
                      fg_color=THEME["primary_blue"], hover_color=THEME["primary_blue"],
                      text_color="#FFFFFF", font=F(14, "bold"),
                      command=self.toggle_recent).place(x=4, y=4)
        self.btn_chevron = ctk.CTkButton(pill, text="▾", width=36, height=36, corner_radius=18,
                                         fg_color="transparent", hover_color=THEME["bg"],
                                         text_color=THEME["primary_blue"], font=F(16, "bold"),
                                         command=self.toggle_recent)
        self.btn_chevron.place(relx=1, x=-6, y=4, anchor="ne")
        self.recent_box, self.recent_list = self._list_box(page, 482)

    def toggle_recent(self):
        self.recent_open = not self.recent_open
        if self.recent_open:
            self._place_to_bottom(self.recent_box, 520)
        else:
            self.recent_box.place_forget()
        self.btn_chevron.configure(text="▾" if self.recent_open else "▸")

    def toggle_balance(self):
        self.balance_visible = not self.balance_visible
        self.refresh()

    # ------------------------------------------------------------- payments
    def _build_payments(self, page):
        header = ctk.CTkFrame(page, fg_color=THEME["primary_blue"], corner_radius=0, height=96)
        header.place(x=0, y=0, relwidth=1)
        ctk.CTkLabel(header, text="Payments", font=F(22, "bold"),
                     text_color="#FFFFFF").place(x=20, y=16)
        self.lbl_pay_sub = ctk.CTkLabel(header, text="", font=F(12), text_color=THEME["header_sub"])
        self.lbl_pay_sub.place(x=20, y=52)

        services = ctk.CTkFrame(page, fg_color=THEME["card"], bg_color=THEME["gold"], corner_radius=22, border_width=1.5,
                                border_color=THEME["gold"], width=372, height=220)
        services.place(relx=0.5, y=72, anchor="n")
        actions = (("⇄", "Send\nMoney", self.open_send), ("↓", "Withdraw", self.open_withdraw),
                   ("+", "Deposit", self.open_deposit), ("☎", "Buy\nAirtime", self.open_airtime),
                   ("≡", "Mini\nStatement", self.make_statement))
        for i, (glyph, label, cmd) in enumerate(actions):
            row, col = divmod(i, 3)
            x = 62 + col * 124 if row == 0 else 124 + col * 124   # 2nd row has 2 buttons, centred
            self._circle_button(services, glyph, label, cmd, x=x, y=18 + row * 112)

        ctk.CTkLabel(page, text="All Transactions", font=F(16, "bold"),
                     text_color=THEME["text_main"]).place(x=22, y=326)
        _, self.payments_list = self._list_box(page, 356)

    # ----------------------------------------------------------------- more
    def _build_more(self, page):
        header = ctk.CTkFrame(page, fg_color=THEME["primary_blue"], corner_radius=0, height=96)
        header.place(x=0, y=0, relwidth=1)
        ctk.CTkLabel(header, text="More", font=F(22, "bold"),
                     text_color="#FFFFFF").place(x=20, y=16)
        self.lbl_more_sub = ctk.CTkLabel(header, text="", font=F(12), text_color=THEME["header_sub"])
        self.lbl_more_sub.place(x=20, y=52)

        menu = ctk.CTkFrame(page, fg_color="transparent")
        menu.place(relx=0.5, y=108, anchor="n", relwidth=0.93)

        def menu_button(text, cmd, color=THEME["text_main"]):
            ctk.CTkButton(menu, text=f"   {text}", anchor="w", height=50, corner_radius=14,
                          fg_color=THEME["card"], hover_color=("#EAF1FB", "#334155"),
                          text_color=color, font=F(15, "bold"), border_width=1,
                          border_color=THEME["border"], command=cmd).pack(fill="x", pady=4)

        menu_button("Switch account", self.open_account_picker)
        menu_button("New account", self.open_new_account)
        menu_button("Change MoMo PIN", self.open_change_pin)
        menu_button("Mini statement", self.make_statement)
        menu_button("Add interest (Savings)", self.open_interest)

        dark_row = ctk.CTkFrame(menu, fg_color=THEME["card"], corner_radius=14, height=50,
                                border_width=1, border_color=THEME["border"])
        dark_row.pack(fill="x", pady=4)
        ctk.CTkLabel(dark_row, text="   Dark mode", font=F(15, "bold"),
                     text_color=THEME["text_main"]).pack(side="left", padx=(8, 0), pady=13)
        self.dark_switch = ctk.CTkSwitch(dark_row, text="", width=46,
                                         progress_color=THEME["primary_blue"],
                                         command=self.toggle_dark_mode)
        self.dark_switch.pack(side="right", padx=14)
        if self.wallet.dark_mode:
            self.dark_switch.select()

        menu_button("Log out", self.logout, THEME["logout_color"])

    def toggle_dark_mode(self):
        self.wallet.dark_mode = bool(self.dark_switch.get())
        ctk.set_appearance_mode("dark" if self.wallet.dark_mode else "light")
        self.wallet.save()

    # -------------------------------------------------------------- refresh
    def refresh(self):
        acc = self.wallet.current
        self.avatar.configure(text=acc.name[:1].upper())
        self.lbl_name.configure(text=acc.name)
        self.lbl_login.configure(text=f"Last login date {self._login_text.get(acc.phone, '')}")

        if acc.locked:
            self.lbl_type.configure(text=f"{acc.LABEL} · LOCKED", text_color=THEME["delete_color"])
        else:
            self.lbl_type.configure(text=acc.LABEL, text_color=THEME["text_main"])
        self.lbl_phone.configure(text=acc.phone)
        if self.balance_visible:
            self.lbl_balance.configure(text=money(acc.balance))
            self.lbl_hint.configure(text=acc.limit_hint())
        else:
            self.lbl_balance.configure(text=f"{CURRENCY} XXXX.XX")
            self.lbl_hint.configure(text="Tap the eye to show your balance")
        self.btn_eye.configure(image=self.eye_open if self.balance_visible else self.eye_closed)

        self._fill_history(self.recent_list, acc.history[::-1][:5],
                           "No activity yet. Make a deposit to get started.")
        self._fill_history(self.payments_list, acc.history[::-1])
        sub = f"{acc.name} · {acc.LABEL} · {acc.phone}"
        self.lbl_pay_sub.configure(text=sub)
        self.lbl_more_sub.configure(text=sub)

    def _register_login(self, acc):
        """Remember the previous login for the header, then stamp this one."""
        if acc.phone in self._login_text:
            return
        self._login_text[acc.phone] = (acc.last_login.strftime("%d-%m-%Y %I:%M %p")
                                       if acc.last_login else "First login")
        acc.last_login = datetime.now()

    def switch_account(self, phone):
        self.wallet.current_phone = phone
        self.balance_visible = False
        self._register_login(self.wallet.current)
        self.wallet.save()
        self.refresh()

    # ----------------------------------------------------- safety / security
    def run_safely(self, func, *args, parent=None, **kwargs):
        """Run `func`, turning expected errors into friendly message boxes.

        Returns whatever `func` returns, or None if an error was reported.
        The wallet is saved and the screen refreshed either way (a wrong PIN
        changes the attempt counter, for example).
        """
        parent = parent or self
        try:
            return func(*args, **kwargs)
        except LimitExceededError as exc:
            self.alert("Limit exceeded", str(exc), "warning", parent)
        except AccountLockedError as exc:
            self.alert("Account locked", str(exc), "cancel", parent)
        except InvalidPINError as exc:
            self.alert("Wrong PIN", str(exc), "cancel", parent)
        except InsufficientFundsError as exc:
            self.alert("Insufficient funds", str(exc), "cancel", parent)
        except WalletError as exc:
            self.alert("Can't complete that", str(exc), "cancel", parent)
        except OSError as exc:
            self.alert("File error", f"Couldn't write the file:\n{exc}", "cancel", parent)
        except Exception:
            traceback.print_exc()
            self.alert("Unexpected error",
                       "Something went wrong. Details were printed to the console.",
                       "cancel", parent)
        finally:
            self.wallet.save()
            self.refresh()
        return None

    def alert(self, title, message, icon="info", parent=None):
        """Modal CTkMessagebox. icon: info, check, warning, cancel or question."""
        CTkMessagebox(master=parent or self, title=title, message=message, icon=icon,
                      option_1="OK", **msgbox_style()).get()

    def confirm(self, title, message, parent=None):
        box = CTkMessagebox(master=parent or self, title=title, message=message, icon="question",
                            option_1="No", option_2="Yes", **msgbox_style())
        return box.get() == "Yes"

    def require_pin(self, parent=None):
        """Ask for the current account's PIN. True = verified, False = cancelled."""
        acc = self.wallet.current
        if acc.locked:
            raise AccountLockedError("This account is locked after too many wrong PIN attempts.")
        pin = PinDialog(parent or self, "PIN required",
                        f"Enter the 4-digit PIN for {acc.phone}").get_pin()
        if pin is None:
            return False
        return acc.verify_pin(pin.strip())

    # -------------------------------------------------------------- dialogs
    def _new_dialog(self, title, width=320):
        dlg = ctk.CTkToplevel(self)
        dlg.title(title)
        dlg.configure(fg_color=THEME["bg"])
        dlg.resizable(False, False)
        dlg.transient(self)
        body = ctk.CTkFrame(dlg, fg_color=THEME["bg"], corner_radius=0, width=width)
        body.pack(fill="both", expand=True)
        return dlg, body

    def _show_dialog(self, dlg):
        # No grab_set here: a grabbing window would block the CTkMessagebox pop-ups.
        center_on(dlg, self, top_fraction=0.33)
        dlg.after(100, lambda: dlg.winfo_exists() and (dlg.lift(), dlg.focus_force()))

    def _button(self, parent, text, command, primary=True):
        if primary:
            return ctk.CTkButton(parent, text=text, height=40, corner_radius=12,
                                 fg_color=THEME["primary_blue"], hover_color=("#16306F", "#1D4ED8"),
                                 text_color="#FFFFFF", font=F(14, "bold"), command=command)
        return ctk.CTkButton(parent, text=text, height=40, corner_radius=12,
                             fg_color=THEME["card"], hover_color=THEME["border"],
                             border_width=1, border_color=THEME["border"],
                             text_color=THEME["text_main"], font=F(14, "bold"), command=command)

    def open_form(self, title, heading, fields, submit_text, on_submit, subtitle=""):
        """Generic form in a CTkToplevel. on_submit(values, dlg) -> True closes it."""
        dlg, body = self._new_dialog(title)
        ctk.CTkLabel(body, text=heading, font=F(18, "bold"),
                     text_color=THEME["text_main"]).pack(anchor="w", padx=20, pady=(18, 2))
        if subtitle:
            ctk.CTkLabel(body, text=subtitle, font=F(12), text_color=THEME["muted"],
                         justify="left", wraplength=280).pack(anchor="w", padx=20)
        widgets = {}
        for field in fields:
            ctk.CTkLabel(body, text=field["label"], font=F(12, "bold"),
                         text_color=THEME["text_main"]).pack(anchor="w", padx=20, pady=(12, 3))
            if field.get("choices"):
                widget = ctk.CTkOptionMenu(body, values=field["choices"], width=280, height=36,
                                           fg_color=THEME["card"], button_color=THEME["primary_blue"],
                                           button_hover_color=("#16306F", "#1D4ED8"),
                                           text_color=THEME["text_main"], font=F(13))
                widget.set(field["choices"][0])
            else:
                extra = {"show": field["show"]} if field.get("show") else {}
                widget = ctk.CTkEntry(body, width=280, height=36, font=F(13),
                                      placeholder_text=field.get("hint", ""), **extra)
            widget.pack(padx=20)
            widgets[field["key"]] = widget

        def submit(_event=None):
            values = {key: w.get().strip() for key, w in widgets.items()}
            if self.run_safely(on_submit, values, dlg, parent=dlg):
                dlg.destroy()

        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(18, 18))
        row.grid_columnconfigure((0, 1), weight=1)
        self._button(row, "Cancel", dlg.destroy, primary=False).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self._button(row, submit_text, submit).grid(row=0, column=1, padx=(6, 0), sticky="ew")
        dlg.bind("<Return>", submit)
        self._show_dialog(dlg)
        first = next(iter(widgets.values()), None)
        if isinstance(first, ctk.CTkEntry):
            first.focus()

    # ------------------------------------------------------- money actions
    def open_send(self):
        self.open_form("Send money", "Send money",
                       [{"key": "phone", "label": "Recipient phone number", "hint": "0241234567"},
                        {"key": "amount", "label": f"Amount ({CURRENCY})", "hint": "0.00"}],
                       "Send", self._do_send,
                       subtitle="Your PIN is needed to confirm.")

    def _do_send(self, values, dlg):
        acc = self.wallet.current
        phone = validate_phone(values["phone"])
        amount = parse_amount(values["amount"])
        if phone == acc.phone:
            raise ValidationError("You can't send money to your own number.")
        if not self.require_pin(dlg):
            return False
        recipient = self.wallet.transfer(acc, phone, amount)
        who = recipient.name if recipient else phone
        self.alert("Money sent", f"{money(amount)} sent to {who}.", "check", dlg)
        return True

    def open_withdraw(self):
        self.open_form("Withdraw", "Withdraw cash",
                       [{"key": "amount", "label": f"Amount ({CURRENCY})", "hint": "0.00"}],
                       "Withdraw", self._do_withdraw, subtitle="Your PIN is needed to confirm.")

    def _do_withdraw(self, values, dlg):
        amount = parse_amount(values["amount"])
        if not self.require_pin(dlg):
            return False
        self.wallet.current.withdraw(amount)
        self.alert("Withdrawal done", f"You withdrew {money(amount)}.", "check", dlg)
        return True

    def open_deposit(self):
        self.open_form("Deposit", "Deposit money",
                       [{"key": "amount", "label": f"Amount ({CURRENCY})", "hint": "0.00"}],
                       "Deposit", self._do_deposit)

    def _do_deposit(self, values, dlg):
        amount = parse_amount(values["amount"])
        self.wallet.current.deposit(amount, note="Cash in")
        self.alert("Deposit done", f"{money(amount)} added to your account.", "check", dlg)
        return True

    def open_airtime(self):
        self.open_form("Buy airtime", "Buy airtime",
                       [{"key": "network", "label": "Network", "choices": NETWORKS},
                        {"key": "amount", "label": f"Amount ({CURRENCY})", "hint": "0.00"}],
                       "Buy", self._do_airtime, subtitle="Your PIN is needed to confirm.")

    def _do_airtime(self, values, dlg):
        amount = parse_amount(values["amount"])
        network = values["network"]
        if not self.require_pin(dlg):
            return False
        self.wallet.current.withdraw(amount, kind="Airtime", note=network)
        self.alert("Airtime bought", f"{money(amount)} of {network} airtime bought.", "check", dlg)
        return True

    def open_interest(self):
        acc = self.wallet.current
        if not isinstance(acc, SavingsAccount):
            self.alert("Savings accounts only",
                       "Interest can only be added to a Savings account.\n"
                       "Use 'Switch account' to open one.", "info")
            return
        self.open_form("Add interest", "Add interest",
                       [{"key": "rate", "label": "Interest rate (%)", "hint": "e.g. 5"}],
                       "Add interest", self._do_interest,
                       subtitle=f"Current balance: {money(acc.balance)}")

    def _do_interest(self, values, dlg):
        tx = self.wallet.current.add_interest(parse_amount(values["rate"]) / 100)
        self.alert("Interest added", f"{money(tx.amount)} interest added.", "check", dlg)
        return True

    # ----------------------------------------------------- account actions
    def open_new_account(self):
        self.open_form("New account", "New account",
                       [{"key": "name", "label": "Name", "hint": "Full name"},
                        {"key": "phone", "label": "Phone", "hint": "0241234567"},
                        {"key": "type", "label": "Type", "choices": list(ACCOUNT_CHOICES)},
                        {"key": "pin", "label": "4-digit PIN", "hint": "••••", "show": "*"}],
                       "Create account", self._do_new_account)

    def _do_new_account(self, values, dlg):
        acc = self.wallet.register(values["name"], values["phone"], values["pin"], values["type"])
        self.wallet.save()
        self.alert("Account created",
                   f"{acc.LABEL} created for {acc.name} ({acc.phone}).", "check", dlg)
        self.switch_account(acc.phone)
        return True

    def open_change_pin(self):
        self.open_form("Change MoMo PIN", "Change MoMo PIN",
                       [{"key": "current", "label": "Current PIN", "hint": "••••", "show": "*"},
                        {"key": "new", "label": "New PIN", "hint": "••••", "show": "*"},
                        {"key": "confirm", "label": "Confirm new PIN", "hint": "••••", "show": "*"}],
                       "Change PIN", self._do_change_pin,
                       subtitle="A wrong current PIN counts towards locking the account.")

    def _do_change_pin(self, values, dlg):
        if values["new"] != values["confirm"]:
            raise ValidationError("The new PIN and its confirmation don't match.")
        self.wallet.current.change_pin(values["current"], values["new"])
        self.alert("PIN changed", "Your MoMo PIN has been changed.", "check", dlg)
        return True

    def open_account_picker(self):
        dlg, body = self._new_dialog("My Accounts")
        ctk.CTkLabel(body, text="My Accounts", font=F(18, "bold"),
                     text_color=THEME["text_main"]).pack(anchor="w", padx=20, pady=(18, 8))
        lst = ctk.CTkScrollableFrame(body, fg_color="transparent", width=290,
                                     height=min(300, 66 * len(self.wallet.accounts) + 8))
        lst.pack(padx=14)

        def pick(phone):
            dlg.destroy()
            self.switch_account(phone)

        for acc in self.wallet.accounts:
            current = acc is self.wallet.current
            ctk.CTkButton(lst, text=f"{acc.name}\n{acc.LABEL} · {acc.phone}", anchor="w", height=56,
                          corner_radius=14, font=F(13, "bold"),
                          fg_color=THEME["primary_blue"] if current else THEME["card"],
                          hover_color=("#16306F", "#1D4ED8") if current else THEME["border"],
                          text_color="#FFFFFF" if current else THEME["text_main"],
                          command=lambda p=acc.phone: pick(p)).pack(fill="x", pady=4, padx=2)

        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(10, 18))
        row.grid_columnconfigure((0, 1), weight=1)
        self._button(row, "Close", dlg.destroy, primary=False).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self._button(row, "New account",
                     lambda: (dlg.destroy(), self.open_new_account())).grid(row=0, column=1, padx=(6, 0), sticky="ew")
        self._show_dialog(dlg)

    def open_last_ten(self):
        acc = self.wallet.current
        dlg, body = self._new_dialog("Last 10 Transactions", width=350)
        ctk.CTkLabel(body, text="Last 10 Transactions", font=F(18, "bold"),
                     text_color=THEME["text_main"]).pack(anchor="w", padx=20, pady=(18, 0))
        ctk.CTkLabel(body, text=f"{acc.name} · {acc.phone}", font=F(12),
                     text_color=THEME["muted"]).pack(anchor="w", padx=20)
        lst = ctk.CTkScrollableFrame(body, fg_color="transparent", width=310, height=340)
        lst.pack(padx=14, pady=8)
        self._fill_history(lst, acc.history[::-1][:10])
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(4, 18))
        row.grid_columnconfigure((0, 1), weight=1)
        self._button(row, "Close", dlg.destroy, primary=False).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self._button(row, "Mini statement",
                     lambda: self.make_statement(dlg)).grid(row=0, column=1, padx=(6, 0), sticky="ew")
        self._show_dialog(dlg)

    def share_details(self):
        acc = self.wallet.current
        text = f"{acc.name}\n{acc.LABEL}\nMobile money number: {acc.phone}"
        self.clipboard_clear()
        self.clipboard_append(text)
        self.alert("Details copied",
                   f"{text}\n\nCopied to the clipboard. Paste it into any chat.", "check")

    def make_statement(self, parent=None):
        path = self.run_safely(self.wallet.current.write_statement, parent=parent)
        if path:
            self.alert("Mini statement saved", f"Saved to:\n{path}", "check", parent)

    def logout(self):
        if self.confirm("Log out", "Do you want to log out of JeamPay?"):
            self.on_close()

    def on_close(self):
        self.wallet.save()
        self.destroy()


# --- App Entry Point ---
def main():
    app = JeamPayApp()
    app.mainloop()

if __name__ == "__main__":
    main()