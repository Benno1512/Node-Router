# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Benno1512 – Node-Router
"""Virtual speakers: create via the window, appear in the left list, a stream
played into them can be routed on (here into a test mic), survive a lost
module, rename and delete. Test objects only (diy_spk_selftest_*, diy_selftest_*)."""
import math, struct, subprocess, sys, time, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import NR, OUT, finish, wav_file  # noqa: E402  (also sets sys.path)
sys.path.insert(0, str(NR))
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
import json
import main as m, pw_backend as pw

m.CONFIG = OUT / "vspeaker_config.json"; m.CONFIG.unlink(missing_ok=True)
SPK, MIC, TONE = "diy_spk_selftest_spk", "diy_selftest_spkmic", "diy_selftest_spktone"
app = QApplication([]); fails = 0
def ok(n, c, i=""):
    global fails; fails += not c; print(("OK   " if c else "FAIL ") + n, i, flush=True)
def wait(ms):
    e = time.time() + ms / 1000
    while time.time() < e: app.processEvents(); time.sleep(0.02)
def until(cond, ms=6000):
    e = time.time() + ms / 1000
    while time.time() < e:
        app.processEvents()
        if cond(): return True
        time.sleep(0.05)
    return cond()
def node(name):
    return next((n for n in pw.read_graph().nodes.values() if n.name == name), None)
def card(name):
    return next((i for i in w.view.node_items.values() if i.node.name == name and not i.ghost), None)
def rms():
    rec = OUT / "spk_rec.wav"; rec.unlink(missing_ok=True)
    subprocess.run(["timeout", "-s", "INT", "1.0", "pw-record", "--target", MIC, "--rate", "48000",
                    "--channels", "1", "--format", "s16", str(rec)], capture_output=True)
    try:
        f = wave.open(str(rec)); s = struct.unpack("<%dh" % f.getnframes(), f.readframes(f.getnframes()))
    except Exception:
        return -1
    s = s[len(s) // 3:]
    return math.sqrt(sum(x * x for x in s) / max(1, len(s)))

default_before = pw.default_sink_name()
pw.create_virtual_mic("Selftest Spk Mic", MIC)
tone = None
w = m.MainWindow(); w.show(); w.resize(1000, 760); wait(2000)
try:
    QInputDialog.getText = staticmethod(lambda *a, **k: ("Selftest Spk", True))
    w.add_virtual("spk")
    ok("config remembers the speaker", any(v["name"] == SPK for v in json.loads(m.CONFIG.read_text())["virtual_speakers"]))
    ok("node is an Audio/Sink", until(lambda: (n := node(SPK)) is not None and n.media_class == "Audio/Sink"))
    ok("not the default output", pw.default_sink_name() == default_before, (default_before, pw.default_sink_name()))
    ok("appears in pactl sinks (selectable as output device)",
       SPK in subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True).stdout)
    ok("card in the left list", until(lambda: card(SPK) is not None and card(SPK).side == "left"))
    c = card(SPK)
    ok("sublabel / color", c.node.sublabel == "Virtual speaker" and c.color == m.COL["virt"], (c.node.sublabel,))
    ok("outputs are the monitor ports", until(lambda: [(p.channel, p.monitor) for p in card(SPK).node.playable_out]
                                              == [("FL", True), ("FR", True)]),
       [(p.channel, p.monitor) for p in card(SPK).node.playable_out])
    ok("not in the right list", not any(i.node.name == SPK and i.side == "right" for i in w.view.node_items.values()))

    # an app plays into the speaker (like Discord with the speaker as output device)
    # linked by hand and never moved by WirePlumber: nothing reaches real speakers
    tone = subprocess.Popen(["pw-play", "-P", f"{{ node.name = {TONE} application.name = {TONE} "
                             "node.autoconnect = false node.dont-reconnect = true }", str(wav_file("sine30.wav"))],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def feed():
        for ch in ("FL", "FR"):
            subprocess.run(["pw-link", f"{TONE}:output_{ch}", f"{SPK}:playback_{ch}"], capture_output=True)
    wait(1200); feed(); wait(500)
    ok("silence on the test mic before routing", 0 <= rms() < 50)
    w.connect_nodes(card(SPK), card(MIC)); wait(1000)
    r = rms()
    ok("speaker -> test mic carries the tone", r > 5000, r)            # sine 0.3 -> RMS ~6950
    ok("route saved", [f"dev:{SPK}", f"dev:{MIC}"] in w.cfg.routes, w.cfg.routes)

    # lost module (e.g. pipewire-pulse restart) -> re-created while running
    pw.remove_virtual_device(SPK)
    ok("re-created after loss", until(lambda: node(SPK) is not None, 9000))
    wait(500); feed()
    ok("route restored after re-creation", until(lambda: rms() > 5000, 6000))

    ok("card live again", until(lambda: card(SPK) is not None))
    old_id = node(SPK).id
    QInputDialog.getText = staticmethod(lambda *a, **k: ("Selftest Spk Renamed", True))
    w.rename_virtual(card(SPK).node)
    ok("rename keeps node.name, new description",
       until(lambda: (n := node(SPK)) is not None and n.description == "Selftest Spk Renamed"), str(old_id))
    ok("rename stored", any(v["label"] == "Selftest Spk Renamed" for v in w.cfg.virtual_speakers))

    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    w.remove_virtual(card(SPK).node)
    ok("delete unloads the module", until(lambda: node(SPK) is None))
    ok("delete cleans the config", not w.cfg.virtual_speakers and not any(SPK in k for r_ in w.cfg.routes for k in r_))
    wait(2500)
    ok("stays deleted", node(SPK) is None)
finally:
    if tone:
        tone.kill()
    w.close(); w._shutting = True
    pw.remove_virtual_device(SPK); pw.remove_virtual_device(MIC)
finish(fails)
