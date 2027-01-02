# ocpp-relay

An OCPP relay that sits between a Wellborne EV charger and its server. It logs the messages, to find out why a charging session stops.

```
charger  <-- ws -->  ocpp-relay  <-- ws -->  charge.wellborneplus.com
```

Messages are forwarded unchanged, with one exception: when Wellborne reads the charger's configuration, `G_ServerURL` is replaced with Wellborne's own address. The logs keep the real value.

## Installation (Debian/Ubuntu)

```bash
sudo apt install -y git python3-venv
sudo git clone https://github.com/josselinbuils/ocpp-relay /opt/ocpp-relay
cd /opt/ocpp-relay
sudo python3 -m venv venv
sudo venv/bin/pip install -r requirements.txt
sudo install -m 600 ocpp-relay.env.example /etc/ocpp-relay.env
sudo nano /etc/ocpp-relay.env          # set CHARGER_ID
sudo cp ocpp-relay.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ocpp-relay
```

Open TCP port 9000, ideally only to your home IP address:

```bash
sudo ufw allow from YOUR_IP to any port 9000 proto tcp
```

Then set the charger's server URL to `ws://SERVER_IP:9000/ocpp/ws`. The charger is expected to append its own serial number.

## Logs

In `/var/lib/ocpp-relay`:

- `events.log`: charger states, session starts and stops (`CHARGING STOPPED  reason=...`), server commands
- `messages-YYYY-MM-DD.jsonl`: every message, including meter values

```bash
sudo tail -f /var/lib/ocpp-relay/events.log
```

Badge IDs and passwords are masked, but the serial number and charging times are not: do not publish these files.

## Rolling back

Set the charger's server URL back to `ws://charge.wellborneplus.com:80/ocpp/ws` **before** stopping the relay.

## Security

The `ws://` connection is not encrypted, and the relay identifies the charger only by its serial number. Restrict the port by IP address, or host the relay on your local network.
