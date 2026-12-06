# VERSION 3 (second improvement): cleaner design. Normal users only see a login card.
# The database (salts + hashes) and the security log are in a separate Admin panel window.
import tkinter as tk
from tkinter import messagebox
import hashlib
import secrets
from datetime import datetime

# ---------------- SETTINGS (change APP_NAME to your theme) ----------------
APP_NAME = "ShieldGate"
MAX_ATTEMPTS = 3          # failed logins in a row before the alert
LOCK_MS = 30000           # login button locked for 30 seconds after alert
CODE_LIFETIME_MS = 60000  # one-time code expires after 60 seconds

# ---------------- COLOURS ----------------
BG = "#0f1b33"            # window background
CARD = "#16284d"          # login card background
FIELD = "#0b1325"         # entry boxes and log boxes
TEXT = "#d6e2ff"          # normal text
MUTED = "#8fa3cc"         # small grey-blue text
ACCENT = "#ffb347"        # orange accent
RED = "#ff5c5c"
GREEN = "#5cff8a"

# ---------------- DATA ----------------
users = {}                # our "database": username -> {"salt": ..., "hash": ...}
failed_attempts = 0       # failed logins in a row
current_code = None       # the active one-time code (None = no code)
current_user = None       # who is waiting to enter the code
expire_job = None         # id of the expiry timer so we can cancel it


# ======================= LOGIC FUNCTIONS (no Tkinter) =======================
def make_salt():
    # random 32-character salt from a secure random generator
    return secrets.token_hex(16)


def hash_password(password, salt):
    # join salt + password, turn into bytes, hash with SHA-256
    return hashlib.sha256((salt + password).encode()).hexdigest()


def verify_password(password, salt, stored_hash):
    # hash the attempt with the stored salt and compare safely
    return secrets.compare_digest(hash_password(password, salt), stored_hash)


def make_code():
    # random number 0-999999, padded to 6 digits (4821 -> 004821)
    return str(secrets.randbelow(1000000)).zfill(6)


def password_ok(password):
    # at least 6 characters and at least one number
    return len(password) >= 6 and any(ch.isdigit() for ch in password)


def log_tag(text):
    # choose a colour tag from the start of the message
    if text.startswith("ALERT"):
        return "alert"
    if text.startswith("FAILED"):
        return "failed"
    if text.startswith("SUCCESS"):
        return "success"
    return "normal"


def log_event(text):
    # time-stamped security log, like real intrusion detection
    stamp = datetime.now().strftime("%H:%M:%S")
    log_box.config(state="normal")                       # unlock the box so we can write
    log_box.insert(tk.END, f"[{stamp}] {text}\n", log_tag(text))
    log_box.see(tk.END)                                  # scroll to the newest line
    log_box.config(state="disabled")                     # lock it again (read-only)


def refresh_db():
    # show what is really stored: only salt and hash, never the password
    db_box.config(state="normal")
    db_box.delete("1.0", tk.END)
    if not users:
        db_box.insert(tk.END, "(no users registered yet)\n")
    for name, record in users.items():
        db_box.insert(tk.END, f"user: {name}\n  salt: {record['salt']}\n  hash: {record['hash']}\n\n")
    db_box.config(state="disabled")


def update_status():
    # shows the failed-login counter, turns red when the threshold is reached
    colour = RED if failed_attempts >= MAX_ATTEMPTS else ACCENT
    status_label.config(text=f"Failed attempts: {failed_attempts} of {MAX_ATTEMPTS}", fg=colour)


# ======================= EVENT HANDLERS (Tkinter calls these) =======================
def on_register():
    username = user_entry.get().strip()
    password = pass_entry.get()

    if username == "" or password == "":
        messagebox.showerror("Register", "Enter a username and password.")
        return
    if username in users:
        messagebox.showerror("Register", "That username is taken.")
        return
    if not password_ok(password):
        messagebox.showerror("Register", "Password needs 6+ characters and at least one number.")
        return

    salt = make_salt()                                   # new salt for every user
    users[username] = {"salt": salt, "hash": hash_password(password, salt)}
    refresh_db()
    log_event(f"REGISTERED user '{username}'")
    messagebox.showinfo("Register", "Account created. You can log in now.")
    pass_entry.delete(0, tk.END)


def on_login(event=None):
    global failed_attempts, current_code, current_user, expire_job

    username = user_entry.get().strip()
    password = pass_entry.get()

    valid = username in users and verify_password(password, users[username]["salt"], users[username]["hash"])

    if not valid:
        failed_attempts += 1                             # count the failure
        update_status()
        log_event(f"FAILED login for '{username}' (attempt {failed_attempts} of {MAX_ATTEMPTS})")

        if failed_attempts >= MAX_ATTEMPTS:              # threshold reached: raise the alert
            log_event(f"ALERT: {failed_attempts} failed logins in a row. Login locked.")
            messagebox.showwarning("SECURITY ALERT", "Too many failed logins. Login locked for 30 seconds.")
            login_button.config(state="disabled")
            root.after(LOCK_MS, unlock_login)            # timer event: unlock later
        else:
            messagebox.showerror("Login", "Username or password is incorrect.")  # vague on purpose
        return

    # correct password: reset the counter, then second step
    failed_attempts = 0
    update_status()
    log_event(f"Password correct for '{username}'. One-time code sent.")

    current_user = username
    current_code = make_code()
    messagebox.showinfo("Text message (simulated)", f"Your one-time code is {current_code}")

    login_frame.pack_forget()                            # hide the login screen
    code_frame.pack(fill="x")                            # show the code screen
    code_entry.delete(0, tk.END)

    if expire_job is not None:
        root.after_cancel(expire_job)                    # cancel any older timer
    expire_job = root.after(CODE_LIFETIME_MS, expire_code)


def on_verify(event=None):
    global current_code, current_user, expire_job

    if current_code is None:
        messagebox.showerror("Verify", "Code expired. Log in again.")
        back_to_login()
        return

    if code_entry.get().strip() == current_code:
        log_event(f"SUCCESS: '{current_user}' fully logged in (password + code)")
        messagebox.showinfo("Welcome", f"Welcome, {current_user}! Login complete.")
        current_code = None                              # one-time: delete after use
        if expire_job is not None:
            root.after_cancel(expire_job)
            expire_job = None
        back_to_login()
    else:
        log_event(f"FAILED one-time code for '{current_user}'")
        messagebox.showerror("Verify", "Wrong code.")


def on_clear():
    user_entry.delete(0, tk.END)
    pass_entry.delete(0, tk.END)


def unlock_login():
    global failed_attempts
    failed_attempts = 0                                  # fresh start after the lockout
    update_status()
    login_button.config(state="normal")
    log_event("Login unlocked after lockout. Counter reset.")


def expire_code():
    global current_code
    if current_code is not None:
        current_code = None
        log_event("One-time code expired.")
        messagebox.showwarning("Verify", "Code expired. Log in again.")
        back_to_login()


def back_to_login():
    code_frame.pack_forget()
    login_frame.pack(fill="x")
    pass_entry.delete(0, tk.END)


def open_admin():
    admin.deiconify()                                    # show the hidden admin window
    admin.lift()                                         # bring it to the front


def close_admin():
    admin.withdraw()                                     # hide it again (keeps the data)


# ======================= INTERFACE =======================
def make_button(parent, text, command, primary=False):
    # one style for all buttons: orange for the main action, dark for the rest
    if primary:
        bg, fg = ACCENT, "#1a1a1a"
    else:
        bg, fg = "#26396a", "white"
    return tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                     activebackground=bg, activeforeground=fg, relief="flat",
                     font=("Arial", 10, "bold"), cursor="hand2", padx=12, pady=6)


def make_entry(parent, show=None):
    # one style for all entry boxes
    return tk.Entry(parent, font=("Arial", 11), bg=FIELD, fg="white", insertbackground="white",
                    relief="flat", highlightthickness=1, highlightbackground="#2c4170",
                    highlightcolor=ACCENT, show=show)


root = tk.Tk()
root.title(APP_NAME)
root.geometry("460x600")
root.resizable(False, False)
root.configure(bg=BG)

tk.Label(root, text=APP_NAME, font=("Arial", 26, "bold"), bg=BG, fg="white").pack(pady=(25, 0))
tk.Label(root, text="Two-step secure sign in", font=("Arial", 11), bg=BG, fg=MUTED).pack(pady=(0, 15))

# --- the card holds the login screen and the code screen ---
card = tk.Frame(root, bg=CARD, padx=30, pady=25)
card.pack(padx=35, fill="x")

# login screen
login_frame = tk.Frame(card, bg=CARD)
login_frame.pack(fill="x")

tk.Label(login_frame, text="Username", bg=CARD, fg=TEXT, font=("Arial", 10)).pack(anchor="w")
user_entry = make_entry(login_frame)
user_entry.pack(fill="x", ipady=6, pady=(2, 12))

tk.Label(login_frame, text="Password", bg=CARD, fg=TEXT, font=("Arial", 10)).pack(anchor="w")
pass_entry = make_entry(login_frame, show="*")             # hides the password as it is typed
pass_entry.pack(fill="x", ipady=6, pady=(2, 18))

login_button = make_button(login_frame, "Log in", on_login, primary=True)   # no brackets after on_login
login_button.pack(fill="x")

row = tk.Frame(login_frame, bg=CARD)
row.pack(fill="x", pady=(10, 0))
make_button(row, "Register", on_register).pack(side="left", expand=True, fill="x", padx=(0, 5))
make_button(row, "Clear", on_clear).pack(side="left", expand=True, fill="x", padx=(5, 0))

pass_entry.bind("<Return>", on_login)                       # Enter key event

# code screen (hidden until the password is correct)
code_frame = tk.Frame(card, bg=CARD)
tk.Label(code_frame, text="Check your phone", font=("Arial", 14, "bold"), bg=CARD, fg="white").pack()
tk.Label(code_frame, text="Enter the 6-digit code we sent you", bg=CARD, fg=MUTED).pack(pady=(0, 12))
code_entry = make_entry(code_frame)
code_entry.config(justify="center", font=("Arial", 16))
code_entry.pack(fill="x", ipady=6, pady=(0, 15))
make_button(code_frame, "Verify", on_verify, primary=True).pack(fill="x")
code_entry.bind("<Return>", on_verify)

# --- failed-attempt counter ---
status_label = tk.Label(root, text=f"Failed attempts: 0 of {MAX_ATTEMPTS}", bg=BG, fg=ACCENT,
                        font=("Arial", 11, "bold"))
status_label.pack(pady=(18, 0))

# --- admin button ---
make_button(root, "Open admin panel", open_admin).pack(pady=(25, 4))
tk.Label(root, text="Shows the stored salts and hashes and the security log",
         bg=BG, fg=MUTED, font=("Arial", 9)).pack()

# ======================= ADMIN PANEL (separate window, hidden at start) =======================
admin = tk.Toplevel(root)
admin.title(APP_NAME + " - Admin panel")
admin.geometry("960x460")
admin.configure(bg=BG)
admin.withdraw()                                            # start hidden
admin.protocol("WM_DELETE_WINDOW", close_admin)             # the X button hides it, not destroys it

tk.Label(admin, text="Admin panel", font=("Arial", 16, "bold"), bg=BG, fg="white").pack(pady=(12, 4))

bottom = tk.Frame(admin, bg=BG)
bottom.pack(fill="both", expand=True, padx=10, pady=8)
bottom.columnconfigure(0, weight=1)
bottom.columnconfigure(1, weight=1)
bottom.rowconfigure(0, weight=1)


def make_panel(title, column):
    # a labelled panel holding a read-only text box with a scrollbar
    frame = tk.LabelFrame(bottom, text=title, bg=BG, fg="white", font=("Arial", 11, "bold"))
    frame.grid(row=0, column=column, sticky="nsew", padx=5)
    box = tk.Text(frame, width=40, height=14, font=("Courier", 9), bg=FIELD, fg=TEXT,
                  wrap="word", state="disabled", relief="flat")
    scroll = tk.Scrollbar(frame, command=box.yview)
    box.config(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    box.pack(side="left", fill="both", expand=True)
    return box


db_box = make_panel("Database (salt + hash only)", 0)
log_box = make_panel("Security log", 1)

# colours for the log lines
log_box.tag_config("alert", foreground=RED, font=("Courier", 9, "bold"))
log_box.tag_config("failed", foreground=ACCENT)
log_box.tag_config("success", foreground=GREEN)
log_box.tag_config("normal", foreground=TEXT)

refresh_db()
log_event("System started.")
root.mainloop()   # start the event loop, always the last line
