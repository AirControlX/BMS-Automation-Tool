import minimalmodbus
import os
import csv
import time
import logging

# Configure minimalmodbus logging
logging.basicConfig()
log = logging.getLogger("minimalmodbus")
log.setLevel(logging.INFO)

def read_config(file_path):
    """Read register configurations from config.csv with multiple runs (Run1, Run2...)."""
    register_configs = []
    try:
        with open(file_path, "r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            headers = [h.strip("\ufeff") for h in reader.fieldnames]

            required = ["Description", "ModbusRegister", "Read/Write"]
            for req in required:
                if req not in headers:
                    raise ValueError(f"Missing required header: {req}")

            run_columns = [h for h in headers if h.upper().startswith("RUN")]

            for row_number, row in enumerate(reader, start=2):
                try:
                    reg_number = row["ModbusRegister"].strip()
                    if not reg_number.isdigit():
                        continue
                    reg_number = int(reg_number)
                    read_write = row["Read/Write"].strip().upper()
                    if read_write not in ["R", "R/W"]:
                        continue
                    description = row["Description"].strip() or f"Register {reg_number}"

                    run_values = {}
                    for run_col in run_columns:
                        val = row.get(run_col, "").strip()
                        if val.isdigit():
                            run_values[run_col] = int(val)

                    uom = "0.1°C" if "(0.1°C)" in description else "1"

                    register_configs.append({
                        "register": reg_number,
                        "description": description,
                        "read_write": read_write,
                        "runs": run_values,
                        "uom": uom,
                    })
                except Exception as e:
                    log.warning(f"Row {row_number}: Invalid row: {e}")
                    continue
        return register_configs
    except Exception as e:
        log.error(f"Error reading config.csv: {e}")
        raise

def read_settings(file_path):
    """Read Modbus connection settings from setting.txt"""
    settings = {}
    with open(file_path, "r") as f:
        for line in f:
            if "=" in line:
                key, value = line.split("=", 1)
                settings[key.strip().lower()] = value.strip()
    return {
        "port": settings.get("usb serial port", "COM1"),
        "baudrate": int(settings.get("baud rate", 9600)),
        "bytesize": int(settings.get("bytesize", 8)),
        "parity": settings.get("parity", "even").upper()[0],
        "stopbits": int(settings.get("stopbits", 1)),
        "timeout": int(settings.get("resonse timeout(ms)", 1000)) / 1000.0,
        "poll_delay": int(settings.get("delay_between_polls(ms)", 100)) / 1000.0,
        "run_type": settings.get("run_type", "continuous").lower(),  # continuous or step
        "delay_before_check": int(settings.get("delay_before_check(s)", 10)),  # delay after writes before read
    }

def display_value(read_value, uom):
    if uom == "0.1°C":
        return f"{read_value / 10.0} °C"
    return str(read_value)

try:
    # Load settings
    conn = read_settings(os.path.join(os.path.dirname(__file__), "setting.txt"))

    # Load register configs
    register_configs = read_config(os.path.join(os.path.dirname(__file__), "config.csv"))

    # Collect all run columns
    run_columns = set()
    for cfg in register_configs:
        run_columns.update(cfg["runs"].keys())

    if not run_columns:
        print("❌ No Run columns detected in config.csv")
        exit(1)

    # Create Modbus client
    client = minimalmodbus.Instrument(conn["port"], 1)
    client.serial.baudrate = conn["baudrate"]
    client.serial.bytesize = conn["bytesize"]
    client.serial.parity = conn["parity"]
    client.serial.stopbits = conn["stopbits"]
    client.serial.timeout = conn["timeout"]

    print(f"\n🔌 Connected to {conn['port']} @ {conn['baudrate']} baud")
    print(f"⚡ Run type: {conn['run_type']}")

    # --- Execute cycles for each Run column ---
    for run_name in sorted(run_columns):
        print(f"\n🚀 Starting {run_name} cycle...")

        # Write phase
        for cfg in register_configs:
            if cfg["read_write"] == "R/W" and run_name in cfg["runs"]:
                value = cfg["runs"][run_name]
                if conn["run_type"] == "step":
                    input(f"➡ Ready to write {value} to Reg {cfg['register']} ({cfg['description']}) [{run_name}]. Press Enter to continue...")
                try:
                    client.write_register(cfg["register"], value)
                    print(f"✅ Wrote {value} to Reg {cfg['register']} ({cfg['description']}) [{run_name}]")
                except Exception as e:
                    print(f"❌ Write failed Reg {cfg['register']} ({cfg['description']}): {e}")
                time.sleep(conn["poll_delay"])

        # Wait delay_before_check(s) before reading
        if conn["run_type"] == "continuous":
            print(f"⏳ Waiting {conn['delay_before_check']} seconds before readback...")
            time.sleep(conn["delay_before_check"])

        # Read phase
        for cfg in register_configs:
            if conn["run_type"] == "step":
                input(f"➡ Ready to read Reg {cfg['register']} ({cfg['description']}). Press Enter to continue...")
            try:
                read_value = client.read_register(cfg["register"])
                display_str = display_value(read_value, cfg["uom"])
                print(f"📖 Reg {cfg['register']} ({cfg['description']}) = {display_str}")
                if run_name in cfg["runs"]:
                    expected = cfg["runs"][run_name]
                    if read_value == expected:
                        print(f"✅ Match ({read_value}) for {run_name}")
                    else:
                        print(f"❌ Mismatch: got {read_value}, expected {expected}")
            except Exception as e:
                print(f"❌ Read failed Reg {cfg['register']} ({cfg['description']}): {e}")
            time.sleep(conn["poll_delay"])

except Exception as e:
    print(f"❌ Error: {str(e)}")

finally:
    try:
        client.serial.close()
        print("🔌 Modbus client disconnected")
    except:
        pass
