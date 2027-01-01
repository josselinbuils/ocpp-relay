# ocpp-relay

Relais OCPP placé entre une borne de recharge Wellborne et son serveur. Il transmet les messages sans les modifier et les journalise, pour comprendre pourquoi une charge s'arrête.

```
borne  <-- ws -->  ocpp-relay  <-- ws -->  charge.wellborneplus.com
```

Testé avec une borne et un serveur simulés, pas encore avec une vraie borne.

## Installation (Debian/Ubuntu)

```bash
sudo apt install -y git python3-venv
sudo git clone https://github.com/josselinbuils/ocpp-relay /opt/ocpp-relay
cd /opt/ocpp-relay
sudo python3 -m venv venv
sudo venv/bin/pip install -r requirements.txt
sudo install -m 600 ocpp-relay.env.example /etc/ocpp-relay.env
sudo nano /etc/ocpp-relay.env          # renseigner CHARGER_ID
sudo cp ocpp-relay.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ocpp-relay
```

Ouvrir le port TCP 9000, si possible pour la seule IP du domicile :

```bash
sudo ufw allow from VOTRE_IP to any port 9000 proto tcp
```

Puis régler l'URL du serveur de la borne sur `ws://IP_DU_SERVEUR:9000/ocpp/ws`. La borne est censée y ajouter elle-même son numéro de série.

## Journaux

Dans `/var/lib/ocpp-relay` :

- `evenements.log` : états, débuts et arrêts de charge (`ARRET DE CHARGE motif=...`), commandes du serveur
- `messages-AAAA-MM-JJ.jsonl` : tous les messages, mesures comprises

```bash
sudo tail -f /var/lib/ocpp-relay/evenements.log
```

Les badges et mots de passe sont masqués, mais pas le numéro de série ni les horaires de charge : ne pas publier ces fichiers.

## Retour en arrière

Remettre `ws://charge.wellborneplus.com:80/ocpp/ws` dans la borne **avant** d'arrêter le relais.

## Sécurité

La liaison `ws://` n'est pas chiffrée, et le relais n'identifie la borne que par son numéro de série. Filtrer le port par IP, ou héberger le relais sur le réseau local.
