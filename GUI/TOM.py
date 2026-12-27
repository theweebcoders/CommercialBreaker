import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from ComBreak import CommercialBreakerLogic
from API import LogicController
from API.utils.FlagManager import FlagManager
from API.utils.ProcessManager import terminate_descendant_processes
from GUI.theme import apply_theme
import config
import threading
import sys
import os
import json
from datetime import datetime


def _background_location():
    return "Dock" if sys.platform == "darwin" else "taskbar"


class Page1(ttk.Frame):
    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        self.logic = logic

        self.placeholder_map = {
            "dizquetv": "eg. http://localhost:17685",
            "tunarr": "eg. http://localhost:8000",
        }
        self.cached_urls = {}
        self._current_platform = None

        title = ttk.Label(self, text="Choose Your Platform", font=("Helvetica", 24))
        title.pack(pady=(20, 10))
        controller.add_panic_button_to_label(title)

        subtitle = ttk.Label(
            self,
            text="Select how you'll run Commercial Breaker. We'll ask for Plex details next unless you're using ComBreakDirect.",
            wraplength=520,
            justify="center",
        )
        subtitle.pack(pady=(0, 20), padx=20)

        self.platform_var = tk.StringVar()

        platform_frame = ttk.Frame(self)
        platform_frame.pack(pady=10)

        ttk.Radiobutton(
            platform_frame,
            text="DizqueTV",
            variable=self.platform_var,
            value="dizquetv",
            command=self.on_platform_change,
        ).pack(side="left", padx=10)
        ttk.Radiobutton(
            platform_frame,
            text="Tunarr",
            variable=self.platform_var,
            value="tunarr",
            command=self.on_platform_change,
        ).pack(side="left", padx=10)
        ttk.Radiobutton(
            platform_frame,
            text="ComBreakDirect",
            variable=self.platform_var,
            value="combreakdirect",
            command=self.on_platform_change,
        ).pack(side="left", padx=10)

        # Bump chain mode: loop (bumps repeat, no broken connections) or open
        # (each bump once, fewest broken connections). Default follows platform.
        self.chain_mode_var = tk.StringVar()
        chain_frame = ttk.LabelFrame(self, text="Bump chain")
        chain_frame.pack(pady=6, padx=20, fill="x")
        ttk.Radiobutton(
            chain_frame,
            text="Loop \u2014 bumps repeat, every announcement leads into the next",
            variable=self.chain_mode_var,
            value="loop",
        ).pack(anchor="w", padx=10, pady=2)
        ttk.Radiobutton(
            chain_frame,
            text="Open \u2014 each bump once, as few broken connections as possible",
            variable=self.chain_mode_var,
            value="open",
        ).pack(anchor="w", padx=10, pady=2)

        # ComBreakDirect controls (shown only when ComBreakDirect selected and not in Docker)
        self.cbd_controls_frame = ttk.Frame(self)

        self.cbd_start_button = ttk.Button(
            self.cbd_controls_frame,
            text="Start ComBreakDirect Server",
            command=self.start_combreakdirect
        )
        self.cbd_start_button.pack(pady=5)

        self.cbd_background_var = tk.BooleanVar(value=True)  # Default to True
        self.cbd_background_checkbox = ttk.Checkbutton(
            self.cbd_controls_frame,
            text=f"Run in background (minimize to {_background_location()})",
            variable=self.cbd_background_var
        )
        self.cbd_background_checkbox.pack(pady=5)

        # Info label that changes based on platform
        self.cbd_info_label = ttk.Label(
            self.cbd_controls_frame,
            text="",
            wraplength=500,
            justify="center",
            foreground="gray"
        )
        self.cbd_info_label.pack(pady=5)

        self.cbd_server_running = False  # Track server state

        self.url_label = ttk.Label(self, text="Platform URL:")
        self.platform_url_entry = ttk.Entry(self)

        button_frame = ttk.Frame(self)
        button_frame.pack(side="bottom", anchor="se", fill="x", pady=10)

        toggle_button = ttk.Button(button_frame, text="Toggle Dark Mode", command=self.controller.toggle_theme)
        toggle_button.pack(side="left", padx=5)

        adv_button = ttk.Button(button_frame, text="Advanced", command=self.open_advanced_settings)
        adv_button.pack(side="left", padx=5)

        continue_button = ttk.Button(button_frame, text="Continue", command=self.on_continue)
        continue_button.pack(side="right", padx=5)

        self.refresh_platform_fields()

    def _cache_current_url(self):
        if self._current_platform in self.placeholder_map and self.platform_url_entry.winfo_manager():
            value = self.platform_url_entry.get().strip()
            if value and value != self.placeholder_map[self._current_platform]:
                self.cached_urls[self._current_platform] = value

    def _set_entry_value(self, value: str):
        self.platform_url_entry.config(state='normal')
        self.platform_url_entry.delete(0, tk.END)
        self.platform_url_entry.insert(0, value)

    def on_platform_change(self):
        platform = self.platform_var.get()
        previous = getattr(self, "_chain_mode_platform", None)
        if platform and platform != previous:
            # Platform switched: only re-default if the mode still matched the
            # old platform's default (i.e. the user never chose explicitly).
            if not previous or self.chain_mode_var.get() == self.logic.default_bump_chain_mode(previous):
                self.chain_mode_var.set(self.logic.default_bump_chain_mode(platform))
            self._chain_mode_platform = platform
        self._cache_current_url()

        platform = self.platform_var.get() or "dizquetv"
        saved_platform = self.logic._get_data("platform_type")
        saved_url = self.logic._get_data("platform_url") if saved_platform == platform else None

        if platform == "combreakdirect":
            # Hide URL entry for ComBreakDirect
            if self.url_label.winfo_manager():
                self.url_label.pack_forget()
            if self.platform_url_entry.winfo_manager():
                self.platform_url_entry.pack_forget()

            # Show ComBreakDirect controls only if NOT in Docker
            if not FlagManager.docker and not self.cbd_controls_frame.winfo_manager():
                self.cbd_controls_frame.pack(pady=15)
                location = _background_location()
                info_text = (
                    "ComBreakDirect needs to stay running to stream your channel. "
                    f"Background mode minimizes TOM to the {location} instead of stopping it."
                )
                self.cbd_info_label.config(text=info_text)
                self.cbd_background_checkbox.config(
                    text=f"Run in background (minimize to {location})"
                )
        else:
            # Hide ComBreakDirect controls
            if self.cbd_controls_frame.winfo_manager():
                self.cbd_controls_frame.pack_forget()

            # Show URL entry for other platforms
            if not self.url_label.winfo_manager():
                self.url_label.pack(pady=(10, 3))
            if not self.platform_url_entry.winfo_manager():
                self.platform_url_entry.pack(pady=(0, 10), padx=40, fill="x")

            cached = self.cached_urls.get(platform)
            value = cached or saved_url or self.placeholder_map.get(platform, "")
            self._set_entry_value(value)

        self._current_platform = platform

    def start_combreakdirect(self):
        """Start the ComBreakDirect server"""
        if self.cbd_server_running:
            messagebox.showinfo("ComBreakDirect", "ComBreakDirect server is already running!")
            return

        try:
            self.logic.start_combreakdirect_server()
            self.cbd_server_running = True
            self.cbd_start_button.config(text="✓ Server Running", state="disabled")

            base_url = getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083')

            if self.cbd_background_var.get():
                message = (
                    f"ComBreakDirect server is now running at {base_url}\n\n"
                    f"Closing TOM will minimize it to the {_background_location()} so the "
                    "server keeps running. Restore TOM there when you need it again."
                )
            else:
                message = f"ComBreakDirect server is now running at {base_url}"

            messagebox.showinfo("ComBreakDirect Started", message)
        except Exception as e:
            messagebox.showerror("Error Starting ComBreakDirect", f"Failed to start server: {str(e)}")

    def refresh_platform_fields(self):
        saved_platform = self.logic._get_data("platform_type") or self.platform_var.get() or "dizquetv"
        saved_url = self.logic._get_data("platform_url")

        self.platform_var.set(saved_platform)
        if saved_platform in self.placeholder_map and saved_url:
            self.cached_urls[saved_platform] = saved_url

        saved_mode = self.logic._get_data("bump_chain_mode")
        if saved_mode not in ("open", "loop"):
            saved_mode = self.logic.default_bump_chain_mode(saved_platform)
        self.chain_mode_var.set(saved_mode)
        self._chain_mode_platform = saved_platform

        self.on_platform_change()

    def on_continue(self):
        platform = self.platform_var.get()
        if not platform:
            messagebox.showerror("Platform Selection", "Please choose a platform to continue.")
            return

        platform_url = None
        if platform in self.placeholder_map:
            if not self.platform_url_entry.winfo_manager():
                self.on_platform_change()
            value = self.platform_url_entry.get().strip()
            if not value or value == self.placeholder_map[platform]:
                messagebox.showerror("Platform URL", "Please enter the URL for your selected platform.")
                return
            platform_url = value
        else:
            platform_url = getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083')

        self.cached_urls[platform] = platform_url
        platform_changed = self.logic._get_data("platform_type") != platform
        self.logic._set_data("platform_type", platform)
        self.logic._set_data("platform_url", platform_url)
        self.logic.set_bump_chain_mode(self.chain_mode_var.get(), platform, platform_changed)
        FlagManager.evaluate_platform_compatibility(platform, platform_url)

        self._current_platform = platform

        if platform == "combreakdirect":
            self.controller.show_frame("Page3")
        else:
            self.controller.show_frame("PlexDetailsPage")

    def open_advanced_settings(self):
        dialog = tk.Toplevel(self)
        dialog.title("Advanced Settings")
        dialog.transient(self)
        dialog.grab_set()

        ttk.Label(dialog, text="Network (e.g., 'Toonami', 'Cartoon Network'):").pack(pady=6)
        network_var = tk.StringVar(value=config.network)
        network_entry = ttk.Entry(dialog, textvariable=network_var, width=40)
        network_entry.pack(pady=6)

        status_lbl = ttk.Label(dialog, text="")
        status_lbl.pack(pady=4)

        def do_validate():
            name = network_var.get().strip()
            ok = self.logic.validate_network(name)
            if ok:
                messagebox.showinfo("Validation", f"'{name}' looks valid.")
            else:
                messagebox.showerror("Validation", f"'{name}' did not validate. See status/error bar for details.")

        def do_apply():
            name = network_var.get().strip()
            if not name:
                messagebox.showerror("Apply", "Network name cannot be empty.")
                return
            if self.logic.apply_network(name):
                messagebox.showinfo("Restarting", "Network updated. Restarting now...")
                dialog.destroy()
                try:
                    os.execv(sys.executable, [sys.executable] + sys.argv)
                except Exception as e:
                    messagebox.showerror("Restart Failed", f"Please restart manually. Error: {e}")
            else:
                messagebox.showerror("Apply", "Failed to update network. See status/error bar for details.")

        def do_reset():
            if self.logic.apply_network("Toonami"):
                messagebox.showinfo("Restarting", "Network reset to 'Toonami'. Restarting now...")
                dialog.destroy()
                try:
                    os.execv(sys.executable, [sys.executable] + sys.argv)
                except Exception as e:
                    messagebox.showerror("Restart Failed", f"Please restart manually. Error: {e}")
            else:
                messagebox.showerror("Reset", "Failed to reset network.")

        btns = ttk.Frame(dialog)
        btns.pack(pady=8)
        ttk.Button(btns, text="Validate", command=do_validate).pack(side="left", padx=4)
        ttk.Button(btns, text="Apply & Restart", command=do_apply).pack(side="left", padx=4)
        ttk.Button(btns, text="Reset to Default", command=do_reset).pack(side="left", padx=4)

class PlexDetailsPage(ttk.Frame):
    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        self.logic = logic
        self.libraries_selected = 0

        self.logic.subscribe_to_updates('status_updates', self.update_status_label_handler)
        self.logic.subscribe_to_updates('plex_servers', self.handle_plex_servers_update)
        self.logic.subscribe_to_updates('plex_libraries', self.handle_plex_libraries_update)
        self.logic.subscribe_to_updates('plex_auth_url', self.handle_plex_auth_url_update)
        self.logic.subscribe_to_updates('new_server_choices', self.handle_new_server_choices_update)
        self.logic.subscribe_to_updates('new_library_choices', self.handle_new_library_choices_update)

        label = ttk.Label(self, text="Login with Plex", font=("Helvetica", 24))
        label.pack(pady=10, padx=10)
        controller.add_panic_button_to_label(label)

        self.platform_summary = ttk.Label(self, text="", wraplength=520, justify="center")
        self.platform_summary.pack(pady=(0, 15), padx=20)

        login_with_plex_button = ttk.Button(self, text="Login with Plex",
                                            command=self.logic.login_to_plex)
        login_with_plex_button.pack(pady=3)

        self.plex_server_name = tk.StringVar()
        self.plex_server_name.set("Select a Plex Server")
        self.plex_server_dropdown = ttk.Combobox(self)
        self.plex_server_dropdown.bind("<<ComboboxSelected>>", lambda event: self.logic.on_server_selected(self.plex_server_dropdown.get()))
        self.plex_server_dropdown.set("Select a Plex Server")
        self.plex_server_dropdown.pack(pady=3)

        self.plex_anime_library_name = tk.StringVar()
        self.plex_anime_library_name.set("Select your Anime Library")
        self.plex_anime_library_dropdown = ttk.Combobox(self, textvariable=self.plex_anime_library_name)
        self.plex_anime_library_dropdown.bind("<<ComboboxSelected>>", self.add_1_to_libraries_selected)
        self.plex_anime_library_dropdown.set("Select your Anime Library")
        self.plex_anime_library_dropdown.pack(pady=3)

        self.plex_library_name = tk.StringVar()
        self.plex_library_name.set(f"Select your {config.network} Library")
        self.plex_library_dropdown = ttk.Combobox(self, textvariable=self.plex_library_name)
        self.plex_library_dropdown['values'] = (f"Select your {config.network} Library")
        self.plex_library_dropdown.bind("<<ComboboxSelected>>", self.add_1_to_libraries_selected)
        self.plex_library_dropdown.set(f"Select your {config.network} Library")
        self.plex_library_dropdown.pack(pady=3)

        self.status_label = tk.Label(self, text="Status: Idle",
                                     foreground='darkgray',
                                     font=('Arial', 16, 'bold'),
                                     relief='flat')
        self.status_label.pack(pady=10, padx=10, fill='x')

        button_frame = ttk.Frame(self)
        button_frame.pack(side="bottom", anchor="se", fill="x")

        back_button = ttk.Button(button_frame, text="Go Back",
                                 command=lambda: controller.show_frame("Page1"))
        back_button.pack(side="left", padx=5, pady=5)

        toggle_button = ttk.Button(button_frame, text="Toggle Dark Mode", command=self.controller.toggle_theme)
        toggle_button.pack(side="left", padx=5, pady=5)

        adv_button = ttk.Button(button_frame, text="Advanced",
                                 command=self.controller.frames["Page1"].open_advanced_settings)
        adv_button.pack(side="left", padx=5, pady=5)

        self.skip_button = ttk.Button(button_frame, text="Skip",
                                        command=lambda: controller.show_frame("Page2"))
        self.skip_button.pack(side="right", padx=5, pady=5)

        self.continue_button = ttk.Button(button_frame, text="Continue",
                                        command=self.on_continue_button_click)

    def update_status_label_handler(self, status):
        self.status_label.config(text=f"Status: {status}")

    def handle_plex_auth_url_update(self, data):
        print(f"PlexDetailsPage: Received auth URL from LogicController - opening browser")
        self.open_auth_url(data)

    def handle_plex_servers_update(self, data):
        print(f"PlexDetailsPage: Received plex_servers update: {data}")
        try:
            server_list = json.loads(data) if isinstance(data, str) else data
            self.plex_server_dropdown['values'] = server_list
            if server_list and len(server_list) > 0 and self.plex_server_dropdown.get() == "Select a Plex Server":
                 pass
        except json.JSONDecodeError as e:
            print(f"Error decoding plex_servers JSON: {e}")
            self.plex_server_dropdown['values'] = []
        except Exception as e:
            print(f"Error updating plex_servers dropdown: {e}")
            self.plex_server_dropdown['values'] = []

    def handle_plex_libraries_update(self, data):
        print(f"PlexDetailsPage: Received plex_libraries update: {data}")
        try:
            library_list = json.loads(data) if isinstance(data, str) else data
            self.plex_anime_library_dropdown['values'] = library_list
            self.plex_library_dropdown['values'] = library_list
        except json.JSONDecodeError as e:
            print(f"Error decoding plex_libraries JSON: {e}")
            self.plex_anime_library_dropdown['values'] = []
            self.plex_library_dropdown['values'] = []
        except Exception as e:
            print(f"Error updating plex_libraries dropdown: {e}")
            self.plex_anime_library_dropdown['values'] = []
            self.plex_library_dropdown['values'] = []

    def handle_new_server_choices_update(self, data):
        print(f"PlexDetailsPage: Received new_server_choices update: {data}")

    def handle_new_library_choices_update(self, data):
        print(f"PlexDetailsPage: Received new_library_choices update: {data}")

    def open_auth_url(self, auth_url):
        self.logic.open_auth_url(auth_url)

    def update_status_label(self, status):
        self.status_label.config(text=f"Status: {status}")

    def show_continue_button(self):
        if self.libraries_selected >= 2:
            self.skip_button.pack_forget()
            self.continue_button.pack(side="right", padx=5, pady=5)

    def add_1_to_libraries_selected(self, event):
        if self.libraries_selected < 2:
            self.libraries_selected += 1
        self.show_continue_button()

    def refresh_platform_fields(self):
        platform = self.logic._get_data("platform_type") or "dizquetv"
        platform_url = self.logic._get_data("platform_url")
        if platform == "combreakdirect":
            summary = "ComBreakDirect - no Plex setup required."
        elif platform_url:
            summary = f"{platform.title()} - {platform_url}"
        else:
            summary = f"{platform.title()} - URL not set yet."
        self.platform_summary.config(text=f"Selected Platform: {summary}")

    def on_continue_button_click(self):
        platform_type = self.logic._get_data("platform_type") or "dizquetv"
        platform_url = self.logic._get_data("platform_url") or ""

        selected_anime_library = self.plex_anime_library_dropdown.get()
        selected_toonami_library = self.plex_library_dropdown.get()

        if self.logic.on_continue_first(selected_anime_library, selected_toonami_library,
                                         platform_url, platform_type):
            self.controller.show_frame("Page3")

    def tkraise(self):
        self.libraries_selected = 0
        if self.continue_button.winfo_manager():
            self.continue_button.pack_forget()
        if not self.skip_button.winfo_manager():
            self.skip_button.pack(side="right", padx=5, pady=5)
        if (
            self.plex_anime_library_dropdown.get() != "Select your Anime Library"
            and self.plex_library_dropdown.get() != f"Select your {config.network} Library"
        ):
            if self.skip_button.winfo_manager():
                self.skip_button.pack_forget()
            self.continue_button.pack(side="right", padx=5, pady=5)
        super().tkraise()


class Page2(ttk.Frame):
    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        self.logic = logic

        self.logic.subscribe_to_updates('status_updates', self.update_status_label_handler)

        label = ttk.Label(self, text="Enter your details:", font=("Helvetica", 24))
        label.pack(pady=10, padx=10)
        controller.add_panic_button_to_label(label)

        self.platform_summary = ttk.Label(self, text="", wraplength=520, justify="center")
        self.platform_summary.pack(pady=(0, 15), padx=20)

        # Add status_label initialization
        self.status_label = tk.Label(self, text="Status: Idle",
                                     foreground='darkgray',
                                     font=('Arial', 16, 'bold'),
                                     relief='flat')
        self.status_label.pack(pady=10, padx=10, fill='x')

        plex_url_label = ttk.Label(self, text="Plex URL:")
        plex_url_label.pack(pady=3)
        self.plex_url_entry = ttk.Entry(self)
        self.plex_url_entry.insert(0, "eg. http://localhost:32400")
        self.plex_url_entry.pack(pady=3)

        plex_token_label = ttk.Label(self, text="Plex Token:")
        plex_token_label.pack(pady=3)
        self.plex_token_entry = ttk.Entry(self)
        self.plex_token_entry.insert(0, "eg. xxxxxxxxxxxxxx")
        self.plex_token_entry.pack(pady=3)

        plex_anime_library_name_label = ttk.Label(self, text="Existing Plex Anime Library Name:")
        plex_anime_library_name_label.pack(pady=3)
        self.plex_anime_library_name_entry = ttk.Entry(self)
        self.plex_anime_library_name_entry.insert(0, "eg. Anime")
        self.plex_anime_library_name_entry.pack(pady=3)

        plex_library_name_label = ttk.Label(self, text=f"{config.network} Plex Library Name:")
        plex_library_name_label.pack(pady=3)
        self.plex_library_name_entry = ttk.Entry(self)
        self.plex_library_name_entry.insert(0, f"eg. {config.network}")
        self.plex_library_name_entry.pack(pady=3)

        button_frame = ttk.Frame(self)
        button_frame.pack(side="bottom", anchor="se", fill="x")

        # Go Back button on the left
        self.go_back_button = ttk.Button(button_frame, text="Go Back",
                                    command=self.controller.go_back)
        self.go_back_button.pack(side="left", padx=5, pady=5)

        self.continue_button = ttk.Button(button_frame, text="Continue",
                                    command=self.on_continue_button_click)
        self.continue_button.pack(side="right", padx=5, pady=5)

    def update_status_label_handler(self, status):
        self.status_label.config(text=f"Status: {status}")

    def on_continue_button_click(self):
        plex_url = self.plex_url_entry.get()
        plex_token = self.plex_token_entry.get()
        selected_anime_library = self.plex_anime_library_name_entry.get()
        selected_toonami_library = self.plex_library_name_entry.get()
        platform_type = self.logic._get_data("platform_type") or "dizquetv"
        platform_url = self.logic._get_data("platform_url") or ""

        if platform_type == 'combreakdirect':
            platform_url = getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083')
        elif not platform_url:
            messagebox.showerror(
                "Platform URL Missing",
                "We couldn't find your platform URL. Head back to the platform page to enter it.",
            )
            return

        self.logic.on_continue_second(
            plex_url,
            plex_token,
            selected_anime_library,
            selected_toonami_library,
            platform_url,
            platform_type,
        )
        self.controller.show_frame("Page3")

    def refresh_platform_fields(self):
        self.status_label.config(text="Status: Idle")
        platform_type = self.logic._get_data("platform_type") or "dizquetv"
        platform_url = self.logic._get_data("platform_url") or ""
        summary = f"Using {platform_type.title()}"
        if platform_type != 'combreakdirect' and platform_url:
            summary = f"Using {platform_type.title()} at {platform_url}"
        elif platform_type == 'combreakdirect':
            summary = "Using ComBreakDirect"
        self.platform_summary.config(text=summary)

        stored_plex_url = self.logic._get_data("plex_url")
        if stored_plex_url:
            self.plex_url_entry.delete(0, tk.END)
            self.plex_url_entry.insert(0, stored_plex_url)

        stored_plex_token = self.logic._get_data("plex_token")
        if stored_plex_token:
            self.plex_token_entry.delete(0, tk.END)
            self.plex_token_entry.insert(0, stored_plex_token)

        stored_anime_library = self.logic._get_data("selected_anime_library")
        if stored_anime_library:
            self.plex_anime_library_name_entry.delete(0, tk.END)
            self.plex_anime_library_name_entry.insert(0, stored_anime_library)

        stored_toonami_library = self.logic._get_data("selected_toonami_library")
        if stored_toonami_library:
            self.plex_library_name_entry.delete(0, tk.END)
            self.plex_library_name_entry.insert(0, stored_toonami_library)


class Page3(ttk.Frame):
    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        self.logic = logic

        self.logic.subscribe_to_updates('status_updates', self.update_status_label_handler)

        label = ttk.Label(self, text="Select your folders:", font=("Helvetica", 24))
        label.pack(pady=10, padx=10)
        controller.add_panic_button_to_label(label)

        # Add status_label initialization
        self.status_label = tk.Label(self, text="Status: Idle",
                                     foreground='darkgray',
                                     font=('Arial', 16, 'bold'),
                                     relief='flat')
        self.status_label.pack(pady=10, padx=10, fill='x')

        self.anime_folder_entry = ttk.Entry(self)
        self.anime_folder_entry.pack(pady=3)
        anime_button = ttk.Button(self, text="Browse Anime Folder",
                                 command=lambda: self.anime_folder_entry.insert(0, filedialog.askdirectory()))
        anime_button.pack(pady=3)

        self.bump_folder_entry = ttk.Entry(self)
        self.bump_folder_entry.pack(pady=3)
        bump_button = ttk.Button(self, text="Browse Bump Folder",
                                command=lambda: self.bump_folder_entry.insert(0, filedialog.askdirectory()))
        bump_button.pack(pady=3)

        self.special_bump_folder_entry = ttk.Entry(self)
        self.special_bump_folder_entry.pack(pady=3)
        special_bump_button = ttk.Button(self, text="Browse Special Bump Folder",
                                        command=lambda: self.special_bump_folder_entry.insert(0, filedialog.askdirectory()))
        special_bump_button.pack(pady=3)

        self.working_folder_entry = ttk.Entry(self)
        self.working_folder_entry.pack(pady=3)
        working_button = ttk.Button(self, text="Browse Working Folder",
                                   command=lambda: self.working_folder_entry.insert(0, filedialog.askdirectory()))
        working_button.pack(pady=3)

        self.commercial_folder_label = ttk.Label(self, text="Commercials Folder:")
        self.commercial_folder_entry = ttk.Entry(self)
        self.commercial_folder_button = ttk.Button(
            self,
            text="Browse Commercials Folder",
            command=lambda: self.commercial_folder_entry.delete(0, tk.END) or self.commercial_folder_entry.insert(0, filedialog.askdirectory()),
        )

        button_frame = ttk.Frame(self)
        button_frame.pack(side="bottom", anchor="se", fill="x")

        # Go Back button on the left
        self.go_back_button = ttk.Button(button_frame, text="Go Back",
                                    command=self.controller.go_back)
        self.go_back_button.pack(side="left", padx=5, pady=5)

        self.continue_button = ttk.Button(button_frame, text="Continue",
                                    command=self.on_continue_button_click)
        self.continue_button.pack(side="right", padx=5, pady=5)

        self.refresh_platform_fields()

    def update_status_label_handler(self, status):
        self.status_label.config(text=f"Status: {status}")

    def on_continue_button_click(self):
        anime_folder = self.anime_folder_entry.get()
        bump_folder = self.bump_folder_entry.get()
        special_bump_folder = self.special_bump_folder_entry.get()
        working_folder = self.working_folder_entry.get()
        commercial_folder = self.commercial_folder_entry.get() if self.commercial_folder_entry.winfo_manager() else None
        self.logic.on_continue_third(anime_folder, bump_folder, special_bump_folder, working_folder, commercial_folder)
        self.controller.show_frame("Page4")

    def refresh_platform_fields(self):
        platform_type = self.logic._get_data("platform_type")

        if platform_type == 'combreakdirect':
            if not self.commercial_folder_label.winfo_manager():
                self.commercial_folder_label.pack(pady=3)
            if not self.commercial_folder_entry.winfo_manager():
                self.commercial_folder_entry.pack(pady=3)
            if not self.commercial_folder_button.winfo_manager():
                self.commercial_folder_button.pack(pady=3)
            stored = self.logic._get_data("commercial_folder")
            if stored:
                self.commercial_folder_entry.delete(0, tk.END)
                self.commercial_folder_entry.insert(0, stored)
        else:
            for widget in (
                self.commercial_folder_label,
                self.commercial_folder_entry,
                self.commercial_folder_button,
            ):
                if widget.winfo_manager():
                    widget.pack_forget()

class Page4(ttk.Frame):
    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        self.logic = logic
        self.root_window = parent
        self.dont_move = False
        self.filtered_files_action = tk.StringVar(value="move")

        self.logic.subscribe_to_updates('status_updates', self.update_status_label)

        label = ttk.Label(self, text="Prepare Your Content:", font=("Helvetica", 24))
        label.pack(pady=10, padx=10)
        controller.add_panic_button_to_label(label)

        self.prepare_content_label = ttk.Label(self, text="Prepare my shows and bumps to be cut")
        self.prepare_content_label.pack(pady=3)
        self.prepare_button = ttk.Button(self, text="Prepare my shows and bumps to be cut",
                                    command=self.prepare_my_shows)
        self.prepare_button.pack(pady=3)

        self.get_plex_timestamps_label = ttk.Label(self, text="Get Plex Timestamps")
        self.get_plex_timestamps_button = ttk.Button(
            self,
            text="Get Plex Timestamps",
            command=self.logic.get_plex_timestamps,
        )

        self.filtered_action_frame = ttk.LabelFrame(self, text="Filtered Shows Action")
        self._filtered_action_pack = {"fill": "x", "padx": 10, "pady": 5}
        self.filtered_action_frame.pack(**self._filtered_action_pack)
        self._get_plex_label_pack_kwargs = {"pady": 3, "before": self.filtered_action_frame}
        self._get_plex_button_pack_kwargs = {"pady": 3, "before": self.filtered_action_frame}

        self.move_files_radio = ttk.Radiobutton(
            self.filtered_action_frame, 
            text="Move Files (Legacy)", 
            variable=self.filtered_files_action, 
            value="move"
        )
        self.move_files_radio.pack(side="left", padx=5, pady=5)

        self.prepopulate_radio = ttk.Radiobutton(
            self.filtered_action_frame, 
            text="Prepopulate Selection", 
            variable=self.filtered_files_action, 
            value="prepopulate"
        )
        self.prepopulate_radio.pack(side="left", padx=5, pady=5)

        self.process_filtered_button = ttk.Button(self, text="Process Filtered Shows",
                                             command=self.process_filtered_shows)
        self._process_button_pack = {"pady": 3}
        self.process_filtered_button.pack(**self._process_button_pack)

        self.status_label = tk.Label(self, text="Status: Idle",
                                     foreground='darkgray',
                                     font=('Arial', 16, 'bold'),
                                     relief='flat')
        self.status_label.pack(pady=10, padx=10, fill='x')

        button_frame = ttk.Frame(self)
        button_frame.pack(side="bottom", anchor="se", fill="x")

        # Go Back button on the left
        self.go_back_button = ttk.Button(button_frame, text="Go Back",
                                    command=self.controller.go_back)
        self.go_back_button.pack(side="left", padx=5, pady=5)

        self.continue_button = ttk.Button(button_frame, text="Continue",
                                    command=self.on_continue_button_click)

        self.continue_button.pack(side="right", padx=5, pady=5)

        self.refresh_platform_fields()
    
    def tkraise(self):
        self.refresh_platform_fields()
        super().tkraise()
        
    def process_filtered_shows(self):
        prepopulate = (self.filtered_files_action.get() == "prepopulate")
        self.logic.move_filtered(prepopulate=prepopulate)

    def on_continue_button_click(self):
        self.logic.on_continue_fourth()
        self.controller.show_frame("Page5")

    def update_status_label(self, status):
        self.status_label.config(text=f"Status: {status}")

    def refresh_platform_fields(self):
        platform_type = self.logic._get_data("platform_type")
        show_plex_controls = platform_type != 'combreakdirect'
        is_combreakdirect = platform_type == 'combreakdirect'
        is_cutless_active = FlagManager.cutless

        if show_plex_controls:
            if not self.get_plex_timestamps_label.winfo_manager():
                self.get_plex_timestamps_label.pack(**self._get_plex_label_pack_kwargs)
            if not self.get_plex_timestamps_button.winfo_manager():
                self.get_plex_timestamps_button.pack(**self._get_plex_button_pack_kwargs)
        else:
            if self.get_plex_timestamps_label.winfo_manager():
                self.get_plex_timestamps_label.pack_forget()
            if self.get_plex_timestamps_button.winfo_manager():
                self.get_plex_timestamps_button.pack_forget()

        # Hide Move Files option for ComBreakDirect or when cutless mode is active
        if is_combreakdirect or is_cutless_active:
            if self.filtered_action_frame.winfo_manager():
                self.filtered_action_frame.pack_forget()
            if self.process_filtered_button.winfo_manager():
                self.process_filtered_button.pack_forget()
            self.filtered_files_action.set("prepopulate")
        else:
            if not self.filtered_action_frame.winfo_manager():
                self.filtered_action_frame.pack(**self._filtered_action_pack)
            if not self.process_filtered_button.winfo_manager():
                self.process_filtered_button.pack(**self._process_button_pack)

    def prepare_my_shows(self):
        self.logic.prepare_content(self.display_show_selection, self.display_chain_choice)

    def display_chain_choice(self, preview):
        """Called on the worker thread. Build the dialog on the Tk thread via
        after(), block here on an Event, return True for 'play every show'."""
        done = threading.Event()
        answer = {"value": False}

        def build():
            try:
                _build()
            except Exception as exc:
                print(f"Bump chain dialog failed to open: {exc}")
                done.set()

        def _build():
            win = tk.Toplevel(self.root_window)
            win.title("Bump Chain")
            win.transient(self.root_window)

            def finish(value):
                answer["value"] = value
                done.set()
                win.destroy()

            win.protocol("WM_DELETE_WINDOW", lambda: finish(False))

            columns = ttk.Frame(win)
            columns.pack(fill="both", expand=True, padx=12, pady=12)

            def column(parent, title, window, button_text, value, excluded=None):
                frame = ttk.LabelFrame(parent, text=title)
                frame.pack(side="left", fill="both", expand=True, padx=6)
                for i, row in enumerate(window["rows"]):
                    is_seam = window["seam"] == i
                    text = ("\u21b3 " if is_seam else "   ") + row["text"]
                    ttk.Label(
                        frame, text=text, font=("Courier", 10, "bold" if is_seam else "normal"),
                        anchor="w",
                    ).pack(fill="x", padx=8, pady=1)
                ttk.Separator(frame, orient="horizontal").pack(fill="x", padx=8, pady=6)
                ttk.Label(
                    frame, text=" \u203a ".join(window["played"]), wraplength=360,
                    justify="left", anchor="w",
                ).pack(fill="x", padx=8)
                if excluded:
                    ttk.Label(
                        frame, text=f"{', '.join(excluded)} won't play",
                        foreground="#c98a00", wraplength=360, justify="left", anchor="w",
                    ).pack(fill="x", padx=8, pady=(6, 0))
                ttk.Button(frame, text=button_text, command=lambda: finish(value)).pack(pady=10)

            column(columns, "Keep every connection", preview["keep"], "Keep every connection",
                   False, excluded=preview["excluded_shows"])
            column(columns, "Play every show", preview["play_all"], "Play every show", True)

        self.root_window.after(0, build)
        # Bounded like Absolution's prompt: if the window never comes up
        # (mainloop gone, root destroyed) the pipeline continues with "keep".
        done.wait(timeout=600)
        return answer["value"]

    def display_show_selection(self, unique_show_names):
        selected_shows = []

        def on_continue():
            for show, var in zip(sorted_unique_show_names, checkboxes):
                if var.get():
                    selected_shows.append(show)
            selection_window.destroy()

        selection_window = tk.Toplevel(self.root_window)
        selection_window.title("Select Shows")

        frame = tk.Frame(selection_window)
        frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(frame)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        checkbox_frame = tk.Frame(canvas)
        canvas.create_window((0, 0), window=checkbox_frame, anchor="nw")

        sorted_unique_show_names = sorted(unique_show_names)

        checkboxes = [tk.IntVar(value=1) for _ in sorted_unique_show_names]
        for show, var in zip(sorted_unique_show_names, checkboxes):
            ttk.Checkbutton(checkbox_frame, text=show, variable=var).pack(anchor="w")

        ttk.Button(selection_window, text="Continue", command=on_continue).pack()

        self.root_window.wait_window(selection_window)

        return selected_shows

    def load_filtered_files_handler(self, data):
        try:
            files = json.loads(data) if isinstance(data, str) else data
            self.load_filtered_files(files)
        except json.JSONDecodeError as e:
            print(f"Error decoding filtered_files JSON: {e}")
            self.load_filtered_files([])
        except Exception as e:
            print(f"Error in load_filtered_files_handler: {e}")
            self.load_filtered_files([])

    def load_filtered_files(self, filtered_files):
        if not filtered_files:
            return
            
        filtered_count = len(filtered_files)
        print(f"Received {filtered_count} filtered files to display")
        
        self.input_mode.set("file")
        self.toggle_input_mode()
        
        filtered_files.sort(key=lambda x: os.path.basename(x).lower())
        
        print(f"Adding {len(filtered_files)} alphabetically sorted files to input handler")
        self.logic.input_handler.clear_all()
        self.logic.input_handler.add_files(filtered_files)
        
        self.update_file_list()
        
        loaded_count = len(self.logic.input_handler.get_consolidated_paths())
        print(f"Displaying {loaded_count} of {filtered_count} filtered files")
        
        self.TOM_logic._broadcast_status_update(f"Loaded {loaded_count} of {filtered_count} filtered files")
        
        if loaded_count != filtered_count:
            messagebox.showwarning(
                "File Loading Warning", 
                f"Only {loaded_count} out of {filtered_count} filtered files were loaded.\n"
                "Some files may not exist or could not be accessed."
            )

class Page5(ttk.Frame):
    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        self.TOM_logic = logic
        self.logic = CommercialBreakerLogic()
        self.master = self
        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.progress_var = tk.DoubleVar()
        self.input_mode = tk.StringVar(value="folder")
        self.file_path_map = {}

        self.TOM_logic.subscribe_to_updates('status_updates', self.update_status_label)
        self.TOM_logic.subscribe_to_updates('filtered_files', self.load_filtered_files_handler)
        self.TOM_logic.subscribe_to_updates('cutless_state', self.handle_cutless_state_update)
        self.TOM_logic.subscribe_to_updates('progress_updates', self.update_progress)

        if LogicController.cutless:
            self.cutless = True
        else:
            self.cutless = False

        # Add simple title (no panic button - Page5 layout is too complex)
        # Users can access diagnostics from any other page
        title = ttk.Label(self, text=f"{config.network} Commercial Breaker", font=("Helvetica", 18))
        title.pack(pady=(5, 5), padx=10)

        self.create_widgets()

    def tkraise(self):
        working_folder = self.TOM_logic._get_data("working_folder")
        cut_folder = working_folder + "/cut"
        toonami_filtered_folder = working_folder + "/toonami_filtered"

        self.set_input_output_dirs(toonami_filtered_folder, cut_folder)
        self.update_platform_specific_controls()
        
        if hasattr(self.TOM_logic, 'filtered_files_for_selection') and self.TOM_logic.filtered_files_for_selection:
            filtered_count = len(self.TOM_logic.filtered_files_for_selection)
            print(f"Found {filtered_count} filtered files to display")
            
            self.input_mode.set("file")
            self.toggle_input_mode()
            
            files_to_add = self.TOM_logic.filtered_files_for_selection.copy()
            self.TOM_logic.filtered_files_for_selection = []
            
            files_to_add.sort(key=lambda x: os.path.basename(x).lower())
            
            if files_to_add:
                print(f"Adding {len(files_to_add)} alphabetically sorted files to input handler")
                self.logic.input_handler.add_files(files_to_add)
                
                self.update_file_list()
                
                loaded_count = len(self.logic.input_handler.get_consolidated_paths())
                print(f"Displaying {loaded_count} of {filtered_count} filtered files")
                
                self.TOM_logic._broadcast_status_update(f"Loaded {loaded_count} of {filtered_count} filtered files")
                
                if loaded_count != filtered_count:
                    messagebox.showwarning(
                        "File Loading Warning", 
                        f"Only {loaded_count} out of {filtered_count} filtered files were loaded.\n"
                        "Some files may not exist or could not be accessed."
                    )
        
        super().tkraise()

    def create_widgets(self):
        self.input_mode_frame = ttk.LabelFrame(self.master, text="Input Selection Mode")
        self._input_mode_pack = {"fill": "x", "padx": 10, "pady": 5}
        self.input_mode_frame.pack(**self._input_mode_pack)
        
        self.folder_radio = ttk.Radiobutton(
            self.input_mode_frame, 
            text="Folder Mode (Legacy)", 
            variable=self.input_mode, 
            value="folder",
            command=self.toggle_input_mode
        )
        self.folder_radio.pack(side="left", padx=5, pady=5)
        
        self.file_radio = ttk.Radiobutton(
            self.input_mode_frame, 
            text="File Selection Mode", 
            variable=self.input_mode, 
            value="file",
            command=self.toggle_input_mode
        )
        self.file_radio.pack(side="left", padx=5, pady=5)
        
        self.controls_frame = ttk.Frame(self.master)
        self.controls_frame.pack(side="bottom", fill="x", padx=10, pady=5)
        self.controls_frame.columnconfigure(0, weight=0)
        self.controls_frame.columnconfigure(1, weight=1)
        self.controls_frame.columnconfigure(2, weight=0)

        self.checkbox_group = ttk.Frame(self.controls_frame)
        self.checkbox_group.grid(row=0, column=1, padx=5)

        self.destructive_mode = tk.BooleanVar(value=False)
        self.destructive_mode.trace("w", self.toggle_destructive_mode)
        self.destructive_checkbox = ttk.Checkbutton(self.checkbox_group, text='Destructive Mode', variable=self.destructive_mode)
        self.destructive_checkbox.pack(side="left", padx=12)

        self.fast_mode = tk.BooleanVar(value=False)
        self.fast_mode.trace("w", self.toggle_low_power_mode)
        self.fast_checkbox = ttk.Checkbutton(self.checkbox_group, text='Fast Mode', variable=self.fast_mode)
        self.fast_checkbox.pack(side="left", padx=12)

        self.low_power_mode = tk.BooleanVar(value=False)
        self.low_power_mode.trace("w", self.toggle_fast_mode)
        self.low_power_checkbox = ttk.Checkbutton(self.checkbox_group, text='Low Power Mode', variable=self.low_power_mode)
        self.low_power_checkbox.pack(side="left", padx=12)

        self.cutless_mode = tk.BooleanVar(value=False)
        self.cutless_mode.trace("w", self.toggle_cutless_mode)
        self.cutless_checkbox = ttk.Checkbutton(self.checkbox_group, text='Cutless Mode', variable=self.cutless_mode)
        self.cutless_checkbox.pack(side="left", padx=12)

        self.directory_frame = ttk.Frame(self.master)
        self.directory_frame.pack(fill="x", padx=10, pady=5)
        
        self.input_frame = ttk.Frame(self.directory_frame)
        self._input_frame_pack = {"fill": "x", "pady": 3}
        self.input_frame.pack(**self._input_frame_pack)
        self.input_label = ttk.Label(self.input_frame, text="Input directory:", width=15)
        self.input_label.pack(side="left", pady=3, padx=1)
        self.input_entry = ttk.Entry(self.input_frame, textvariable=self.input_path)
        self.input_entry.pack(side="left", fill="x", expand=True, pady=3, padx=1)
        self.input_browse_btn = ttk.Button(self.input_frame, text="Browse...", command=self.browse_input_directory)
        self.input_browse_btn.pack(side="left", pady=3, padx=1)
        
        self.file_frame = ttk.Frame(self.master)
        self._file_frame_pack = {"fill": "both", "expand": True, "padx": 10, "pady": 5}
        self.file_list_label = ttk.Label(self.file_frame, text="Selected Files:")
        self.file_list_label.pack(anchor="w", padx=10, pady=(5,0))
        
        self.file_list_frame = ttk.Frame(self.file_frame)
        self.file_list_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        self.file_scrollbar = ttk.Scrollbar(self.file_list_frame)
        self.file_scrollbar.pack(side="right", fill="y")
        
        self.file_listbox = tk.Listbox(self.file_list_frame, height=5, selectmode=tk.EXTENDED)
        self.file_listbox.pack(side="left", fill="both", expand=True)
        
        self.file_listbox.config(yscrollcommand=self.file_scrollbar.set)
        self.file_scrollbar.config(command=self.file_listbox.yview)
        
        self.file_buttons_frame = ttk.Frame(self.file_frame)
        self._file_buttons_pack = {"fill": "x", "padx": 10, "pady": (0, 5)}
        self.file_buttons_frame.pack(**self._file_buttons_pack)
        
        self.add_files_btn = ttk.Button(self.file_buttons_frame, text="Add Files", command=self.add_files)
        self.add_files_btn.pack(side="left", padx=5)
        
        self.add_folder_btn = ttk.Button(self.file_buttons_frame, text="Add Folder", command=self.add_folder)
        self.add_folder_btn.pack(side="left", padx=5)
        
        self.remove_files_btn = ttk.Button(self.file_buttons_frame, text="Remove Selected", command=self.remove_selected_files)
        self.remove_files_btn.pack(side="left", padx=5)
        
        self.output_frame = ttk.Frame(self.directory_frame)
        self.output_frame.pack(fill="x", pady=3)
        self.output_label = ttk.Label(self.output_frame, text="Output directory:", width=15)
        self.output_label.pack(side="left", pady=3, padx=1)
        self.output_entry = ttk.Entry(self.output_frame, textvariable=self.output_path)
        self.output_entry.pack(side="left", fill="x", expand=True, pady=3, padx=1)
        self.output_browse_btn = ttk.Button(self.output_frame, text="Browse...", command=self.browse_output_directory)
        self.output_browse_btn.pack(side="left", pady=3, padx=1)

        progress_frame = ttk.Frame(self.master)
        progress_frame.pack(padx=10, pady=10)

        progress_label = ttk.Label(progress_frame, text="Progress:")
        progress_label.grid(row=0, column=0)

        self.progress_bar = ttk.Progressbar(progress_frame, orient="horizontal", length=200, mode="determinate", variable=self.progress_var)
        self.progress_bar.grid(row=0, column=1)

        self.status_label = ttk.Label(progress_frame, text="Idle")
        self.status_label.grid(row=1, column=1)

        self.button_frame = ttk.Frame(self.master)
        self.button_frame.pack(pady=10)
        
        self.detect_button = ttk.Button(self.button_frame, text="Detect", command=self.detect_commercials)
        self.cut_button = ttk.Button(self.button_frame, text="Cut", command=self.cut_videos)
        self.create_cutless_button = ttk.Button(self.button_frame, text="Create Cutless Data", command=self.create_cutless_data)
        self.delete_button = ttk.Button(self.button_frame, text="Delete", command=self.delete_txt_files)
        self.exit_button = ttk.Button(self.button_frame, text="Exit", command=self.exit_program)

        self.go_back_button = ttk.Button(self.controls_frame, text="Go Back",
                                    command=self.controller.go_back)
        self.go_back_button.grid(row=0, column=0, sticky="w", padx=5, pady=5)

        self.continue_button = ttk.Button(self.controls_frame, text="Continue", command=lambda: [self.controller.show_frame("Page6"), self.on_continue_button_click()])
        self.continue_button.grid(row=0, column=2, sticky="e", padx=5, pady=5)
        
        # Sync initial state
        self.cutless_mode.set(LogicController.cutless)
        self.toggle_input_mode()
        self.update_pipeline_buttons()
        self.update_platform_specific_controls()

    def toggle_input_mode(self):
        platform_type = self.TOM_logic._get_data("platform_type")
        is_combreakdirect = platform_type == 'combreakdirect'

        if is_combreakdirect and self.input_mode.get() != "file":
            self.input_mode.set("file")

        mode = self.input_mode.get()

        if mode == "folder":
            if self.file_frame.winfo_manager():
                self.file_frame.pack_forget()
            if not self.input_frame.winfo_manager():
                self.input_frame.pack(**self._input_frame_pack)
            self.logic.input_handler.clear_all()
            self.input_label.config(text="Input directory:")
            self.input_browse_btn.config(command=self.browse_input_directory)
            if self.file_buttons_frame.winfo_manager():
                self.file_buttons_frame.pack_forget()
        else:
            if not self.file_frame.winfo_manager():
                pack_args = dict(self._file_frame_pack)
                pack_args["before"] = self.directory_frame
                self.file_frame.pack(**pack_args)
            if self.input_frame.winfo_manager():
                self.input_frame.pack_forget()
            self.input_label.config(text="Input path:")
            self.input_browse_btn.config(command=self.add_files)
            if is_combreakdirect:
                if self.file_buttons_frame.winfo_manager():
                    self.file_buttons_frame.pack_forget()
            else:
                if not self.file_buttons_frame.winfo_manager():
                    self.file_buttons_frame.pack(**self._file_buttons_pack)

    def update_pipeline_buttons(self):
        """Adjust primary action buttons based on cutless mode."""
        buttons = [
            self.detect_button,
            self.cut_button,
            self.create_cutless_button,
            self.delete_button,
            self.exit_button,
        ]
        for button in buttons:
            button.pack_forget()

        if self.cutless_mode.get():
            ordered = [self.create_cutless_button, self.delete_button, self.exit_button]
        else:
            ordered = [self.detect_button, self.cut_button, self.delete_button, self.exit_button]

        for button in ordered:
            button.pack(side="left", padx=5, pady=3)

    def create_cutless_data(self):
        """Run detection and cutless generation in a single pipeline."""
        if not self.validate_input_output_dirs():
            return

        # Ensure destructive mode is off and cutless mode is on before starting
        if self.destructive_mode.get():
            self.destructive_mode.set(False)
        if not self.cutless_mode.get():
            self.cutless_mode.set(True)

        def pipeline():
            noop = lambda *_: None
            self.after(0, lambda: self.create_cutless_button.config(state=tk.DISABLED))
            try:
                self._run_and_notify(
                    self.logic.detect_commercials,
                    noop,
                    "Detect Black Frames",
                    False,
                    False,
                    self.low_power_mode.get(),
                    self.fast_mode.get(),
                    self.reset_progress_bar
                )
                self._run_and_notify(
                    self.logic.cut_videos,
                    noop,
                    "Cut Video",
                    False,
                    True
                )
                self.after(0, lambda: messagebox.showinfo("Create Cutless Data", "Cutless data ready!"))
            finally:
                self.after(0, lambda: self.create_cutless_button.config(state=tk.NORMAL))

        threading.Thread(target=pipeline, daemon=True).start()

    def _is_combreakdirect(self):
        return self.TOM_logic._get_data("platform_type") == 'combreakdirect'

    def update_platform_specific_controls(self):
        """Enforce platform-specific UI constraints."""
        is_combreakdirect = self._is_combreakdirect()

        if is_combreakdirect:
            if self.input_mode_frame.winfo_manager():
                self.input_mode_frame.pack_forget()
            if self.destructive_checkbox.winfo_manager():
                self.destructive_checkbox.pack_forget()
            if self.destructive_mode.get():
                self.destructive_mode.set(False)
            if self.cutless_checkbox.winfo_manager():
                self.cutless_checkbox.pack_forget()
            self.cutless_checkbox.config(state=tk.DISABLED)
            if self.file_buttons_frame.winfo_manager():
                self.file_buttons_frame.pack_forget()
            if self.input_mode.get() != "file":
                self.input_mode.set("file")
            self.toggle_input_mode()
            if not self.cutless_mode.get():
                self.cutless_mode.set(True)
        else:
            if not self.input_mode_frame.winfo_manager():
                self.input_mode_frame.pack(**self._input_mode_pack)
            if not self.destructive_checkbox.winfo_manager():
                self.destructive_checkbox.pack(side="left", padx=12)
            self.update_cutless_checkbox(LogicController.cutless)
            if self.cutless_checkbox.winfo_manager():
                state = tk.NORMAL if self.cutless_mode.get() else tk.DISABLED
                self.cutless_checkbox.config(state=state)
            if self.input_mode.get() == "file":
                if not self.file_buttons_frame.winfo_manager():
                    self.file_buttons_frame.pack(**self._file_buttons_pack)
            elif self.file_buttons_frame.winfo_manager():
                self.file_buttons_frame.pack_forget()

        self.update_pipeline_buttons()

    def add_files(self):
        files = filedialog.askopenfilenames(
            title="Select video files",
            filetypes=[("Video Files", " ".join(f"*{ext}" for ext in self.logic.input_handler.video_file_extensions))]
        )
        
        if files:
            self.logic.input_handler.add_files(files)
            self.update_file_list()

    def add_folder(self):
        folder = filedialog.askdirectory(title="Select a folder containing video files")
        
        if folder:
            self.logic.input_handler.add_folders([folder])
            self.update_file_list()

    def remove_selected_files(self):
        selected_indices = self.file_listbox.curselection()
        if not selected_indices:
            return
            
        all_paths = self.logic.input_handler.get_consolidated_paths()
        
        selected_filenames = [self.file_listbox.get(idx) for idx in selected_indices]
        selected_paths = [self.file_path_map[filename] for filename in selected_filenames if filename in self.file_path_map]
        
        files_to_keep = [p for p in all_paths if p not in selected_paths]
        
        self.logic.input_handler.clear_all()
        self.logic.input_handler.add_files(files_to_keep)
        
        self.update_file_list()

    def update_file_list(self):
        self.file_listbox.delete(0, tk.END)
        self.file_path_map.clear()
        
        paths = self.logic.input_handler.get_consolidated_paths()
        
        paths.sort(key=lambda x: os.path.basename(x).lower())
        
        print(f"Updating file list with {len(paths)} alphabetically sorted paths")
        
        for path in paths:
            filename = os.path.basename(path)
            if filename in self.file_path_map:
                count = 1
                base_name, ext = os.path.splitext(filename)
                while f"{base_name} ({count}){ext}" in self.file_path_map:
                    count += 1
                filename = f"{base_name} ({count}){ext}"
            
            self.file_path_map[filename] = path
            self.file_listbox.insert(tk.END, filename)

    def on_continue_button_click(self):
        self.TOM_logic.on_continue_fifth()

    def set_input_output_dirs(self, input_dir, output_dir):
        self.input_path.set(input_dir)
        self.output_path.set(output_dir)

    def toggle_fast_mode(self, *args):
        if self.low_power_mode.get():
            self.fast_mode.set(False)

    def toggle_low_power_mode(self, *args):
        if self.fast_mode.get():
            self.low_power_mode.set(False)

    def toggle_cutless_mode(self, *args):
        if self.cutless_mode.get():
            self.destructive_mode.set(False)
        self.update_pipeline_buttons()
            
    def toggle_destructive_mode(self, *args):
        if self.destructive_mode.get():
            self.cutless_mode.set(False)

    def browse_input_directory(self):
        directory = filedialog.askdirectory()
        if directory:
            self.input_path.set(directory)
            if self.input_mode.get() == "folder":
                self.logic.input_handler.clear_all()
                self.logic.input_handler.add_folders([directory])

    def browse_output_directory(self):
        directory = filedialog.askdirectory()
        if directory:
            self.output_path.set(directory)

    def delete_txt_files(self):
        if not self.output_path.get():
            messagebox.showerror("Error", "Please specify an output directory.")
            return
        self.logic.delete_files(self.output_path.get())
        messagebox.showinfo("Clean up", "Done!")

    def cut_videos(self):
        if self.validate_input_output_dirs():
            threading.Thread(target=self._run_and_notify, args=(self.logic.cut_videos, self.done_cut_videos, "Cut Video", self.destructive_mode.get(), self.cutless_mode.get())).start()

    def detect_commercials(self):
        if self.validate_input_output_dirs():
            threading.Thread(target=self._run_and_notify, args=(self.logic.detect_commercials, self.done_detect_commercials, "Detect Black Frames", False, False, self.low_power_mode.get(), self.fast_mode.get(), self.reset_progress_bar)).start()

    def validate_input_output_dirs(self):
        output_dir = self.output_path.get()
        
        if not output_dir:
            messagebox.showerror("Error", "Please specify an output directory.")
            return False
            
        if not os.path.isdir(output_dir):
            try:
                os.makedirs(output_dir)
            except:
                messagebox.showerror("Error", "Could not create output directory.")
                return False
                
        if not os.access(output_dir, os.W_OK):
            messagebox.showerror("Error", "Output directory is not writable.")
            return False
            
        if self.input_mode.get() == "file" and not self.logic.input_handler.has_input():
            messagebox.showerror("Error", "No files selected. Please add files or folders.")
            return False
            
        if self.input_mode.get() == "folder":
            input_dir = self.input_path.get()
            if not input_dir:
                messagebox.showerror("Error", "Please specify an input directory.")
                return False
            if not os.path.isdir(input_dir):
                messagebox.showerror("Error", "Input directory does not exist.")
                return False
        
        return True

    def exit_program(self):
        terminate_descendant_processes()
        os._exit(0)

    def update_progress(self, current_or_data, total=None):
        if isinstance(current_or_data, dict):
            current = current_or_data.get('current', 0)
            total = current_or_data.get('total', 100)
        elif isinstance(current_or_data, (tuple, list)) and len(current_or_data) == 2:
            current, total = current_or_data
        else:
            current = current_or_data
            if total is None: total = 100
        
        if total > 0:
            percentage = (current / total) * 100
            self.progress_var.set(percentage)
        else:
            self.progress_var.set(0)
        self.update_idletasks()

    def reset_progress_bar(self):
        self.progress_var.set(0)
        self.progress_bar.update()

    def update_status(self, text):
        self.status_label.config(text=text)
        self.status_label.update()

    def _run_and_notify(self, task, done_callback, task_name, destructive_mode=False, cutless_mode=False, low_power_mode=False, fast_mode=False, reset_callback=None):
        self.controller.logic._set_operation_state(True, task_name)
        try:
            self.update_status(f"Started task: {task_name}")
            if task_name == "Detect Black Frames":
                task(self.input_path.get(), self.output_path.get(), self.update_progress, self.update_status, low_power_mode, fast_mode, reset_callback)
            elif task_name == "Cut Video":
                self.reset_progress_bar()
                task(self.input_path.get(), self.output_path.get(), self.update_progress, self.update_status, destructive_mode, cutless_mode)
            self.update_status(f"Finished task: {task_name}")
            done_callback(task_name)
        finally:
            self.controller.logic._set_operation_state(False, task_name)

    @staticmethod
    def done_cut_videos(task_name):
        messagebox.showinfo(task_name, "Done!")

    @staticmethod
    def done_detect_commercials(task_name):
        messagebox.showinfo(task_name, "Done!")

    def update_status_label(self, status):
        self.status_label.config(text=status)

    def update_cutless_checkbox(self, enabled):
        if self._is_combreakdirect():
            return
        if enabled:
            if not self.cutless_checkbox.winfo_manager():
                self.cutless_checkbox.pack(side="left", padx=12)
        else:
            if self.cutless_checkbox.winfo_manager():
                self.cutless_checkbox.pack_forget()
            if self.cutless_mode.get():
                self.cutless_mode.set(False)

    def on_cutless_state_change(self, enabled):
        self.update_cutless_checkbox(enabled)

    def handle_cutless_state_update(self, enabled):
        is_enabled = enabled if isinstance(enabled, bool) else str(enabled).lower() == 'true'
        self.on_cutless_state_change(is_enabled)
        if self.cutless_mode.get() != is_enabled:
            self.cutless_mode.set(is_enabled)
        if self._is_combreakdirect():
            self.cutless_checkbox.config(state=tk.DISABLED)
        else:
            self.cutless_checkbox.config(state=tk.NORMAL if is_enabled else tk.DISABLED)
        self.update_pipeline_buttons()

    def load_filtered_files_handler(self, data):
        try:
            files = json.loads(data) if isinstance(data, str) else data
            self.load_filtered_files(files)
        except json.JSONDecodeError as e:
            print(f"Error decoding filtered_files JSON: {e}")
            self.load_filtered_files([])
        except Exception as e:
            print(f"Error in load_filtered_files_handler: {e}")
            self.load_filtered_files([])

    def load_filtered_files(self, filtered_files):
        if not filtered_files:
            return
            
        filtered_count = len(filtered_files)
        print(f"Received {filtered_count} filtered files to display")
        
        self.input_mode.set("file")
        self.toggle_input_mode()
        
        filtered_files.sort(key=lambda x: os.path.basename(x).lower())
        
        print(f"Adding {len(filtered_files)} alphabetically sorted files to input handler")
        self.logic.input_handler.add_files(filtered_files)
        
        self.update_file_list()
        
        loaded_count = len(self.logic.input_handler.get_consolidated_paths())
        print(f"Displaying {loaded_count} of {filtered_count} filtered files")
        
        self.TOM_logic._broadcast_status_update(f"Loaded {loaded_count} of {filtered_count} filtered files")
        
        if loaded_count != filtered_count:
            messagebox.showwarning(
                "File Loading Warning", 
                f"Only {loaded_count} out of {filtered_count} filtered files were loaded.\n"
                "Some files may not exist or could not be accessed."
            )

class Page6(ttk.Frame):
    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        label = ttk.Label(self, text="Choose Your Action:", font=("Helvetica", 24))
        label.pack(pady=10, padx=10)
        controller.add_panic_button_to_label(label)
        self.logic = logic

        self.logic.subscribe_to_updates('status_updates', self.update_status_label_handler)

        what_toonami_version_label = ttk.Label(self, text=f"What {config.network} Version are you making today?")
        what_toonami_version_label.pack(pady=3)

        self.toonami_version = tk.StringVar()
        self.toonami_version.set("Please select version")
        toonami_version_dropdown = ttk.Combobox(self, textvariable=self.toonami_version)
        toonami_version_dropdown['values'] = ("OG", "2", "3", "Mixed", "Uncut OG", "Uncut 2", "Uncut 3", "Uncut Mixed")
        toonami_version_dropdown.pack(pady=3)

        channel_number_label = ttk.Label(self, text="What channel number do you want to use?")
        channel_number_label.pack(pady=3)
        self.channel_number_entry = ttk.Entry(self)
        self.channel_number_entry.insert(0, "eg. 60")
        self.channel_number_entry.pack(pady=3)

        flex_duration_label = ttk.Label(self, text="Enter your Flex duration Minutes:Seconds (How long should a commercial break be)")
        flex_duration_label.pack(pady=3)
        self.flex_duration_entry = ttk.Entry(self)
        self.flex_duration_entry.insert(0, "eg. 4:20")
        self.flex_duration_entry.pack(pady=3)

        prepare_cut_anime_button = ttk.Button(self, text="Prepare Cut Anime for Lineup",
                                             command=self.logic.prepare_cut_anime)
        prepare_cut_anime_button.pack(pady=3)

        add_special_bumps_button = ttk.Button(self, text="Add Special Bumps to Sheet",
                                                command=self.logic.add_special_bumps)
        add_special_bumps_button.pack(pady=3)

        self.create_toonami_channel_button_with_flex = ttk.Button(self, text=f"Create {config.network} Channel with Flex",
                                                                 command=self.create_toonami_channel)
        
        self.create_toonami_channel_button = ttk.Button(self, text=f"Create {config.network} Channel",
                                                       command=self.create_toonami_channel)
        
        self.add_flex_button = ttk.Button(self, text="Add Flex",
                                         command=self.add_flex)

        self.dynamic_buttons_frame = ttk.Frame(self)
        self.dynamic_buttons_frame.pack(pady=3)

        self.create_prepare_plex_button = ttk.Button(
            self,
            text="Prepare Plex",
            command=self.logic.create_prepare_plex,
        )
        self._prepare_plex_pack_kwargs = {"pady": 3, "before": self.dynamic_buttons_frame}
        self.create_prepare_plex_button.pack(**self._prepare_plex_pack_kwargs)

        self.status_label = tk.Label(self, text="Status: Idle",
                                     foreground='darkgray',
                                     font=('Arial', 16, 'bold'),
                                     relief='flat')
        self.status_label.pack(pady=10, padx=10, fill='x')

        # Info label for ComBreakDirect users — shown/hidden in tkraise.
        self.infinite_info_label = ttk.Label(
            self,
            text="This channel will extend automatically and never end.",
            foreground="#0a84ff",
            font=("Helvetica", 11, "italic"),
        )

        button_frame = ttk.Frame(self)
        button_frame.pack(side="bottom", anchor="se", fill="x")

        # Go Back button on the left
        self.go_back_button = ttk.Button(button_frame, text="Go Back",
                                    command=self.controller.go_back)
        self.go_back_button.pack(side="left", padx=5, pady=5)

        self.continue_button = ttk.Button(button_frame, text="Continue",
                                    command=self.on_continue_button_click)
        self.continue_button.pack(side="right", padx=5, pady=5)
        # Remember the pack kwargs so we can re-pack after pack_forget.
        self._continue_pack_kwargs = {"side": "right", "padx": 5, "pady": 5}

    def tkraise(self):
        platform_type = self.logic._get_data("platform_type")

        for widget in self.dynamic_buttons_frame.winfo_children():
            widget.destroy()

        if platform_type == "tunarr":
            self.create_toonami_channel_button_with_flex = ttk.Button(self.dynamic_buttons_frame,
                                                                     text=f"Create {config.network} Channel with Flex",
                                                                     command=self.create_toonami_channel)
            self.create_toonami_channel_button_with_flex.pack(pady=3)
        elif platform_type == "combreakdirect":
            self.create_toonami_channel_button = ttk.Button(self.dynamic_buttons_frame,
                                                           text="Create ComBreakDirect Channel",
                                                           command=self.create_toonami_channel)
            self.create_toonami_channel_button.pack(pady=3)
        else:
            self.create_toonami_channel_button = ttk.Button(self.dynamic_buttons_frame,
                                                           text=f"Create {config.network} Channel",
                                                           command=self.create_toonami_channel)
            self.create_toonami_channel_button.pack(pady=3)

            self.add_flex_button = ttk.Button(self.dynamic_buttons_frame,
                                             text="Add Flex",
                                             command=self.add_flex)
            self.add_flex_button.pack(pady=3)

        if platform_type == 'combreakdirect':
            if self.create_prepare_plex_button.winfo_manager():
                self.create_prepare_plex_button.pack_forget()
        else:
            if not self.create_prepare_plex_button.winfo_manager():
                self.create_prepare_plex_button.pack(**self._prepare_plex_pack_kwargs)

        # ComBreakDirect channels auto-extend forever via the LineupExtender
        # watchdog, so Page 7 (manual continuation) doesn't apply. Hide the
        # Continue button and surface the info note. Other platforms keep
        # the existing manual continuation flow unchanged.
        is_combreakdirect = platform_type == 'combreakdirect'
        if is_combreakdirect:
            if self.continue_button.winfo_manager():
                self.continue_button.pack_forget()
            if not self.infinite_info_label.winfo_manager():
                self.infinite_info_label.pack(pady=4)
        else:
            if self.infinite_info_label.winfo_manager():
                self.infinite_info_label.pack_forget()
            if not self.continue_button.winfo_manager():
                self.continue_button.pack(**self._continue_pack_kwargs)

        super().tkraise()

    def update_status_label_handler(self, status):
        self.status_label.config(text=f"Status: {status}")

    def on_continue_button_click(self):
        self.logic.on_continue_sixth()
        self.controller.show_frame("Page7")

    def update_status_label(self, status):
        self.status_label.config(text=f"Status: {status}")

    def create_toonami_channel(self):
        toonami_version = self.toonami_version.get()
        channel_number = self.channel_number_entry.get()
        flex_duration = self.flex_duration_entry.get()
        self.logic.create_toonami_channel(toonami_version, channel_number, flex_duration)

        # Check if ComBreakDirect is selected and subscribe to completion
        platform_type = self.logic._get_data("platform_type")
        if platform_type == "combreakdirect":
            self.check_for_completion()

    def check_for_completion(self):
        """Poll for channel creation completion"""
        def check_status(status):
            if "Toonami channel created!" in status or "channel created" in status.lower():
                # Show popup after a short delay
                self.after(500, self.show_combreakdirect_completion_popup)

        # Subscribe temporarily to status updates
        self.logic.subscribe_to_status_updates(check_status)

    def show_combreakdirect_completion_popup(self):
        """Show popup with Open Web UI button"""
        dialog = tk.Toplevel(self)
        dialog.title("Channel Created!")
        dialog.transient(self)
        dialog.grab_set()

        # Center the dialog
        dialog.geometry("450x180")

        ttk.Label(
            dialog,
            text="✓ Toonami Channel Created!",
            font=("Helvetica", 16, "bold")
        ).pack(pady=20)

        ttk.Label(
            dialog,
            text="Your ComBreakDirect channel is ready to stream.",
            wraplength=400
        ).pack(pady=10)

        def open_webui_and_minimize():
            import webbrowser
            base_url = getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083')
            webbrowser.open(base_url)
            dialog.destroy()
            self.controller.minimize_to_background()

        ttk.Button(
            dialog,
            text=f"Open Web UI & Move to {_background_location()}",
            command=open_webui_and_minimize
        ).pack(pady=15)

    def add_flex(self):
        channel_number = self.channel_number_entry.get()
        flex_duration = self.flex_duration_entry.get()
        self.logic.add_flex(channel_number, flex_duration)

class Page7(ttk.Frame):
    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        self.logic = logic

        self.logic.subscribe_to_updates('status_updates', self.update_status_label_handler)

        label = ttk.Label(self, text=f"Make a new {config.network} Channel:", font=("Helvetica", 24))
        label.pack(pady=10, padx=10)
        controller.add_panic_button_to_label(label)
        
        self.toonami_version = tk.StringVar()
        self.toonami_version.set("Please select version")
        
        what_toonami_version_label = ttk.Label(self, text=f"What {config.network} Version are you making today?")
        what_toonami_version_label.pack(pady=3)

        toonami_version_dropdown = ttk.Combobox(self, textvariable=self.toonami_version)
        toonami_version_dropdown['values'] = list(config.TOONAMI_CONFIG.keys())
        toonami_version_dropdown.pack(pady=3)

        channel_number_label = ttk.Label(self, text="What channel number do you want to use?")
        channel_number_label.pack(pady=3)
        self.channel_number_entry = ttk.Entry(self)
        self.channel_number_entry.insert(0, "eg. 60")
        self.channel_number_entry.pack(pady=3)

        flex_duration_label = ttk.Label(self, text="Enter your Flex duration Minutes:Seconds (How long should a commercial break be)")
        flex_duration_label.pack(pady=3)
        self.flex_duration_entry = ttk.Entry(self)
        self.flex_duration_entry.insert(0, "eg. 3:00")
        self.flex_duration_entry.pack(pady=3)

        self.start_from_last_episode = tk.BooleanVar(value=True)
        start_from_last_episode_checkbox = ttk.Checkbutton(self, text="Start from last episode", variable=self.start_from_last_episode)
        start_from_last_episode_checkbox.pack(pady=3)

        prepare_toonami_channel_button = ttk.Button(self, text=f"Prepare {config.network} Channel", command=self.prepare_toonami_channel)
        prepare_toonami_channel_button.pack(pady=3)

        self.dynamic_buttons_frame = ttk.Frame(self)
        self.dynamic_buttons_frame.pack(pady=3)

        self.create_toonami_channel_button_with_flex = ttk.Button(self, text=f"Create {config.network} Channel with Flex", 
                                                                 command=self.create_toonami_channel_cont)
        
        self.create_toonami_channel_button = ttk.Button(self, text=f"Create {config.network} Channel", 
                                                       command=self.create_toonami_channel_cont)
        
        self.add_flex_button = ttk.Button(self, text="Add Flex",
                                         command=self.add_flex)

        self.status_label = tk.Label(self, text="Status: Idle",
                                     foreground='darkgray',
                                     font=('Arial', 16, 'bold'),
                                     relief='flat')
        self.status_label.pack(pady=10, padx=10, fill='x')

        button_frame = ttk.Frame(self)
        button_frame.pack(side="bottom", anchor="se", fill="x")

        # Go Back button on the left
        self.go_back_button = ttk.Button(button_frame, text="Go Back",
                                    command=self.controller.go_back)
        self.go_back_button.pack(side="left", padx=5, pady=5)

    def tkraise(self):
        platform_type = self.logic._get_data("platform_type")
        
        for widget in self.dynamic_buttons_frame.winfo_children():
            widget.destroy()
            
        if platform_type == "tunarr":
            self.create_toonami_channel_button_with_flex = ttk.Button(self.dynamic_buttons_frame,
                                                                     text=f"Create {config.network} Channel with Flex",
                                                                     command=self.create_toonami_channel_cont)
            self.create_toonami_channel_button_with_flex.pack(pady=3)
        elif platform_type == "combreakdirect":
            self.create_toonami_channel_button = ttk.Button(self.dynamic_buttons_frame,
                                                           text="Create ComBreakDirect Channel",
                                                           command=self.create_toonami_channel_cont)
            self.create_toonami_channel_button.pack(pady=3)
        else:
            self.create_toonami_channel_button = ttk.Button(self.dynamic_buttons_frame,
                                                           text=f"Create {config.network} Channel",
                                                           command=self.create_toonami_channel_cont)
            self.create_toonami_channel_button.pack(pady=3)

            self.add_flex_button = ttk.Button(self.dynamic_buttons_frame,
                                             text="Add Flex",
                                             command=self.add_flex)
            self.add_flex_button.pack(pady=3)
        
        super().tkraise()

    def update_status_label_handler(self, status):
        self.status_label.config(text=f"Status: {status}")

    def update_status_label(self, status):
        self.status_label.config(text=f"Status: {status}")

    def prepare_toonami_channel(self):
        toonami_version = self.toonami_version.get()
        start_from_last_episode = self.start_from_last_episode.get()
        self.logic.prepare_toonami_channel(start_from_last_episode, toonami_version)

    def create_toonami_channel_cont(self):
        toonami_version = self.toonami_version.get()
        channel_number = self.channel_number_entry.get()
        flex_duration = self.flex_duration_entry.get()
        self.logic.create_toonami_channel_cont(toonami_version, channel_number, flex_duration)

        # Check if ComBreakDirect is selected and subscribe to completion
        platform_type = self.logic._get_data("platform_type")
        if platform_type == "combreakdirect":
            self.check_for_completion()

    def check_for_completion(self):
        """Poll for channel creation completion"""
        def check_status(status):
            if "Toonami channel created!" in status or "New Toonami channel created!" in status or "channel created" in status.lower():
                # Show popup after a short delay
                self.after(500, self.show_combreakdirect_completion_popup)

        # Subscribe temporarily to status updates
        self.logic.subscribe_to_status_updates(check_status)

    def show_combreakdirect_completion_popup(self):
        """Show popup with Open Web UI button"""
        dialog = tk.Toplevel(self)
        dialog.title("Channel Created!")
        dialog.transient(self)
        dialog.grab_set()

        # Center the dialog
        dialog.geometry("450x180")

        ttk.Label(
            dialog,
            text="✓ Toonami Channel Created!",
            font=("Helvetica", 16, "bold")
        ).pack(pady=20)

        ttk.Label(
            dialog,
            text="Your ComBreakDirect channel is ready to stream.",
            wraplength=400
        ).pack(pady=10)

        def open_webui_and_minimize():
            import webbrowser
            base_url = getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083')
            webbrowser.open(base_url)
            dialog.destroy()
            self.controller.minimize_to_background()

        ttk.Button(
            dialog,
            text=f"Open Web UI & Move to {_background_location()}",
            command=open_webui_and_minimize
        ).pack(pady=15)

    def add_flex(self):
        channel_number = self.channel_number_entry.get()
        flex_duration = self.flex_duration_entry.get()
        self.logic.add_flex(channel_number, flex_duration)


class Page8(ttk.Frame):
    """S.A.R.A. Database Diagnostics and Validation Page"""

    def __init__(self, parent, controller, logic):
        ttk.Frame.__init__(self, parent)
        self.controller = controller
        self.logic = logic

        # Subscribe to status updates
        self.logic.subscribe_to_updates('status_updates', self.update_status_label_handler)

        # Title
        title = ttk.Label(self, text="S.A.R.A. Database Diagnostics", font=("Helvetica", 24))
        title.pack(pady=(20, 10))
        controller.add_panic_button_to_label(title)

        # Description
        description = ttk.Label(
            self,
            text="Monitor your pipeline progress and validate data integrity",
            wraplength=520,
            justify="center",
        )
        description.pack(pady=(0, 20), padx=20)

        # Buttons frame
        button_frame = ttk.Frame(self)
        button_frame.pack(pady=10)

        self.validate_button = ttk.Button(
            button_frame,
            text="Run Full Validation",
            command=self.run_validation
        )
        self.validate_button.pack(side="left", padx=5)

        self.refresh_button = ttk.Button(
            button_frame,
            text="Refresh Status",
            command=self.refresh_status
        )
        self.refresh_button.pack(side="left", padx=5)

        self.copy_button = ttk.Button(
            button_frame,
            text="Copy All Results",
            command=self.copy_all_results
        )
        self.copy_button.pack(side="left", padx=5)

        # Store validation results for copying
        self.last_validation_results = None

        # Pipeline Status Section
        pipeline_frame = ttk.LabelFrame(self, text="Pipeline Status", padding=10)
        pipeline_frame.pack(pady=10, padx=20, fill="both", expand=True)

        self.pipeline_status_label = ttk.Label(
            pipeline_frame,
            text="Loading pipeline status...",
            justify="left"
        )
        self.pipeline_status_label.pack(pady=5, anchor="w")

        # Results display area
        results_frame = ttk.LabelFrame(self, text="Validation Results", padding=10)
        results_frame.pack(pady=10, padx=20, fill="both", expand=True)

        # Create text widget with scrollbar for results
        self.results_text = tk.Text(results_frame, wrap=tk.WORD, height=15, width=70)
        results_scrollbar = ttk.Scrollbar(results_frame, orient=tk.VERTICAL, command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)

        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Status label at bottom
        self.status_label = tk.Label(
            self,
            text="Status: Idle",
            foreground='darkgray',
            font=('Arial', 14, 'bold'),
            relief='flat'
        )
        self.status_label.pack(pady=10, padx=10, fill='x')

        # Back button
        back_button_frame = ttk.Frame(self)
        back_button_frame.pack(side="bottom", anchor="se", fill="x")

        self.go_back_button = ttk.Button(
            back_button_frame,
            text="Go Back",
            command=lambda: self.controller.show_frame("Page1")
        )
        self.go_back_button.pack(side="left", padx=5, pady=5)

        # Initialize status
        self.refresh_status()

    def update_status_label_handler(self, status):
        """Handler for status updates from the logic controller"""
        self.status_label.config(text=f"Status: {status}")

    def run_validation(self):
        """Run full database validation"""
        self.results_text.delete('1.0', tk.END)
        self.results_text.insert('1.0', "Running validation...\n\n")
        self.update_idletasks()

        # Disable button during validation
        self.validate_button.config(state='disabled', text="Validating...")

        def validation_thread():
            try:
                # Call the validation method from LogicController
                self.logic.validate_database()

                # Poll for results
                import time
                time.sleep(2)  # Wait for validation to start
                max_attempts = 300  # Allow up to 5 minutes for validation
                for _ in range(max_attempts):
                    results = self.logic.get_validation_results()
                    if results:
                        # Update UI on main thread
                        self.after(0, self.display_validation_results, results)
                        self.after(0, lambda: self.validate_button.config(state='normal', text="Run Full Validation"))
                        return
                    time.sleep(1)

                # Timeout
                self.after(0, lambda: self.results_text.insert(tk.END, "\n⚠️ Validation timed out before results were available\n"))
                self.after(0, lambda: self.validate_button.config(state='normal', text="Run Full Validation"))

            except Exception as e:
                self.after(0, lambda: self.results_text.insert(tk.END, f"\n❌ Validation error: {str(e)}\n"))
                self.after(0, lambda: self.validate_button.config(state='normal', text="Run Full Validation"))

        thread = threading.Thread(target=validation_thread, daemon=True)
        thread.start()

    def display_validation_results(self, results):
        """Display validation results in the text widget"""
        # Store results for copying
        self.last_validation_results = results

        self.results_text.delete('1.0', tk.END)

        if isinstance(results, dict):
            # Format the results
            self.results_text.insert('1.0', "=== S.A.R.A. Database Validation Results ===\n\n")

            # Summary
            if 'summary' in results:
                summary = results['summary']
                summary_text = summary.get('summary_text', 'Validation complete')
                critical = summary.get('critical_count', 0)
                errors = summary.get('error_count', 0)
                warnings = summary.get('warning_count', 0)
                info = summary.get('info_count', 0)
                completion = summary.get('completion_percentage')
                validation_pct = summary.get('validation_percentage')

                self.results_text.insert(tk.END, f"{summary_text}\n")
                if completion is not None:
                    self.results_text.insert(tk.END, f"Completed Steps: {summary.get('completed_steps', 0)}/{summary.get('total_steps', 0)} ({completion:.1f}%)\n")
                if validation_pct is not None:
                    self.results_text.insert(tk.END, f"Valid Steps: {summary.get('valid_steps', 0)}/{summary.get('total_steps', 0)} ({validation_pct:.1f}%)\n")
                self.results_text.insert(
                    tk.END,
                    f"Critical: {critical}  |  Errors: {errors}  |  Warnings: {warnings}  |  Info: {info}\n\n"
                )

            # Issues
            if 'issues' in results and results['issues']:
                self.results_text.insert(tk.END, "\n=== Issues Found ===\n\n")
                for issue in results['issues']:
                    level = issue.get('level', 'INFO')
                    message = issue.get('message', '')
                    self.results_text.insert(tk.END, f"[{level}] {message}\n")
        else:
            self.results_text.insert(tk.END, str(results))

    def copy_all_results(self):
        """Copy all validation results to clipboard"""
        if not self.last_validation_results:
            messagebox.showinfo("No Results", "No validation results to copy. Run validation first.")
            return

        try:
            # Format results as text
            text_output = self._format_results_as_text(self.last_validation_results)

            # Copy to clipboard using Tkinter's clipboard
            self.clipboard_clear()
            self.clipboard_append(text_output)
            self.update()  # Force clipboard update

            # Visual feedback
            original_text = self.copy_button.cget("text")
            self.copy_button.config(text="Copied!", state='disabled')

            # Reset after 2 seconds
            def reset_button():
                try:
                    self.copy_button.config(text=original_text, state='normal')
                except:
                    pass

            timer = threading.Timer(2.0, reset_button)
            timer.start()

            self.status_label.config(text="Status: Validation results copied to clipboard!")

        except Exception as e:
            messagebox.showerror("Copy Error", f"Error copying results: {str(e)}")

    def _format_results_as_text(self, results):
        """Format validation results as plain text - matches Absolution format exactly"""
        lines = []
        lines.append("=" * 80)
        lines.append("S.A.R.A. DATABASE VALIDATION RESULTS")
        lines.append("=" * 80)

        # Summary
        summary = results.get('summary', {})
        lines.append(f"\n{summary.get('summary_text', 'Validation complete')}")
        lines.append("")

        # Issues grouped by level
        issues = results.get('issues', [])

        if not issues:
            lines.append("✓ No issues found! Database is valid.")
        else:
            # Group by level
            issues_by_level = {'CRITICAL': [], 'ERROR': [], 'WARNING': [], 'INFO': []}
            for issue in issues:
                level = issue.get('level', 'INFO')
                issues_by_level[level].append(issue)

            # Display each level
            for level in ['CRITICAL', 'ERROR', 'WARNING', 'INFO']:
                level_issues = issues_by_level[level]
                if not level_issues:
                    continue

                lines.append(f"\n{level} ({len(level_issues)})")
                lines.append("-" * 80)

                for issue in level_issues:
                    step = issue.get('step', 'Unknown')
                    message = issue.get('message', '')
                    details = issue.get('details', '')
                    suggestion = issue.get('suggestion', '')

                    lines.append(f"[{step}] {message}")
                    if details:
                        # Handle multi-line details properly
                        if '\n' in details:
                            lines.append("  Details:")
                            for detail_line in details.split('\n'):
                                lines.append(f"    {detail_line}")
                        else:
                            lines.append(f"  Details: {details}")
                    if suggestion:
                        lines.append(f"  → {suggestion}")
                    lines.append("")  # Blank line between issues

        lines.append("\n" + "=" * 80)

        return "\n".join(lines)

    def refresh_status(self):
        """Refresh pipeline status display"""
        self.pipeline_status_label.config(text="Refreshing status...")
        self.update_idletasks()

        def refresh_thread():
            try:
                # Get pipeline status
                status_info = []
                status_info.append(f"Database: {config.DATABASE_PATH}")
                status_info.append(f"Platform: {self.logic._get_data('platform_type') or 'Not set'}")

                # Check if tables exist
                import sqlite3
                conn = sqlite3.connect(config.DATABASE_PATH)
                cursor = conn.cursor()
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
                tables = cursor.fetchall()
                conn.close()

                status_info.append(f"\nTotal tables: {len(tables)}")

                # Update label on main thread
                status_text = "\n".join(status_info)
                self.pipeline_status_label.config(text=status_text)

            except Exception as e:
                self.pipeline_status_label.config(text=f"Error refreshing status: {str(e)}")

        thread = threading.Thread(target=refresh_thread, daemon=True)
        thread.start()


class ErrorDisplay(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.pack(fill=tk.X, padx=5, pady=2)  # Changed to fill X and reduced padding
        self.is_visible = False
        
        # Create header frame with dismiss button
        self.header_frame = ttk.Frame(self)
        self.header_frame.pack(fill=tk.X, pady=(0, 2))
        
        self.error_label = ttk.Label(self.header_frame, text="Error Messages:", font=('TkDefaultFont', 10, 'bold'))
        self.error_label.pack(side=tk.LEFT)
        
        self.dismiss_button = ttk.Button(self.header_frame, text="✕", width=3, command=self.dismiss)
        self.dismiss_button.pack(side=tk.RIGHT)
        
        # Create text widget with scrollbar
        self.text_widget = tk.Text(self, wrap=tk.WORD, height=10)
        self.scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.text_widget.yview)
        self.text_widget.configure(yscrollcommand=self.scrollbar.set)
        
        # Pack widgets
        self.text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Configure tags for different error levels
        self.text_widget.tag_configure('CRITICAL', foreground='red', font=('TkDefaultFont', 10, 'bold'))
        self.text_widget.tag_configure('ERROR', foreground='red')
        self.text_widget.tag_configure('WARNING', foreground='orange')
        self.text_widget.tag_configure('INFO', foreground='blue')
        self.text_widget.tag_configure('details', foreground='gray')
        self.text_widget.tag_configure('suggestion', foreground='green')
        
        # Make text widget read-only
        self.text_widget.configure(state='disabled')
        
        # Hide by default
        self.pack_forget()
        self.is_visible = False
    
    def dismiss(self):
        """Hide the error display"""
        self.pack_forget()
        self.is_visible = False
    
    def show(self):
        """Show the error display"""
        if not self.is_visible:
            self.pack(fill=tk.X, padx=5, pady=2)
            self.is_visible = True
    
    def add_error(self, error_data: dict):
        """Add an error message to the display"""
        # Check if this is a clear action
        if error_data.get('action') == 'clear':
            self.clear()
            return
            
        # Show the error display
        self.show()
        
        self.text_widget.configure(state='normal')
        
        # Add timestamp
        timestamp = datetime.fromisoformat(error_data['timestamp']).strftime('%H:%M:%S')
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'details')
        
        # Add error message with appropriate tag
        self.text_widget.insert(tk.END, f"[{error_data['level']}] {error_data['source']}: {error_data['message']}\n",
                              error_data['level'])
        
        # Add details if present
        if error_data.get('details'):
            self.text_widget.insert(tk.END, f"Details: {error_data['details']}\n", 'details')
        
        # Add suggestion if present
        if error_data.get('suggestion'):
            self.text_widget.insert(tk.END, f"Suggestion: {error_data['suggestion']}\n", 'suggestion')
        
        # Add separator
        self.text_widget.insert(tk.END, "\n")
        
        # Scroll to bottom
        self.text_widget.see(tk.END)
        self.text_widget.configure(state='disabled')
    
    def clear(self):
        """Clear all error messages and hide the display"""
        self.text_widget.configure(state='normal')
        self.text_widget.delete(1.0, tk.END)
        self.text_widget.configure(state='disabled')
        self.dismiss()  # Use dismiss method instead of pack_forget

class MainApplication(tk.Tk):
    def __init__(self, *args, **kwargs):
        tk.Tk.__init__(self, *args, **kwargs)
        self.dark_mode = True
        self.set_theme()

        self.run_in_background = False

        container = ttk.Frame(self)
        container.pack(side="top", fill="both", expand=True)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.frames = {}
        self.logic = LogicController()
        self.navigation_locked = False
        self.navigation_lock_reason = None
        self.logic.subscribe_to_operation_state(self._handle_operation_state)

        for F in (Page1, PlexDetailsPage, Page2, Page3, Page4, Page5, Page6, Page7, Page8):
            page_name = F.__name__
            frame = F(parent=container, controller=self, logic=self.logic)
            self.frames[page_name] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        # Add error display at the bottom
        self.error_display = ErrorDisplay(self)

        # Subscribe to error messages
        self.logic.subscribe_to_error_messages(self.error_display.add_error)

        # Keep ComBreakDirect alive when background mode minimizes TOM.
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.show_frame("Page1")

    def set_theme(self):
        apply_theme(self, "dark" if self.dark_mode else "light")

    def toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self.set_theme()

    def _handle_operation_state(self, data):
        try:
            running = False
            operation = None
            if isinstance(data, dict):
                running = bool(data.get('running'))
                operation = data.get('operation')
            else:
                running = bool(data)
            self.set_navigation_locked(running, operation)
        except Exception as exc:
            print(f"Failed to handle operation state: {exc}")

    def set_navigation_locked(self, locked: bool, operation: str | None = None) -> None:
        self.navigation_locked = locked
        self.navigation_lock_reason = operation if locked else None

        state = tk.DISABLED if locked else tk.NORMAL
        for frame in self.frames.values():
            for attr in ('continue_button', 'go_back_button'):
                button = getattr(frame, attr, None)
                if button:
                    button.config(state=state)

        if locked:
            self.logic._broadcast_status_update(
                f"Navigation locked while {operation or 'an operation'} runs"
            )

    def show_frame(self, page_name):
        if getattr(self, 'navigation_locked', False):
            current = getattr(self, 'current_page', None)
            if current and page_name != current:
                self.logic._broadcast_status_update("Navigation locked while an operation is running")
                return
        frame = self.frames[page_name]
        frame.tkraise()
        platform_type = self.logic._get_data("platform_type") or "dizquetv"

        frame_descriptions = {
            "Page1": "Choose Platform - Plot Your Course",
            "PlexDetailsPage": "Login to Plex - Welcome to the Absolution",
            "Page2": "Enter Details - A Little Detour",
            "Page3": "Select Folders - Deploy the Clydes",
            "Page4": "Prepare Content - Intruder Alert",
            "Page5": f"Commercial Breaker - {config.network} Will Be Right Back",
            "Page6": f"Create your {config.network} Channel - All aboard the Absolution",
            "Page7": f"Let's Make Another Channel! - {config.network}'s Back Bitches",
            "Page8": "S.A.R.A. Database Diagnostics - System Status",
        }

        default_steps = {
            "Page1": 1,
            "PlexDetailsPage": 2,
            "Page2": 2,
            "Page3": 3,
            "Page4": 4,
            "Page5": 5,
            "Page6": 6,
            "Page7": 7,
            "Page8": "",  # Hidden page, no step number
        }

        cbdirect_steps = {
            "Page1": 1,
            "Page3": 2,
            "Page4": 3,
            "Page5": 4,
            "Page6": 5,
            "Page7": 6,
            "Page8": "",  # Hidden page, no step number
        }

        step_map = cbdirect_steps if platform_type == 'combreakdirect' else default_steps
        step_number = step_map.get(page_name, default_steps.get(page_name, 1))
        title_suffix = frame_descriptions.get(page_name, page_name)
        self.title(f"Step {step_number} - {title_suffix}")
        self.current_page = page_name
        if hasattr(frame, 'refresh_platform_fields'):
            frame.refresh_platform_fields()

    def add_panic_button_to_label(self, label_widget):
        """Add hidden panic button functionality to a label: click 5 times to open diagnostics"""
        import time

        # Store click tracking on the label widget itself
        label_widget._panic_click_count = 0
        label_widget._panic_last_click = 0

        def on_panic_click(event):
            current_time = time.time()

            # Reset if more than 2 seconds since last click
            if current_time - label_widget._panic_last_click > 2.0:
                label_widget._panic_click_count = 0

            label_widget._panic_click_count += 1
            label_widget._panic_last_click = current_time

            # Navigate to diagnostics on 5th click
            if label_widget._panic_click_count >= 5:
                label_widget._panic_click_count = 0
                self.show_frame("Page8")

        label_widget.bind("<Button-1>", on_panic_click)

    def show_window(self):
        """Restore TOM from the platform taskbar or Dock."""
        self.deiconify()
        self.lift()
        self.focus_force()

    def open_webui(self):
        """Open the ComBreakDirect Web UI in the default browser."""
        import webbrowser
        base_url = getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083')
        webbrowser.open(base_url)

    def minimize_to_background(self):
        """Keep ComBreakDirect alive while minimizing TOM visibly."""
        self.iconify()

    def quit_app(self):
        """Quit the application completely and stop worker descendants."""
        self.logic.close()
        terminate_descendant_processes()
        self.quit()
        self.destroy()

    def on_closing(self):
        """Handle window close event"""
        # Check if ComBreakDirect is selected and background mode is enabled
        platform_type = self.logic._get_data("platform_type")
        page1_frame = self.frames.get("Page1")

        if (platform_type == "combreakdirect" and
            page1_frame and
            hasattr(page1_frame, 'cbd_background_var') and
            page1_frame.cbd_background_var.get() and
            page1_frame.cbd_server_running):
            # Keep the server alive and leave a visible restore target.
            self.minimize_to_background()
        else:
            # Normal quit
            self.quit_app()

    def go_back(self):
        """Navigate to the previous page in the wizard."""
        if getattr(self, 'navigation_locked', False):
            self.logic._broadcast_status_update("Navigation locked while an operation is running")
            return
        # Define the previous page mapping
        previous_page_mapping = {
            'PlexDetailsPage': 'Page1',
            'Page2': 'PlexDetailsPage',
            'Page3': 'PlexDetailsPage',
            'Page4': 'Page3',
            'Page5': 'Page4',
            'Page6': 'Page5',
            'Page7': 'Page6'
        }

        current = getattr(self, 'current_page', None)
        if current and current in previous_page_mapping:
            previous_page = previous_page_mapping[current]
            if current == 'Page3':
                platform_type = self.logic._get_data('platform_type')
                if platform_type == 'combreakdirect':
                    previous_page = 'Page1'
            self.show_frame(previous_page)


def main():
    app = MainApplication()
    try:
        app.iconbitmap(config.icon_path)
    except Exception as ex:
        print(f'Error showing icon: {ex!r}')
    app.mainloop()


if __name__ == "__main__":
    main()
