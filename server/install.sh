#!/bin/sh

if [ "$(id -u)" -ne 0 ]; then
	echo "(!) Please run install script as the root user."
	exit 1
fi

MDSERVER_DIR=/opt/melodeer-server

# Playback is done by MPD, driven by the Melodeer server over MPD's local socket.
apt-get install -y mpd mpc python3-mpd

if [ -f /etc/mpd.conf ] && [ ! -f /etc/mpd.conf.dist ]; then
	cp -p /etc/mpd.conf /etc/mpd.conf.dist
fi
cp files/mpd.conf /etc/mpd.conf

# mpd.socket would expose port 6600 on all interfaces; MPD binds locally itself.
systemctl disable --now mpd.socket
systemctl enable mpd.service
systemctl restart mpd.service

mkdir -p "${MDSERVER_DIR}"

cp files/__main__.py "${MDSERVER_DIR}"

cp files/melodeer-service.service /etc/avahi/services

avahi-daemon --reload

cp files/melodeer-server.service /etc/systemd/system/melodeer-server.service

systemctl daemon-reload
systemctl enable melodeer-server.service
systemctl restart melodeer-server.service
