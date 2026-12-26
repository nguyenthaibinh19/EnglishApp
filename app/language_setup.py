"""Lần đầu mở app: chọn tiếng của bạn, tiếng muốn học, rồi tải đúng từ điển đó."""

import tkinter as tk
from tkinter import ttk

import brand
import config
import dictionary
import languages
import street_scene
import ui_common
import ui_foundation


def run(root: tk.Tk) -> bool:
    """Hỏi ngôn ngữ và tải từ điển. Trả về True khi đã lưu lựa chọn."""
    ui_common.reset_window(root)
    identity = config.environment_identity()
    root.title(ui_foundation.window_title(identity))
    brand.set_window_icon(root)
    ui_common.apply_theme(root)
    guard = ui_common.ScreenGuard(
        root, on_close_attempt=lambda: None, on_unlocked_close=root.quit
    )

    done = {"ok": False}
    chosen = []

    ctk = ui_foundation.init_ctk()
    ui_foundation.paint_root(root)
    backdrop = ctk.CTkFrame(root, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
    backdrop.pack(fill=tk.BOTH, expand=True)
    # The emergency button sits on this bar, clear of the street.
    ctk.CTkFrame(
        backdrop, fg_color=ui_foundation.COLOR_CARD, corner_radius=0, height=64
    ).pack(side=tk.BOTTOM, fill=tk.X)
    street_scene.pack_street(backdrop, content=640, low=1, high=336)
    page = ctk.CTkFrame(backdrop, fg_color="transparent", corner_radius=0)
    page.place(relx=0.5, rely=0.38, anchor="center")

    native = {"code": ""}  # chosen in the first step, saved in the last one

    def ui(vi: str, en: str) -> str:
        # Nothing is saved yet, so follow the first step and not the stored choice.
        return en if native["code"] == "en" else vi

    def name(code: str) -> str:
        lang = languages.resolve_language(code)
        return ui(lang.label, lang.name_en)

    texts = []

    def text(widget, vi: str, en: str):
        texts.append((widget, vi, en))
        widget.configure(text=ui(vi, en))
        return widget

    # The fox sits on the edge of the card, as on the website.
    top = ctk.CTkFrame(page, fg_color="transparent", corner_radius=0)
    top.pack(fill=tk.X)
    ui_foundation.ctk_brand_mark(top).pack(side=tk.LEFT, anchor="s", pady=(0, 14))
    fox = brand.pixel_label(top, "fox.png", scale=4, bg=ui_foundation.COLOR_BG)
    if fox is not None:
        fox.pack(side=tk.RIGHT, anchor="s", padx=(0, 28))

    outer = ui_foundation.ctk_card(page, corner_radius=18)
    outer.pack()
    card = ctk.CTkFrame(outer, fg_color="transparent", corner_radius=0)
    card.pack(padx=32, pady=28)
    badge = ui_foundation.environment_badge(identity)
    if badge:
        ui_foundation.ctk_badge(card, badge).pack(anchor="w", pady=(0, 8))

    # Step 1 is in both languages, because we do not know which one to use yet.
    first = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
    first.pack(fill=tk.X)
    ui_foundation.ctk_label(
        first, "Bạn dùng tiếng nào?", size=26, weight="bold", wraplength=520
    ).pack(anchor="w")
    ui_foundation.ctk_label(
        first, "What is your language?", size=18, weight="bold", wraplength=520
    ).pack(anchor="w", pady=(2, 0))
    ui_foundation.ctk_label(
        first,
        "App sẽ dùng tiếng này cho các nút và lời dịch. Bạn đổi lại lúc nào cũng được.\n"
        "Buttons and translations use this language. You can change it at any time.",
        size=13,
        muted=True,
        wraplength=520,
        justify="left",
    ).pack(anchor="w", pady=(8, 20))
    native_buttons = {}
    for code, label in (("vi", "Tiếng Việt"), ("en", "English")):
        native_buttons[code] = ui_foundation.ctk_secondary_button(
            first, label, lambda code=code: choose_native(code), height=52, font_size=16
        )
        native_buttons[code].pack(fill=tk.X, pady=(0, 10))

    # Step 2
    second = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
    text(
        ui_foundation.ctk_label(second, "", size=26, weight="bold"),
        "Bạn muốn học tiếng nào?",
        "Which language do you want to study?",
    ).pack(anchor="w")
    text(
        ui_foundation.ctk_label(second, "", size=14, muted=True, wraplength=520),
        "Chọn một hoặc nhiều tiếng. App sẽ tải từ điển để bạn tra và học ngay trên máy."
        if dictionary.ONLINE_LOOKUP_APPROVED
        else "Chọn một hoặc nhiều tiếng. App chưa có sẵn từ điển tiếng Việt, "
        "nên khi lưu từ mới bạn hãy tự gõ nghĩa.",
        "Pick one or more. The app downloads a dictionary so you can study on this PC.",
    ).pack(anchor="w", pady=(4, 20))
    text(
        ui_foundation.ctk_label(second, "", size=12, weight="bold"),
        "Thêm tiếng muốn học",
        "Add a language to study",
    ).pack(anchor="w", pady=(0, 4))
    add_var = tk.StringVar()
    add_box = ttk.Combobox(second, textvariable=add_var, state="readonly", width=48)
    add_box.pack(anchor="w", fill=tk.X, pady=(0, 14), ipady=4)
    guard.track_combobox(add_box)

    chosen_frame = ctk.CTkFrame(second, fg_color="transparent", corner_radius=0)
    chosen_frame.pack(anchor="w", fill=tk.X)

    status = ui_foundation.ctk_label(second, "", size=13, muted=True, wraplength=520)
    status.pack(anchor="w", pady=(4, 6))
    # Shown only while a dictionary is downloading.
    bar = ctk.CTkProgressBar(
        second,
        height=8,
        progress_color=ui_foundation.COLOR_PRIMARY,
        fg_color=ui_foundation.COLOR_SOFT,
    )
    bar.set(0)

    def open_codes() -> list:
        return [code for code in languages.codes() if code not in chosen]

    def refresh_add_box():
        labels = [name(code) for code in open_codes()]
        add_box.configure(
            values=labels or [ui("(đã chọn hết)", "(all selected)")]
        )
        add_var.set("")

    def redraw_chosen():
        for child in chosen_frame.winfo_children():
            child.destroy()
        if not chosen:
            ui_foundation.ctk_label(
                chosen_frame,
                ui("Bạn chưa chọn tiếng nào.", "Nothing selected yet."),
                size=13,
                muted=True,
            ).pack(anchor="w")
            return
        for code in chosen:
            row = ctk.CTkFrame(
                chosen_frame, fg_color=ui_foundation.COLOR_SOFT, corner_radius=10
            )
            row.pack(anchor="w", fill=tk.X, pady=3)
            ui_foundation.ctk_label(
                row, name(code), size=14, weight="bold"
            ).pack(side=tk.LEFT, padx=14, pady=8)

            def remove(code=code):
                if code in chosen:
                    chosen.remove(code)
                redraw_chosen()
                refresh_add_box()

            ui_foundation.ctk_text_button(row, ui("Bỏ", "Remove"), remove).pack(
                side=tk.RIGHT, padx=6
            )

    def on_add(_event=None):
        label = add_var.get()
        code = next((code for code in open_codes() if name(code) == label), None)
        if code and code not in chosen:
            chosen.append(code)
            redraw_chosen()
            refresh_add_box()

    add_box.bind("<<ComboboxSelected>>", on_add)

    def choose_native(code: str):
        native["code"] = code
        for widget, vi, en in texts:
            widget.configure(text=ui(vi, en))
        status.configure(text="")
        refresh_add_box()
        redraw_chosen()
        first.pack_forget()
        second.pack(fill=tk.X)
        add_box.focus_set()

    def back():
        if busy["value"]:
            return
        second.pack_forget()
        first.pack(fill=tk.X)
        native_buttons[native["code"]].focus_set()

    busy = {"value": False}

    def finish_ok():
        config.save_language_choices(native["code"], chosen)
        done["ok"] = True
        root.quit()

    def on_downloaded(_value):
        busy["value"] = False
        status.configure(text=ui("Đã tải xong từ điển.", "Dictionary downloaded."))
        bar.set(1)
        finish_ok()

    def on_failed(error):
        busy["value"] = False
        status.configure(text=str(error))
        bar.pack_forget()
        ui_foundation.set_widget_enabled(start_button, True)

    def start():
        if busy["value"]:
            return
        if not chosen:
            status.configure(
                text=ui(
                    "Hãy chọn ít nhất một tiếng để học.",
                    "Pick at least one language to study.",
                )
            )
            return
        pairs = [(code, native["code"]) for code in chosen if code != native["code"]]
        missing = [pair for pair in pairs if not dictionary.is_ready(*pair)]
        if not missing:
            finish_ok()
            return
        busy["value"] = True
        ui_foundation.set_widget_enabled(start_button, False)
        status.configure(text=ui("Đang tải từ điển…", "Downloading the dictionary…"))
        bar.set(0)
        bar.pack(fill=tk.X, before=start_button)

        def work():
            count = len(missing)
            for index, (source, target) in enumerate(missing):
                label = name(source)

                def report(fraction, index=index, label=label):
                    overall = (index + fraction) / count
                    root.after(
                        0, lambda label=label, overall=overall: _show_progress(label, overall)
                    )

                dictionary.install(source, target, report)

        def _show_progress(label, overall):
            status.configure(
                text=ui(f"Đang tải từ điển {label}…", f"Downloading {label}…")
            )
            bar.set(overall)

        ui_common.run_async(root, work, on_downloaded, on_failed)

    start_button = text(
        ui_foundation.ctk_primary_button(second, "", start, height=46, font_size=15),
        "Bắt đầu",
        "Start",
    )
    start_button.pack(fill=tk.X, pady=(12, 0))
    text(
        ui_foundation.ctk_text_button(second, "", back),
        "Đổi tiếng của bạn",
        "Change your language",
    ).pack(pady=(10, 0))

    def emergency():
        if guard.confirm_emergency_exit():
            done["ok"] = False
            root.quit()

    if guard.locks_the_user():
        emergency_button = text(
            ui_foundation.ctk_danger_button(
                backdrop, "", emergency, height=34, font_size=12
            ),
            "Thoát khẩn cấp",
            "Emergency exit",
        )
        emergency_button.configure(
            text="Thoát khẩn cấp / Emergency exit", bg_color=ui_foundation.COLOR_CARD
        )
        emergency_button.place(relx=1.0, rely=1.0, x=-24, y=-15, anchor="se")

    if config.native_chosen():
        # Already asked on the sign-in window. "Change your language" goes back.
        choose_native(config.native_code())

    root.mainloop()
    backdrop.destroy()
    root.unbind("<FocusOut>")
    root.unbind("<Alt-F4>")
    return done["ok"]
