"""Read local playback status without opening any recording device."""
import json
import shutil
import subprocess
import sys
import time


def playing(env):
    def query(*args):
        return subprocess.run(args, env=env, capture_output=True, timeout=2, text=True).stdout

    try:
        if sys.platform == "darwin":
            script = """
                function run() {
                    for (const id of ['com.apple.Music', 'com.spotify.client']) {
                        try {
                            const app = Application(id)
                            if (app.running() && app.playerState() === 'playing') return 'playing'
                        } catch (e) {}
                    }
                    return 'stopped'
                }
            """
            return query("osascript", "-l", "JavaScript", "-e", script).strip() == "playing"
        if shutil.which("playerctl"):
            states = query("playerctl", "--all-players", "status").splitlines()
            if states:
                return "Playing" in states
        if shutil.which("pactl"):
            streams = json.loads(query("pactl", "-f", "json", "list", "sink-inputs"))
            return any(not s["corked"] and not s["mute"] and
                       s.get("properties", {}).get("media.role") not in ("event", "phone", "notification")
                       for s in streams)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.TimeoutExpired):
        pass
    return False


def watch(pet, env):
    # Keep player queries off the render thread and filter out short alerts.
    previous = False
    while True:
        active = pet.prefs.enabled["Dance to music"] and playing(env)
        pet.playing = active and previous
        previous = active
        time.sleep(1.25)
