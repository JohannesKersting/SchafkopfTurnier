import os

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))
PORT = int(os.environ.get("PORT", "8050"))
# Optional, z. B. ein USB-Stick: Spiegel aller Turniere samt Backup-Kopien, für den Fall, dass der Laptop ausfällt
BACKUP_DIR = os.environ.get("BACKUP_DIR", "")
