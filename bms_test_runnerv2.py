import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import minimalmodbus
import os, csv, time, logging, sys, serial

# ---------- Logging ----------
logging.basicConfig()
log = logging.getLogger("minimalmodbus")
log.setLevel(logging.INFO)

# ---------- Default Settings ----------
DEFAULT_SETTINGS = """\
usb serial port=COM1
baud rate=19200
bytesize=8
parity=even
stopbits=1
resonse timeout(ms)=1000
delay_between_polls(ms)=100
run_type=continuous
delay_before_check(s)=5
slave_id=1
"""

stop_flag = False  # Global flag to stop the test


# ---------- File Helpers ----------
def resource_path(relative_path):
    """Return path to resource for both .py and .exe builds"""
    if getattr(sys, "frozen", False):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


def ensure_setting_file():
    exe_dir = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else __file__)
    settings_path = os.path.join(exe_dir, "setting.txt")
    if not os.path.exists(settings_path):
        with open(settings_path, "w") as f:
            f.write(DEFAULT_SETTINGS)
    return settings_path


# ---------- Read/Write Settings ----------
def read_settings(file_path):
    settings = {}
    with open(file_path, "r") as f:
        for line in f:
            if "=" in line:
                key, value = line.split("=", 1)
                settings[key.strip().lower()] = value.strip()
    return settings


def save_settings(file_path, settings_dict):
    with open(file_path, "w") as f:
        for k, v in settings_dict.items():
            f.write(f"{k}={v}\n")


# ---------- Read Config ----------
def read_config(file_path):
    register_configs = []
    with open(file_path, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        run_columns = [h for h in reader.fieldnames if h.upper().startswith("RUN")]
        for row in reader:
            reg = row["ModbusRegister"].strip()
            if not reg.isdigit():
                continue
            register_configs.append(
                {
                    "register": int(reg),
                    "description": row["Description"].strip(),
                    "read_write": row["Read/Write"].strip().upper(),
                    "runs": {col: int(row[col]) for col in run_columns if row[col].isdigit()},
                }
            )
    return register_configs


# ---------- Run Test ----------
def run_test(log_box, config_path, settings):
    global stop_flag
    stop_flag = False
    try:
        conn = {
            "port": settings.get("usb serial port", "COM1"),
            "baudrate": int(settings.get("baud rate", 9600)),
            "bytesize": int(settings.get("bytesize", 8)),
            "parity": settings.get("parity", "even").upper(),
            "stopbits": int(settings.get("stopbits", 1)),
            "timeout": int(settings.get("resonse timeout(ms)", 1000)) / 1000.0,
            "poll_delay": int(settings.get("delay_between_polls(ms)", 100)) / 1000.0,
            "run_type": settings.get("run_type", "continuous").lower(),
            "delay_before_check": int(settings.get("delay_before_check(s)", 5)),
            "slave_id": int(settings.get("slave_id", 1)),
        }

        # Create Modbus client
        client = minimalmodbus.Instrument(conn["port"], conn["slave_id"])
        client.serial.baudrate = conn["baudrate"]
        client.serial.bytesize = conn["bytesize"]

        parity_map = {"E": serial.PARITY_EVEN, "O": serial.PARITY_ODD, "N": serial.PARITY_NONE}
        client.serial.parity = parity_map.get(conn["parity"][0].upper(), serial.PARITY_EVEN)

        client.serial.stopbits = conn["stopbits"]
        client.serial.timeout = conn["timeout"]
        client.mode = minimalmodbus.MODE_RTU

        cfgs = read_config(config_path)

        log_box.insert(tk.END, f"🔌 Connected to {conn['port']} @ {conn['baudrate']} baud\n")
        log_box.insert(tk.END, f"⚙️ Slave ID: {conn['slave_id']}, Parity: {conn['parity']}, Stop bits: {conn['stopbits']}\n")
        log_box.see(tk.END)

        run_cols = sorted(set(col for c in cfgs for col in c["runs"].keys()))

        for run in run_cols:
            if stop_flag:
                log_box.insert(tk.END, "\n⛔ Test stopped by user.\n")
                break

            log_box.insert(tk.END, f"\n🚀 Starting {run}\n")
            log_box.see(tk.END)

            # Write Phase
            for c in cfgs:
                if stop_flag:
                    break
                try:
                    if "R/W" in c["read_write"] and run in c["runs"]:
                        val = c["runs"][run]
                        client.write_register(c["register"], val)
                        log_box.insert(tk.END, f"✅ Wrote {val} to Reg {c['register']} ({c['description']})\n")
                except Exception as e:
                    log_box.insert(tk.END, f"❌ Write Error Reg {c['register']}: {e}\n")
                log_box.see(tk.END)
                time.sleep(conn["poll_delay"])

            # Delay before reading
            log_box.insert(tk.END, f"⏳ Waiting {conn['delay_before_check']} seconds before reading...\n")
            log_box.see(tk.END)
            time.sleep(conn["delay_before_check"])

            # Read Phase
            for c in cfgs:
                if stop_flag:
                    break
                try:
                    read_val = client.read_register(c["register"])
                    log_box.insert(tk.END, f"📖 Reg {c['register']} ({c['description']}) = {read_val}\n")
                    if run in c["runs"] and read_val == c["runs"][run]:
                        log_box.insert(tk.END, f"✅ Match for {run}\n")
                    elif run in c["runs"]:
                        log_box.insert(tk.END, f"❌ Mismatch: got {read_val}, expected {c['runs'][run]}\n")
                except Exception as e:
                    log_box.insert(tk.END, f"❌ Read Error Reg {c['register']}: {e}\n")
                log_box.see(tk.END)
                log_box.update()
                time.sleep(conn["poll_delay"])

        log_box.insert(tk.END, "\n🏁 Test Complete.\n")
        client.serial.close()

    except Exception as e:
        messagebox.showerror("Error", str(e))


# ---------- UI ----------
def start_ui():
    global stop_flag

    root = tk.Tk()
    root.title("BMS Regression Testing Tool")
    root.geometry("780x580")

    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True)

    # ========== TAB 1: MAIN ==========
    main_tab = ttk.Frame(notebook)
    notebook.add(main_tab, text="Main Test")

    config_var = tk.StringVar()
    log_box = scrolledtext.ScrolledText(main_tab, width=90, height=25)

    def browse_config():
        config_var.set(filedialog.askopenfilename(title="Select config.csv", filetypes=[("CSV Files", "*.csv")]))

    tk.Label(main_tab, text="Select Config File:", font=("Segoe UI", 10, "bold")).pack(pady=5)
    frame = tk.Frame(main_tab)
    frame.pack(pady=5)
    tk.Button(frame, text="Browse", command=browse_config).grid(row=0, column=0, padx=5)
    tk.Entry(frame, textvariable=config_var, width=55).grid(row=0, column=1)

    tk.Frame(main_tab, height=2, bg="gray").pack(fill="x", pady=5)
    log_box.pack(pady=10)

    settings_path = ensure_setting_file()

    def start_test_thread():
        if not config_var.get():
            messagebox.showwarning("Missing File", "Please select config.csv first.")
            return
        settings = read_settings(settings_path)
        threading.Thread(target=run_test, args=(log_box, config_var.get(), settings), daemon=True).start()

    def stop_test():
        global stop_flag
        stop_flag = True

    control_frame = tk.Frame(main_tab)
    control_frame.pack(pady=5)
    tk.Button(control_frame, text="▶ Start Test", bg="#4CAF50", fg="white", font=("Segoe UI", 10, "bold"),
              command=start_test_thread).grid(row=0, column=0, padx=5)
    tk.Button(control_frame, text="⛔ Stop Test", bg="#E53935", fg="white", font=("Segoe UI", 10, "bold"),
              command=stop_test).grid(row=0, column=1, padx=5)

    # ========== TAB 2: SETTINGS ==========
    settings_tab = ttk.Frame(notebook)
    notebook.add(settings_tab, text="Settings")

    settings_dict = read_settings(settings_path)

    tk.Label(settings_tab, text="Edit Modbus Settings", font=("Segoe UI", 12, "bold")).pack(pady=5)
    settings_frame = tk.Frame(settings_tab)
    settings_frame.pack(pady=10)

    entries = {}
    row = 0
    for key, val in settings_dict.items():
        tk.Label(settings_frame, text=key, width=25, anchor="w").grid(row=row, column=0, sticky="w", padx=5, pady=3)
        ent = tk.Entry(settings_frame, width=30)
        ent.insert(0, val)
        ent.grid(row=row, column=1, padx=5, pady=3)
        entries[key] = ent
        row += 1

    def save_changes():
        for k in entries:
            settings_dict[k] = entries[k].get().strip()
        save_settings(settings_path, settings_dict)
        messagebox.showinfo("Saved", "Settings saved successfully.")

    tk.Button(settings_tab, text="💾 Save Settings", command=save_changes, bg="#2196F3", fg="white",
              font=("Segoe UI", 10, "bold")).pack(pady=10)

    root.mainloop()


if __name__ == "__main__":
    start_ui()
