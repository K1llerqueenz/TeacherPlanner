from __future__ import annotations

import tkinter as tk
from tkinter import messagebox
import re
import webbrowser

from planner_app.Ui.base_app import BaseApp
from planner_app import auth_api
from planner_app.auth_api import register_user
from planner_app.storage import (
    DATA_DIR,
    get_current_user,
    get_session_token,
    has_users,
    check_offline_login,
    remember_offline_login,
    still_signed_in_from_older_version,
    save_data,
    set_current_user,
    logout_current_user,
    prepare_new_account_local_state,
    user_changed_on_this_device,
)
from planner_app.sync import has_unsynced_changes, is_blank_planner, write_backup


MIN_PASSWORD_LENGTH = 8
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginMixin(BaseApp):
    def _clear_login_window(self) -> None:
        for child in self.winfo_children():
            child.destroy()

    def _make_auth_card(self, parent: tk.Widget, width: int = 520, height: int = 520) -> tk.Frame:
        shadow = tk.Frame(parent, bg="#dccfd4")
        shadow.place(relx=0.5, rely=0.5, anchor="center", width=width + 10, height=height + 10)

        card = tk.Frame(parent, bg=self.theme["panel"], bd=0, highlightthickness=0)
        card.place(relx=0.5, rely=0.5, anchor="center", width=width, height=height)
        return card

    def _auth_label(self, parent: tk.Widget, text: str, size: int = 10, bold: bool = False) -> tk.Label:
        return tk.Label(
            parent,
            text=text,
            bg=self.theme["panel"],
            fg=self.theme["text"],
            font=self._font(size, "bold" if bold else "normal", "popup_text"),
            anchor="w",
            justify="left",
        )

    def _auth_entry(self, parent: tk.Widget, show: str = "") -> tk.Entry:
        return tk.Entry(
            parent,
            font=self._font(11, "normal", "popup_text"),
            bg="white",
            fg=self.theme["text"],
            insertbackground=self.theme["text"],
            relief="solid",
            bd=1,
            show=show,
        )

    def _open_terms_page(self) -> None:
        webbrowser.open("https://ventro.it.com/terms")

    def _toggle_create_button(self, agreed_var: tk.BooleanVar, button: tk.Button) -> None:
        button.config(state="normal" if agreed_var.get() else "disabled")

    def show_login_screen(self) -> None:
        self._clear_login_window()
        self.configure(bg=self.theme["bg"], fg_color=self.theme["bg"])

        outer = tk.Frame(self, bg=self.theme["bg"])
        outer.pack(fill="both", expand=True)

        card = self._make_auth_card(outer, width=540, height=430)

        wrap = tk.Frame(card, bg=self.theme["panel"], padx=36, pady=32)
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text="Teacher Planner",
            bg=self.theme["panel"],
            fg=self.theme["accent"],
            font=self._font(24, "bold", "term_title"),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        tk.Label(
            wrap,
            text="Sign in with your username or email.",
            bg=self.theme["panel"],
            fg=self.theme["text"],
            font=self._font(11, "normal", "popup_text"),
            anchor="w",
        ).pack(fill="x", pady=(0, 24))

        self._auth_label(wrap, "Username or email", bold=True).pack(fill="x", pady=(0, 6))
        login_entry = self._auth_entry(wrap)
        login_entry.pack(fill="x", ipady=8, pady=(0, 14))

        self._auth_label(wrap, "Password", bold=True).pack(fill="x", pady=(0, 6))
        password_entry = self._auth_entry(wrap, show="*")
        password_entry.pack(fill="x", ipady=8, pady=(0, 18))

        button_row = tk.Frame(wrap, bg=self.theme["panel"])
        button_row.pack(fill="x", pady=(6, 0))

        def do_login() -> None:
            login_value = login_entry.get().strip()
            password = password_entry.get()

            if not login_value or not password:
                messagebox.showerror("Missing details", "Please enter your username/email and password.")
                return

            result = auth_api.login(login_value, password)
            if not result.ok:
                if result.unreachable and self._sign_in_offline(login_value, password):
                    return
                if result.unreachable:
                    messagebox.showerror(
                        "Can't reach the server",
                        "Teacher Planner couldn't reach the server, and offline sign-in only works "
                        "for the account that last signed in on this computer.\n\n"
                        "Check your username/email and password, or try again when you're online.",
                    )
                    return
                messagebox.showerror("Login failed", result.error)
                return

            user = result.body["user"]
            token = result.body.get("token")

            if user_changed_on_this_device(self.data, user):
                # The other account's planner lives on the server. Keep a
                # local copy as well in case it had changes not yet uploaded.
                if not is_blank_planner(self.data):
                    backup = write_backup(DATA_DIR, self.data, "previous-account")
                    if backup is not None and has_unsynced_changes(self.data):
                        messagebox.showinfo(
                            "Different account",
                            "A different account was used on this computer before, and some of its "
                            "changes hadn't been uploaded yet.\n\n"
                            f"They have been saved here:\n{backup}",
                        )
                prepare_new_account_local_state(self.data)

            set_current_user(self.data, user, auto_login=True, token=token)
            remember_offline_login(self.data, user, password)
            save_data(self.data)
            self.after_sign_in()

        tk.Button(
            button_row,
            text="Sign in",
            command=do_login,
            bg=self.theme["accent"],
            fg="white",
            relief="flat",
            font=self._font(10, "bold", "popup_text"),
            padx=14,
            pady=10,
            cursor="hand2",
        ).pack(side="right")

        tk.Button(
            button_row,
            text="Create account",
            command=self.show_create_account_screen,
            bg=self.theme["outline"],
            fg=self.theme["text"],
            relief="flat",
            font=self._font(10, "bold", "popup_text"),
            padx=14,
            pady=10,
            cursor="hand2",
        ).pack(side="right", padx=(0, 8))

        login_entry.focus_set()
        self.unbind("<Return>")
        self.bind("<Return>", lambda e: do_login())

    def show_create_account_screen(self) -> None:
        self._clear_login_window()
        self.configure(bg=self.theme["bg"], fg_color=self.theme["bg"])

        outer = tk.Frame(self, bg=self.theme["bg"])
        outer.pack(fill="both", expand=True)

        card = self._make_auth_card(outer, width=560, height=610)

        wrap = tk.Frame(card, bg=self.theme["panel"], padx=36, pady=32)
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text="Create account",
            bg=self.theme["panel"],
            fg=self.theme["accent"],
            font=self._font(24, "bold", "term_title"),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        tk.Label(
            wrap,
            text="Create your Teacher Planner account.",
            bg=self.theme["panel"],
            fg=self.theme["text"],
            font=self._font(11, "normal", "popup_text"),
            anchor="w",
        ).pack(fill="x", pady=(0, 22))

        self._auth_label(wrap, "Username", bold=True).pack(fill="x", pady=(0, 6))
        username_entry = self._auth_entry(wrap)
        username_entry.pack(fill="x", ipady=8, pady=(0, 12))

        self._auth_label(wrap, "Email", bold=True).pack(fill="x", pady=(0, 6))
        email_entry = self._auth_entry(wrap)
        email_entry.pack(fill="x", ipady=8, pady=(0, 12))

        self._auth_label(wrap, "Password", bold=True).pack(fill="x", pady=(0, 6))
        password_entry = self._auth_entry(wrap, show="*")
        password_entry.pack(fill="x", ipady=8, pady=(0, 12))

        self._auth_label(wrap, "Confirm password", bold=True).pack(fill="x", pady=(0, 6))
        confirm_entry = self._auth_entry(wrap, show="*")
        confirm_entry.pack(fill="x", ipady=8, pady=(0, 16))

        agreed_var = tk.BooleanVar(value=False)

        terms_row = tk.Frame(wrap, bg=self.theme["panel"])
        terms_row.pack(fill="x", pady=(0, 10))

        terms_check = tk.Checkbutton(
            terms_row,
            text="I agree to the Terms and Conditions",
            variable=agreed_var,
            bg=self.theme["panel"],
            fg=self.theme["text"],
            activebackground=self.theme["panel"],
            activeforeground=self.theme["text"],
            selectcolor="white",
            font=self._font(10, "normal", "popup_text"),
            anchor="w",
        )
        terms_check.pack(side="left")

        tk.Button(
            wrap,
            text="View Terms and Conditions",
            command=self._open_terms_page,
            bg=self.theme["panel"],
            fg=self.theme["accent"],
            relief="flat",
            bd=0,
            cursor="hand2",
            font=self._font(10, "normal", "popup_text"),
            anchor="w",
        ).pack(anchor="w", pady=(0, 18))

        button_row = tk.Frame(wrap, bg=self.theme["panel"])
        button_row.pack(fill="x", pady=(6, 0))

        def do_create() -> None:
            username = username_entry.get().strip()
            email = email_entry.get().strip()
            password = password_entry.get()
            confirm_password = confirm_entry.get()

            if not username or not email or not password or not confirm_password:
                messagebox.showerror("Missing details", "Please complete all fields.")
                return

            if password != confirm_password:
                messagebox.showerror("Password mismatch", "Your passwords do not match.")
                return

            if len(password) < MIN_PASSWORD_LENGTH:
                messagebox.showerror(
                    "Password too short",
                    f"Please use at least {MIN_PASSWORD_LENGTH} characters.",
                )
                return

            if not EMAIL_RE.match(email):
                messagebox.showerror("Check your email", "Please enter a valid email address.")
                return

            if not agreed_var.get():
                messagebox.showerror(
                    "Terms required",
                    "You must agree to the Terms and Conditions before creating an account."
                )
                return

            success, message, user, token = register_user(username, email, password)
            if not success or user is None:
                messagebox.showerror("Could not create account", message)
                return

            set_current_user(self.data, user, auto_login=True, token=token)
            prepare_new_account_local_state(self.data)
            remember_offline_login(self.data, user, password)
            save_data(self.data)

            messagebox.showinfo("Account created", "Your account has been created.")
            self.show_first_run_setup()
            if token:
                self._schedule_sync()

        if has_users(self.data):
            tk.Button(
                button_row,
                text="Back to sign in",
                command=self.show_login_screen,
                bg=self.theme["outline"],
                fg=self.theme["text"],
                relief="flat",
                font=self._font(10, "bold", "popup_text"),
                padx=14,
                pady=10,
                cursor="hand2",
            ).pack(side="left")

        create_button = tk.Button(
            button_row,
            text="Create account",
            command=do_create,
            bg=self.theme["accent"],
            fg="white",
            relief="flat",
            font=self._font(10, "bold", "popup_text"),
            padx=14,
            pady=10,
            cursor="hand2",
            state="disabled",
        )
        create_button.pack(side="right")

        terms_check.config(command=lambda: self._toggle_create_button(agreed_var, create_button))

        username_entry.focus_set()
        self.unbind("<Return>")
        self.bind("<Return>", lambda e: do_create())
    def logout_user(self) -> None:
        current_user = get_current_user(self.data)
        if current_user is None:
            self.show_login_screen()
            return

        if not messagebox.askyesno("Log out", "Do you want to log out of Teacher Planner?"):
            return

        if not self.push_now_blocking(timeout=10):
            if not messagebox.askyesno(
                "Changes not uploaded",
                "Some planner changes haven't been uploaded to your account yet.\n\n"
                "They'll stay on this computer and upload next time you sign in here. "
                "Log out anyway?",
            ):
                return

        self.end_server_session()
        logout_current_user(self.data)
        save_data(self.data)
        self.show_login_screen()

    def _sign_in_offline(self, login_value: str, password: str) -> bool:
        """Open the local planner when the server is unreachable. Returns True if signed in."""
        user = check_offline_login(self.data, login_value, password)
        if user is None:
            user = still_signed_in_from_older_version(self.data, login_value)
            if user is None:
                return False
            # Save the password hash so offline sign-in works from now on.
            remember_offline_login(self.data, user, password)

        # Keep any saved server session: syncing picks up again by itself
        # once the server is back.
        set_current_user(self.data, user, auto_login=True)
        save_data(self.data)

        if get_session_token(self.data):
            note = "Your changes are saved on this computer and will upload once the server is back."
        else:
            note = (
                "Your changes are saved on this computer. Sign in again once the server is back "
                "to upload them to your account."
            )
        messagebox.showinfo(
            "Working offline",
            "Teacher Planner couldn't reach the server, so you've been signed in offline.\n\n" + note,
        )
        self.route_signed_in_user()
        if get_session_token(self.data):
            self.check_session_then_sync()
        return True

    def after_sign_in(self) -> None:
        if not get_session_token(self.data):
            # The server didn't hand out a session (older server version).
            self.route_signed_in_user()
            return

        self._show_syncing_screen()

        def done() -> None:
            self.route_signed_in_user()
            self._schedule_sync()

        self.sync_now(initial=True, on_complete=done)

    def _show_syncing_screen(self) -> None:
        self._clear_login_window()
        self.unbind("<Return>")
        self.configure(bg=self.theme["bg"], fg_color=self.theme["bg"])
        outer = tk.Frame(self, bg=self.theme["bg"])
        outer.pack(fill="both", expand=True)
        tk.Label(
            outer,
            text="Loading your planner…",
            bg=self.theme["bg"],
            fg=self.theme["text"],
            font=self._font(14, "normal", "popup_text"),
        ).place(relx=0.5, rely=0.5, anchor="center")