# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""EVERY DEVICE'S DEFAULT GUI — the panel it presents on the bus.

The rule is "the item itself presents the interface": the node binds each
discovered device to its family's template (INSTRUMENTS/INSTRUMENT.<F>/gui)
and publishes the panel RETAINED at APK.audio/System/Gui/Panels/<key>,
emptying the topic when the device goes. This module listens to that family
and keeps ONLY the panel's identity — key, topic, the device's model /
resource / serial / type / write topic, and where it is placed — never its
frames (the bus carries ~10,000 panels; the frames stay on the bus).

With it, a library instance that is connected, discovered and known says
which panel is its default GUI, and a part says whether any device of that
model presents one — so an editor can go straight to it.

paho-mqtt is the one dependency outside the standard library; without it,
or with APK_BIM_BROKER empty, there are simply no panels.
"""
import json
import os
import re
import threading

ROOT = "APK.audio/System/Gui/Panels"


def _key(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def visa(resource):
    """One spelling of a VISA resource: case-free, board 0 implied (TCPIP0:: is TCPIP::)."""
    r = str(resource or "").strip().upper()
    return re.sub(r"^(TCPIP|GPIB|ASRL|USB|VXI|PXI)0::", r"\1::", r)


class BusPanels:
    def __init__(self, host=None, port=1883, username=None, password=None):
        self.host = host
        self.port = int(port or 1883)
        self.auth = (username, password) if username and password else None
        self.lock = threading.RLock()
        self.by_key = {}
        self.connected = False
        self.error = None
        self.client = None

    # ---- the bus ---------------------------------------------------------------
    def start(self):
        if not self.host:
            return False
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            self.error = "paho-mqtt is not installed"
            return False
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"bim-panels-{os.getpid()}")
        if self.auth:
            client.username_pw_set(*self.auth)

        def on_connect(c, _u, _f, rc, _p=None):
            self.connected = not rc.is_failure if hasattr(rc, "is_failure") else rc == 0
            c.subscribe(f"{ROOT}/+", qos=0)

        def on_disconnect(*_a):
            self.connected = False

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = lambda _c, _u, msg: self.feed(msg.topic, msg.payload)
        client.reconnect_delay_set(2, 60)
        try:
            client.connect_async(self.host, self.port, keepalive=60)
            client.loop_start()
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc)[:200]
            return False
        self.client = client
        return True

    def publish(self, topic, payload, retain=False):
        """Say one message on the bus this client is already on (the library page's LogLines,
        libraryapp.py, ROAD-3738) — False when there is no bus to say it on."""
        if not (self.client and self.connected):
            return False
        try:
            return self.client.publish(topic, payload, qos=0, retain=retain).rc == 0
        except Exception:  # noqa: BLE001 — a line not said is never an error of the page that said it
            return False

    def feed(self, topic, payload):
        """One retained panel: keep its identity; an empty payload is the device leaving."""
        key = topic.rsplit("/", 1)[-1]
        if not payload:
            with self.lock:
                self.by_key.pop(key, None)
            return
        try:
            doc = json.loads(payload)
        except (ValueError, UnicodeDecodeError):
            return
        dev = doc.get("device") or {}
        if not dev:
            return  # a view (Discovered-…), not a device
        rec = {
            "key": doc.get("key") or key, "topic": topic,
            "type": dev.get("type"), "model": dev.get("model"), "resource": dev.get("resource"),
            "serial": dev.get("serial") or None, "write_topic": dev.get("write_topic"),
            "at": [p.get("at") for p in doc.get("placements") or [] if p.get("at")],
        }
        # The device's topic root — what the OS shell's open-console message names
        # (OS/Apps/Frames/go-to-device): the write topic without its verb.
        wt = str(rec["write_topic"] or "")
        rec["prefix"] = re.sub(r"/(Write|Control)$", "", wt) if wt else (dev.get("resource") if str(dev.get("resource") or "").startswith("APK.audio/") else None)
        with self.lock:
            self.by_key[rec["key"]] = rec

    # ---- matching --------------------------------------------------------------
    def for_instance(self, inst):
        """The panel a library instance presents: same VISA resource, else same serial and model."""
        res, serial, model = inst.get("resource"), str(inst.get("serial") or ""), _key(inst.get("model"))
        with self.lock:
            panels = list(self.by_key.values())
        if res:
            want = visa(res)
            for p in panels:
                if visa(p.get("resource")) == want:
                    return p
        if serial:
            for p in panels:
                if str(p.get("serial") or "") == serial and _key(p.get("model")) == model:
                    return p
        return None

    def presented(self, at="Instruments/"):
        """The boxes presenting a panel placed under `at` right now. A presenter
        empties its retained topic when the box goes, so presented = here (ROAD-3549)."""
        with self.lock:
            return [dict(p) for p in self.by_key.values() if any(str(a).startswith(at) for a in p.get("at") or [])]

    def models(self):
        """Every model some live device presents a panel for (folded spelling)."""
        with self.lock:
            return {_key(p.get("model")) for p in self.by_key.values() if p.get("model")}

    def status(self):
        with self.lock:
            n = len(self.by_key)
        return {"broker": self.host, "connected": self.connected, "panels": n, "error": self.error}
