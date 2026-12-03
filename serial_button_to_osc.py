import time
import serial
from serial.tools import list_ports
from pythonosc import udp_client

BAUD_RATE = 115200
OSC_IP = "127.0.0.1"
OSC_PORT = 7700
OSC_ADDRESS_PRESSED = "/big_red_button/pressed"
OSC_ADDRESS_RELEASED = "/big_red_button/released"
PROBE_TIMEOUT_S = 1.6

osc_client = udp_client.SimpleUDPClient(OSC_IP, OSC_PORT)


def candidate_ports():
    ports = []
    for info in list_ports.comports():
        dev = info.device
        desc = (info.description or "").lower()
        hwid = (info.hwid or "").lower()
        if (
            dev.startswith("/dev/ttyUSB")
            or dev.startswith("/dev/ttyACM")
            or "usb" in hwid
            or any(k in desc for k in ("cp210", "ch340", "usb", "uart", "jtag", "esp"))
        ):
            ports.append(dev)
    return ports


def probe_port(port: str):
    try:
        with serial.Serial(port, BAUD_RATE, timeout=0.2) as ser:
            ser.dtr = False
            ser.rts = False
            time.sleep(0.15)
            ser.reset_input_buffer()
            ser.write(b"WHO?\n")
            ser.flush()

            deadline = time.monotonic() + PROBE_TIMEOUT_S
            while time.monotonic() < deadline:
                raw = ser.readline()
                if not raw:
                    continue
                line = raw.decode("utf-8", errors="replace").strip()
                if line in ("ROLE:BUTTON", "ROLE:RECEIVER"):
                    return line.split(":", 1)[1]
    except serial.SerialException:
        return None
    return None


def find_node_port():
    for port in candidate_ports():
        role = probe_port(port)
        if role:
            return port, role
    return None, None


def parse_button_state(line: str):
    if line.startswith("BTN:"):
        val = line.split(":", 1)[1].strip()
        if val in ("0", "1"):
            return float(val)
    elif line in ("0", "1"):
        return float(line)
    return None


def read_node_loop(port: str, role: str):
    with serial.Serial(port, BAUD_RATE, timeout=1) as ser:
        ser.dtr = False
        ser.rts = False
        ser.reset_input_buffer()
        print(
            f"Connected to {port} (role={role}) -> {OSC_IP}:{OSC_PORT}",
            flush=True,
        )
        while True:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            val = parse_button_state(line)
            if val is not None:
                address = OSC_ADDRESS_PRESSED if val == 1 else OSC_ADDRESS_RELEASED
                osc_client.send_message(address, 1)
                osc_client.send_message(address, 0)
                print(f"Sent {address}", flush=True)
            elif not line.startswith("DBG:"):
                print(f"RX: {line}", flush=True)


def main():
    while True:
        port, role = find_node_port()
        if not port:
            print("Searching for ESP32 button or receiver serial port...", flush=True)
            time.sleep(1)
            continue

        try:
            read_node_loop(port, role)
        except (serial.SerialException, OSError) as e:
            print(f"Disconnected from {port}: {e}", flush=True)
            time.sleep(1)


if __name__ == "__main__":
    main()
