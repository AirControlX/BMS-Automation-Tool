import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import threading
import time
import random

# ---------- Dummy Modbus Client ----------
class DummyModbusClient:
    def __init__(self, port="COM1", baudrate=9600, timeout=1):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.registers = {}

    def write_register(self, reg, value):
        self.registers[reg] = value
        return True

    def read_register(self, reg):
        return self.registers.get(reg, random.randint(0, 100))

# ---------- Data Loaders (dummy) ----------
def read_config(file_path=None):
    configs = [
        {"register": 1, "description": "Temp Sensor", "read_write": "R/W", "runs": {"RUN1": "10"}, "new_value": ""},
        {"register": 2, "description": "Fan Speed", "read_write": "R/W", "runs": {"RUN1": "3"}, "new_value": ""},
        {"register": 3, "description": "Valve Position", "read_write": "R", "runs": {"RUN1": ""}, "new_value": ""},
    ]
    run_columns = ["RUN1"]
    return configs, run_columns

def read_settings(file_path=None):
    return {
        "port": "COM1",
        "baudrate": 9600,
        "timeout": 1,
        "poll_delay": 0.5,
        "delay_before_check": 1,
        "run_type": "continuous"
    }

# ---------- UI Class ----------
class BMSTestUI:
    def __init__(self, root, settings, configs, run_columns):
        self.root = root
        self.settings = settings
        self.configs = configs
        self.run_columns = run_columns
        self.client = None
        self.running = False

        self.root.title("BMS Modbus Test Runner")

        # Table
        columns = ("Description", "Register", "R/W", "NewValue") + tuple(run_columns)
        self.tree = ttk.Treeview(root, columns=columns, show="headings", height=12)
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=120)
        self.tree.pack(fill="both", expand=True)

        # Populate table
        for cfg in configs:
            row = (cfg["description"], cfg["register"], cfg["read_write"], cfg["new_value"]) + tuple(cfg["runs"].get(c, "") for c in run_columns)
            self.tree.insert("", "end", values=row)

        # Log area
        self.log_box = scrolledtext.ScrolledText(root, height=10, state="disabled")
        self.log_box.pack(fill="x", expand=False)

        # Buttons
        frame = tk.Frame(root)
        frame.pack(fill="x")
        self.start_btn = tk.Button(frame, text="▶ Start Test", command=self.start_test)
        self.start_btn.pack(side="left", padx=5, pady=5)
        self.stop_btn = tk.Button(frame, text="⏹ Stop Test", command=self.stop_test, state="disabled")
        self.stop_btn.pack(side="left", padx=5, pady=5)

    def log(self, msg):
        self.log_box.config(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.yview("end")
        self.log_box.config(state="disabled")

    def start_test(self):
        if self.running:
            return
        self.running = True
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.log("🚀 Test started...")
        threading.Thread(target=self.run_test, daemon=True).start()

    def stop_test(self):
        self.running = False
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.log("⏹ Test stopped.")

    def run_test(self):
        try:
            # Connect dummy Modbus
            self.client = DummyModbusClient(
                port=self.settings["port"], 
                baudrate=self.settings["baudrate"], 
                timeout=self.settings["timeout"]
            )

            for run_name in sorted(self.run_columns):
                if not self.running:
                    break
                self.log(f"▶ Running {run_name}...")

                # Write phase
                for child in self.tree.get_children():
                    if not self.running:
                        break
                    vals = self.tree.item(child, "values")
                    reg = int(vals[1])
                    rw = vals[2]
                    new_val = vals[3] or vals[4]
                    if rw == "R/W" and new_val.isdigit():
                        self.client.write_register(reg, int(new_val))
                        self.log(f"✅ Wrote {new_val} to Reg {reg} ({vals[0]})")
                        time.sleep(self.settings["poll_delay"])

                # Wait before read
                if self.settings["run_type"] == "continuous":
                    time.sleep(self.settings["delay_before_check"])

                # Read phase
                for child in self.tree.get_children():
                    if not self.running:
                        break
                    vals = self.tree.item(child, "values")
                    reg = int(vals[1])
                    read_val = self.client.read_register(reg)
                    self.log(f"📖 Reg {reg} ({vals[0]}) = {read_val}")
                    time.sleep(self.settings["poll_delay"])
        finally:
            self.stop_test()

# ---------- Main ----------
if __name__ == "__main__":
    settings = read_settings()
    configs, run_columns = read_config()

    root = tk.Tk()
    app = BMSTestUI(root, settings, configs, run_columns)
    root.mainloop()
