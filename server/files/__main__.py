from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import subprocess
import os.path
import threading

import mpd

# Playback is delegated to MPD (see /etc/mpd.conf). MPD keeps a fixed-size
# decoded-audio buffer (audio_buffer_size) and keeps filling it from the next
# queued song, so there are no gaps between songs even when files come slowly
# over NFS. Songs are added by absolute file:// URI over MPD's local unix
# socket, so MPD needs no music database of the share.

MPD_SOCKET = "/run/mpd/socket"
MPD_LOCK = threading.Lock()

MD_VOLUME_STEP = 0.1


def mpd_call(fn):
    """Run fn(client) on a fresh connection to MPD (robust to MPD restarts)."""
    with MPD_LOCK:
        client = mpd.MPDClient()
        client.timeout = 10
        client.connect(MPD_SOCKET)
        try:
            return fn(client)
        finally:
            try:
                client.disconnect()
            except Exception:
                pass


def to_uri(path):
    return "file://" + os.path.normpath(os.path.join(MUSIC_PATH, path))


def start_playing(to_play):
    def run(c):
        c.stop()
        c.clear()
        for f in to_play:
            try:
                c.add(to_uri(f))
            except mpd.CommandError as e:
                print(f"Cannot queue {f}: {e}")
        if int(c.status().get("playlistlength", 0)) > 0:
            c.play(0)
    mpd_call(run)

def get_volume():
    return int(subprocess.check_output(["amixer", "sget", "'Digital',0"]).decode("utf-8").split("[")[1].split("%")[0])

def set_volume(new_volume):
    subprocess.call(["amixer", "-q", "sset", "'Digital',0", f"{new_volume}%"])
    subprocess.call(["amixer", "sget", "'Digital',0"])

VOLUME_STEP=5

def dec_volume(step):
    set_volume(max(0, get_volume() - VOLUME_STEP))

def inc_volume(step):
    set_volume(min(100, get_volume() + VOLUME_STEP))

def split_path(path):
    res = []
    tail = path
    head = ''
    while head:
        tail, head = os.path.split(tail)
        if head:
           res.insert(0, head)
    if tail:
        res.insert(0, tail)
    return res

def killall():
    def run(c):
        c.stop()
        c.clear()
    mpd_call(run)

MUSIC_PATH = f"/media"

class MelodeerHandler(BaseHTTPRequestHandler):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.timeout = 60

    def do_POST(self):
        content_length = int(self.headers['Content-Length'])
        data = self.rfile.read(content_length).decode('utf-8')
        received_json = json.loads(data)

        print(received_json)

        curr_dir = os.getcwd()
        os.chdir(MUSIC_PATH)

        files = []
        to_play = []
        status = "OK"
        chdir = "."
        recv_list = list(map( lambda el: el["path"]
                            , received_json['list'])
                            ) if received_json['list'] else []

        if received_json['comm'] == 'killall':
            killall()
        elif received_json['comm'] == 'play':
            to_play = recv_list
        elif received_json['comm'] == 'enter':
            if recv_list and recv_list[0].endswith(".flac"):
                to_play = [ recv_list[0] ]
            else:
                recv_path = recv_list[0] if recv_list else "."
                files = list(map( lambda f: { "path" : f
                                            , "type" : "d" if os.path.isdir(f) else "f"
                                            }
                                , list(map( lambda f: os.path.join(recv_path, f)
                                           , sorted(os.listdir(recv_path))
                                           ))
                                ))
                print(files)
                chdir = recv_path
                status = "list"
        elif received_json['comm'] == 'inc-vol':
            inc_volume(MD_VOLUME_STEP)
        elif received_json['comm'] == 'dec-vol':
            dec_volume(MD_VOLUME_STEP)

        if to_play:
            start_playing(to_play)

        # Process received JSON data
        response_json = {
            "status": status,
            "list": files,
            "chdir": { "path": chdir, "type": "d" }
        }

        os.chdir(curr_dir)

        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()

        response_data = json.dumps(response_json).encode('utf-8')
        self.wfile.write(response_data)


if __name__ == '__main__':
    port = 29486
    server_address = ('', port)
    httpd = HTTPServer(server_address, MelodeerHandler)
    print(f"Server running on port {port}")
    httpd.serve_forever()

