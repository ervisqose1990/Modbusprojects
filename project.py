import threading, time, sys, os, ipaddress, socket, subprocess, shutil
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText

# -------- High DPI (Windows) ----------
if sys.platform.startswith("win"):
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

# -------- pymodbus (kompat) ----------
from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

APP_TITLE = "Modbus Controller — made by M3ch4tr0n"
DEFAULT_STYLE = "clam"


class ModbusGUI:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)

        self.client = None
        self.worker = None
        self.stop_flag = threading.Event()       # për operacione Modbus (write/loop)
        self.stop_flag_scan = threading.Event()  # për skanim Discovery
        self.default_unit = 1

        self.logo_img = None
        self._load_logo()

        self.style = ttk.Style()
        try:
            self.style.theme_use(DEFAULT_STYLE)
        except Exception:
            pass

        # Dark theme
        self.style.configure("TFrame", background="#0f172a")
        self.style.configure("TLabelframe", background="#0f172a", foreground="#e2e8f0")
        self.style.configure("TLabelframe.Label", background="#0f172a", foreground="#93c5fd")
        self.style.configure("TLabel", background="#0f172a", foreground="#e2e8f0")
        self.style.configure("Subtle.TLabel", background="#0f172a", foreground="#94a3b8")
        self.style.configure("Header.TLabel", background="#0b1220", foreground="#93c5fd", font=("Segoe UI Semibold", 16))
        self.style.configure("Status.TLabel", background="#0b1220", foreground="#94a3b8")
        self.style.configure("TButton", padding=8)
        self.style.configure("Accent.TButton", padding=10, font=("Segoe UI", 10, "bold"))
        self.style.configure("card.TLabelframe", background="#111827", foreground="#e2e8f0")
        self.style.configure("card.TLabelframe.Label", background="#111827", foreground="#93c5fd")
        self.style.configure("TNotebook.Tab", padding=[12, 6], font=("Segoe UI", 10))

        self._build_ui()
        self._set_disconnected_state()

    # ---------------- Logo/Icon ----------------
    def _load_logo(self):
        base_dir = getattr(sys, "_MEIPASS", os.path.abspath(os.path.dirname(__file__)))
        icon_path = os.path.join(base_dir, "logo.ico")
        png_path = os.path.join(base_dir, "logo.png")
        if sys.platform.startswith("win") and os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except Exception:
                pass
        if os.path.exists(png_path):
            try:
                self.logo_img = tk.PhotoImage(file=png_path)
            except Exception:
                self.logo_img = None

    # ---------------- UI ----------------
    def _build_ui(self):
        self.root.configure(bg="#0b1220")
        self.root.geometry("1100x780")

        header = ttk.Frame(self.root, style="TFrame", padding=(16, 12))
        header.pack(side="top", fill="x")
        left_h = ttk.Frame(header, style="TFrame")
        left_h.pack(side="left", anchor="w")
        if self.logo_img:
            ttk.Label(left_h, image=self.logo_img, style="TLabel").pack(side="left", padx=(0, 12))
        ttk.Label(left_h, text="Modbus Controller", style="Header.TLabel").pack(side="left", anchor="w")
        ttk.Label(header, text="made by M3ch4tr0n", style="Subtle.TLabel").pack(side="right", anchor="e")

        content = ttk.Frame(self.root, style="TFrame")
        content.pack(fill="both", expand=True, padx=12, pady=12)

        # Connection card
        left_col = ttk.Labelframe(content, text="Connection", style="card.TLabelframe", padding=(12, 10))
        left_col.pack(side="left", fill="y", padx=(0, 10))

        self.ip_var = tk.StringVar(value="127.0.0.1")
        self.port_var = tk.StringVar(value="502")
        self.unit_var = tk.StringVar(value="1")

        r = 0
        ttk.Label(left_col, text="PLC IP:", style="TLabel").grid(row=r, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(left_col, textvariable=self.ip_var, width=18).grid(row=r, column=1, sticky="w", padx=6, pady=6); r += 1
        ttk.Label(left_col, text="Port:", style="TLabel").grid(row=r, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(left_col, textvariable=self.port_var, width=10).grid(row=r, column=1, sticky="w", padx=6, pady=6); r += 1
        ttk.Label(left_col, text="Unit ID:", style="TLabel").grid(row=r, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(left_col, textvariable=self.unit_var, width=10).grid(row=r, column=1, sticky="w", padx=6, pady=6); r += 1
        self.btn_connect = ttk.Button(left_col, text="Connect", style="Accent.TButton", command=self.connect)
        self.btn_disconnect = ttk.Button(left_col, text="Disconnect", command=self.disconnect)
        self.btn_connect.grid(row=r, column=0, padx=6, pady=(12, 6), sticky="ew")
        self.btn_disconnect.grid(row=r, column=1, padx=6, pady=(12, 6), sticky="ew")

        # Tabs
        right = ttk.Frame(content, style="TFrame")
        right.pack(side="left", fill="both", expand=True)
        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True)

        # --------- Discovery TAB ----------
        tab_disc = ttk.Frame(self.nb, style="TFrame"); self.nb.add(tab_disc, text="Discovery")
        disc_card = ttk.Labelframe(tab_disc, text="Find PLC (TCP/502)", style="card.TLabelframe")
        disc_card.pack(fill="x", padx=10, pady=10)

        self.scan_target = tk.StringVar(value="192.168.0.0/24")
        self.scan_port = tk.StringVar(value="502")
        ttk.Label(disc_card, text="Target (CIDR/Range):").grid(row=0, column=0, sticky="e", padx=6, pady=8)
        ttk.Entry(disc_card, textvariable=self.scan_target, width=28).grid(row=0, column=1, sticky="w", padx=6, pady=8)
        ttk.Label(disc_card, text="Port:").grid(row=0, column=2, sticky="e", padx=6, pady=8)
        ttk.Entry(disc_card, textvariable=self.scan_port, width=10).grid(row=0, column=3, sticky="w", padx=6, pady=8)

        self.btn_scan = ttk.Button(disc_card, text="Scan", style="Accent.TButton", command=self.on_scan)
        self.btn_scan_stop = ttk.Button(disc_card, text="Stop Scan", command=self.stop_scan)
        self.btn_scan.grid(row=0, column=4, padx=8, pady=8)
        self.btn_scan_stop.grid(row=0, column=5, padx=8, pady=8)

        self.scan_results = tk.Listbox(tab_disc, height=8)
        self.scan_results.pack(fill="x", padx=16, pady=(0, 8))
        ttk.Button(tab_disc, text="Use Selected as PLC IP", command=self.use_selected_scan)\
            .pack(padx=16, pady=(0, 10), anchor="e")

        # Probe units
        probe = ttk.Labelframe(tab_disc, text="Probe Unit IDs", style="card.TLabelframe"); probe.pack(fill="x", padx=10, pady=10)
        self.probe_start = tk.StringVar(value="1"); self.probe_end = tk.StringVar(value="10")
        ttk.Label(probe, text="Start:").grid(row=0, column=0, sticky="e", padx=6, pady=8)
        ttk.Entry(probe, textvariable=self.probe_start, width=10).grid(row=0, column=1, sticky="w")
        ttk.Label(probe, text="End:").grid(row=0, column=2, sticky="e", padx=6)
        ttk.Entry(probe, textvariable=self.probe_end, width=10).grid(row=0, column=3, sticky="w")
        ttk.Button(probe, text="Probe", command=self.on_probe_units).grid(row=0, column=4, padx=8)
        self.probe_output = tk.StringVar(value="")
        ttk.Label(probe, textvariable=self.probe_output, style="Subtle.TLabel")\
            .grid(row=1, column=0, columnspan=5, sticky="w", padx=6, pady=(0, 8))

        # --------- Read TAB ----------
        tab_read = ttk.Frame(self.nb, style="TFrame"); self.nb.add(tab_read, text="Read")
        card_r = ttk.Labelframe(tab_read, text="Read Coils", style="card.TLabelframe"); card_r.pack(fill="x", padx=10, pady=10)
        self.read_start = tk.StringVar(value="0"); self.read_count = tk.StringVar(value="64")
        ttk.Label(card_r, text="Start Addr:").grid(row=0, column=0, sticky="e", padx=6, pady=8)
        ttk.Entry(card_r, textvariable=self.read_start, width=12).grid(row=0, column=1, sticky="w")
        ttk.Label(card_r, text="Count:").grid(row=0, column=2, sticky="e", padx=6)
        ttk.Entry(card_r, textvariable=self.read_count, width=12).grid(row=0, column=3, sticky="w")
        self.btn_read = ttk.Button(card_r, text="Read Coils (Range)", style="Accent.TButton", command=self.on_read_range)
        self.btn_read.grid(row=0, column=4, padx=8, pady=8)

        # --------- Write TAB ----------
        tab_write = ttk.Frame(self.nb, style="TFrame"); self.nb.add(tab_write, text="Write")
        card_w = ttk.Labelframe(tab_write, text="Write Single Coil", style="card.TLabelframe"); card_w.pack(fill="x", padx=10, pady=10)
        self.w_addr = tk.StringVar(value="0"); self.w_val = tk.StringVar(value="OFF")
        ttk.Label(card_w, text="Address:").grid(row=0, column=0, sticky="e", padx=6, pady=8)
        ttk.Entry(card_w, textvariable=self.w_addr, width=12).grid(row=0, column=1, sticky="w")
        ttk.Label(card_w, text="Value:").grid(row=0, column=2, sticky="e", padx=6)
        val_combo = ttk.Combobox(card_w, textvariable=self.w_val, values=["OFF", "ON"], width=10, state="readonly")
        val_combo.grid(row=0, column=3, sticky="w"); val_combo.current(0)
        self.btn_write = ttk.Button(card_w, text="Write Coil", style="Accent.TButton", command=self.on_write_single)
        self.btn_write.grid(row=0, column=4, padx=8, pady=8)

        # --------- Bruteforce TAB ----------
        tab_bf = ttk.Frame(self.nb, style="TFrame"); self.nb.add(tab_bf, text="Bruteforce")
        card_b = ttk.Labelframe(tab_bf, text="Bruteforce Coils (authorized labs only!)", style="card.TLabelframe")
        card_b.pack(fill="x", padx=10, pady=10)
        self.b_start = tk.StringVar(value="0"); self.b_end = tk.StringVar(value="255"); self.b_delay = tk.StringVar(value="20")
        self.safety_var = tk.BooleanVar(value=False)
        ttk.Label(card_b, text="Start Addr:").grid(row=0, column=0, sticky="e", padx=6, pady=8)
        ttk.Entry(card_b, textvariable=self.b_start, width=12).grid(row=0, column=1, sticky="w")
        ttk.Label(card_b, text="End Addr:").grid(row=0, column=2, sticky="e", padx=6)
        ttk.Entry(card_b, textvariable=self.b_end, width=12).grid(row=0, column=3, sticky="w")
        ttk.Label(card_b, text="Delay (ms):").grid(row=0, column=4, sticky="e", padx=6)
        ttk.Entry(card_b, textvariable=self.b_delay, width=12).grid(row=0, column=5, sticky="w")
        ttk.Checkbutton(card_b, text="I am authorized to control this PLC", variable=self.safety_var)\
            .grid(row=1, column=0, columnspan=3, sticky="w", padx=6, pady=6)
        self.btn_bf_off = ttk.Button(card_b, text="Start Bruteforce OFF", style="Accent.TButton",
                                     command=lambda: self.on_bruteforce(False))
        self.btn_bf_on  = ttk.Button(card_b, text="Start Bruteforce ON", style="Accent.TButton",
                                     command=lambda: self.on_bruteforce(True))
        self.btn_bf_all_on = ttk.Button(card_b, text="Bruteforce ON ALL", command=self.on_bruteforce_all_on)
        self.btn_stop = ttk.Button(card_b, text="Stop", command=self.request_stop)
        self.btn_bf_off.grid(row=1, column=3, padx=8, pady=8, sticky="e")
        self.btn_bf_on.grid(row=1, column=4, padx=8, pady=8, sticky="w")
        self.btn_bf_all_on.grid(row=1, column=5, padx=8, pady=8, sticky="w")
        self.btn_stop.grid(row=1, column=6, padx=8, pady=8, sticky="w")

        # Log
        log_card = ttk.Labelframe(right, text="Log", style="card.TLabelframe")
        log_card.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.log = ScrolledText(log_card, width=100, height=14, state="disabled",
                                bg="#0b1220", fg="#e2e8f0", insertbackground="#e2e8f0")
        self.log.pack(fill="both", expand=True, padx=8, pady=8)

        # Status
        status = ttk.Frame(self.root, style="TFrame", padding=(10, 6))
        status.pack(side="bottom", fill="x")
        self.progress = ttk.Progressbar(status, mode="indeterminate"); self.progress.pack(side="right", padx=8)
        self.status_lbl = ttk.Label(status, text="Disconnected", style="Status.TLabel"); self.status_lbl.pack(side="left")

    # ---------------- Helpers ----------------
    def log_msg(self, msg):
        self.log.configure(state="normal"); self.log.insert(tk.END, msg + "\n"); self.log.see(tk.END); self.log.configure(state="disabled")
    def set_status(self, text): self.status_lbl.configure(text=text)
    def request_stop(self): self.stop_flag.set()
    def stop_scan(self): self.stop_flag_scan.set()

    # ---------------- Connection ----------------
    def connect(self):
        try:
            host = self.ip_var.get().strip()
            port = int(self.port_var.get().strip())
            self.default_unit = int(self.unit_var.get().strip() or "1")

            # Mos përdor unit_id në konstruktor (jo i suportuar në disa versione)
            self.client = ModbusTcpClient(host=host, port=port, timeout=3.0)
            # Vendose si atribut nëse ekziston:
            try:
                setattr(self.client, "unit_id", self.default_unit)
            except Exception:
                pass

            if self.client.connect():
                self.log_msg(f"[+] Connected to {host}:{port} (default unit {self.default_unit})")
                self.set_status(f"Connected: {host}:{port} (unit {self.default_unit})")
                self._set_connected_state()
            else:
                self.client = None
                messagebox.showerror("Connection Failed", "Could not connect to target.")
                self.set_status("Connection failed")
        except Exception as e:
            self.client = None
            messagebox.showerror("Error", str(e))
            self.set_status("Error on connect")

    def disconnect(self):
        try:
            if self.client:
                self.client.close()
                self.log_msg("[*] Disconnected.")
        except Exception as e:
            self.log_msg(f"[!] Disconnect error: {e}")
        finally:
            self.client = None
            self._set_disconnected_state()
            self.set_status("Disconnected")

    def _set_connected_state(self):
        self.btn_connect.configure(state="disabled"); self.btn_disconnect.configure(state="normal")
        for n in ("btn_read","btn_write","btn_bf_off","btn_bf_on","btn_bf_all_on","btn_stop"):
            getattr(self, n).configure(state="normal")

    def _set_disconnected_state(self):
        self.btn_connect.configure(state="normal"); self.btn_disconnect.configure(state="disabled")
        for n in ("btn_read","btn_write","btn_bf_off","btn_bf_on","btn_bf_all_on","btn_stop"):
            try:
                getattr(self, n).configure(state="disabled")
            except Exception:
                pass

    # ------------- pymodbus wrappers (kompatibilitet) -------------
    def _read_coils(self, start, count, unit):
        """
        Compatible across pymodbus variants:
        - some expect (address, count, unit=...)
        - others expect (address, unit=..., count=...)  # count only as keyword
        - some ignore 'unit' kw; then we set client.unit_id and call without it
        """
        # 1) classic: count positional + unit kw
        try:
            return self.client.read_coils(start, count, unit=unit)
        except TypeError:
            pass

        # 2) count only as keyword
        try:
            return self.client.read_coils(start, count=count, unit=unit)
        except TypeError:
            pass

        # 3) no 'unit' kw supported → set attribute then call
        try:
            setattr(self.client, "unit_id", unit)
        except Exception:
            pass

        # 3a) count positional
        try:
            return self.client.read_coils(start, count)
        except TypeError:
            pass

        # 3b) count keyword
        return self.client.read_coils(start, count=count)

    def _write_coil(self, addr, value, unit):
        # Try with unit kw first
        try:
            return self.client.write_coil(addr, value, unit=unit)
        except TypeError:
            pass

        # Fall back to setting unit_id attr and calling without kw
        try:
            setattr(self.client, "unit_id", unit)
        except Exception:
            pass
        return self.client.write_coil(addr, value)

    # ---------------- Actions ----------------
    def on_read_range(self):
        if not self.client:
            return
        try:
            start = int(self.read_start.get()); count = int(self.read_count.get())
            if not (1 <= count <= 2000):
                raise ValueError("Count must be 1..2000")
        except ValueError as e:
            messagebox.showerror("Invalid Input", str(e)); return

        def job():
            try:
                self.log_msg(f"[*] Reading coils start={start} count={count} (unit {self.default_unit})")
                rr = self._read_coils(start, count, self.default_unit)
                if rr.isError():
                    self.log_msg(f"[!] Read error: {rr}")
                else:
                    vals = rr.bits[:count]
                    line = []
                    for i, v in enumerate(vals):
                        line.append(f"{start+i}:{1 if v else 0}")
                        if (i + 1) % 16 == 0:
                            self.log_msg(" ".join(line)); line = []
                    if line:
                        self.log_msg(" ".join(line))
                self.log_msg("[+] Read done.")
            except Exception as e:
                self.log_msg(f"[!] Error: {e}")
        self._spawn_worker(job)

    def on_write_single(self):
        if not self.client:
            return
        try:
            addr = int(self.w_addr.get()); val = (self.w_val.get().upper() == "ON")
        except ValueError:
            messagebox.showerror("Invalid Input", "Address must be an integer."); return

        def job():
            try:
                self.log_msg(f"[*] Writing coil {addr} -> {'ON' if val else 'OFF'} (unit {self.default_unit})")
                rr = self._write_coil(addr, val, self.default_unit)
                self.log_msg("[+] Write OK." if not rr.isError() else f"[!] Write error: {rr}")
            except Exception as e:
                self.log_msg(f"[!] Error: {e}")
        self._spawn_worker(job)

    def on_bruteforce(self, on_value: bool):
        if not self.client:
            return
        if not self.safety_var.get():
            messagebox.showwarning("Authorization Required", "Tick the authorization checkbox."); return
        try:
            start = int(self.b_start.get()); end = int(self.b_end.get()); delay = max(0, int(self.b_delay.get()))
            if end < start:
                raise ValueError("End must be >= Start.")
        except ValueError as e:
            messagebox.showerror("Invalid Input", str(e)); return

        action = "ON" if on_value else "OFF"
        if not messagebox.askyesno(f"Confirm Bruteforce {action}",
                                   f"Write {action} coils [{start}..{end}] ?\nUse only in authorized labs."):
            return

        def job():
            self.stop_flag.clear()
            total = (end - start + 1)
            self.log_msg(f"[!] Bruteforce {action} starting: {start}-{end} (total {total}) unit={self.default_unit}")
            try:
                for addr in range(start, end + 1):
                    if self.stop_flag.is_set():
                        self.log_msg("[*] Stopped by user."); return
                    rr = self._write_coil(addr, on_value, self.default_unit)
                    self.log_msg(f"[+] {action} {addr}" if not rr.isError() else f"[!] Err at {addr}: {rr}")
                    time.sleep(delay / 1000.0)
                self.log_msg("[✓] Bruteforce finished.")
            except Exception as e:
                self.log_msg(f"[!] Error: {e}")
        self._spawn_worker(job)

    def on_bruteforce_all_on(self):
        # Shfrytëzon range-in Start/End aktual dhe ndez gjithçka
        self.on_bruteforce(True)

    # ---------------- Discovery ----------------
    def on_scan(self):
        target = self.scan_target.get().strip()
        try:
            port = int(self.scan_port.get().strip())
        except Exception:
            messagebox.showerror("Invalid Input", "Port must be integer."); return

        def job():
            self.stop_flag_scan.clear()
            self.scan_results.delete(0, tk.END)
            self.log_msg(f"[*] Scanning {target} port {port} ...")
            found = set()

            # Prefer nmap
            nmap_path = shutil.which("nmap")
            if nmap_path:
                try:
                    cmd = [nmap_path, "-Pn", "-n", "-p", str(port), "--open", target]
                    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    for line in iter(proc.stdout.readline, ''):
                        if self.stop_flag_scan.is_set():
                            try:
                                proc.terminate()
                            except Exception:
                                pass
                            break
                        if line.startswith("Nmap scan report for "):
                            ip = line.split()[-1]; found.add(ip)
                    try:
                        proc.wait(timeout=5)
                    except Exception:
                        pass
                except Exception as e:
                    self.log_msg(f"[!] nmap failed: {e}")

            # Fallback socket scan (CIDR vetëm)
            if not found and not self.stop_flag_scan.is_set():
                try:
                    net = list(ipaddress.ip_network(target, strict=False).hosts())
                    for ip in net:
                        if self.stop_flag_scan.is_set():
                            break
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(0.3)
                        try:
                            if s.connect_ex((str(ip), port)) == 0:
                                found.add(str(ip))
                                self.log_msg(f"[+] Open: {ip}:{port}")
                        finally:
                            s.close()
                except Exception as e:
                    self.log_msg(f"[!] Fallback scan error: {e}")

            if self.stop_flag_scan.is_set():
                self.log_msg("[*] Scan stopped by user.")
            elif not found:
                self.log_msg("[!] No hosts with port open found.")
            else:
                for ip in sorted(found):
                    self.scan_results.insert(tk.END, ip)
                self.log_msg(f"[+] Found {len(found)} host(s) with port {port} open.")
        self._spawn_worker(job)

    def use_selected_scan(self):
        try:
            sel = self.scan_results.get(self.scan_results.curselection())
            self.ip_var.set(sel); self.log_msg(f"[*] Selected target set to {sel}")
        except Exception:
            messagebox.showinfo("Select host", "Please select an IP from results.")

    def on_probe_units(self):
        if not self.client:
            messagebox.showinfo("Not connected", "Connect first."); return
        try:
            start = int(self.probe_start.get()); end = int(self.probe_end.get())
            if end < start:
                raise ValueError("End must be >= Start.")
        except ValueError as e:
            messagebox.showerror("Invalid Input", str(e)); return

        def job():
            ok_units = []
            self.log_msg(f"[*] Probing unit IDs {start}-{end} (read coil 0)")
            try:
                for u in range(start, end + 1):
                    rr = self._read_coils(0, 1, u)
                    if rr and not rr.isError():
                        ok_units.append(u)
                    if self.stop_flag.is_set():
                        break
                    time.sleep(0.02)
            except Exception as e:
                self.log_msg(f"[!] Probe error: {e}")
            if ok_units:
                self.unit_var.set(str(ok_units[0])); self.default_unit = ok_units[0]
            txt = "Responsive units: " + (", ".join(map(str, ok_units)) if ok_units else "none")
            self.probe_output.set(txt); self.log_msg("[+] " + txt)
        self._spawn_worker(job)

    # ---------------- Worker ----------------
    def _spawn_worker(self, target):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "Another operation is running. Please wait or press Stop.")
            return
        self.progress.start(12)
        def wrap():
            try:
                target()
            finally:
                self.progress.stop()
        self.worker = threading.Thread(target=wrap, daemon=True); self.worker.start()


def main():
    root = tk.Tk()
    app = ModbusGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
