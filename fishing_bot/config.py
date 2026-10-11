import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


def data_dir():
    path = Path(os.environ["FISHING_DATA_DIR"]) if "FISHING_DATA_DIR" in os.environ else Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ForeverFishing"
    path.mkdir(parents=True, exist_ok=True)
    return path


def atomic_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


@dataclass
class Config:
    title: str = "World of Warcraft"
    cast_key: str = "1"
    cast_command: str = ""
    region: tuple = (0.2, 0.15, 0.6, 0.6)
    threshold: float = 0.78
    cork_detection: bool = False
    cast_settle: float = 2.5
    find_timeout: float = 7.0
    bite_timeout: float = 30.0
    loot_wait: float = 2.5
    max_failures: int = 5
    fps: int = 12

    def validate(self):
        if not self.title.strip():
            raise ValueError("Fenstertitel fehlt.")
        if self.cast_command not in ("", "/cast Angeln", "/cast Fishing"):
            raise ValueError("Ungültiger Angel-Zauberbefehl.")
        key = self.cast_key.upper()
        if not (len(key) == 1 and key.isascii() and key.isalnum()) and key not in [f"F{i}" for i in range(1, 13)]:
            raise ValueError("Angeltaste: A–Z, 0–9 oder F1–F12.")
        x, y, w, h = self.region
        if not (0 <= x < 1 and 0 <= y < 1 and w > 0 and h > 0 and x+w <= 1.001 and y+h <= 1.001):
            raise ValueError("Ungültiger Wasserbereich.")
        if not (0.5 <= self.threshold <= 0.99 and 1 <= self.fps <= 30 and self.max_failures >= 1):
            raise ValueError("Ungültige Erkennungsparameter.")
        if min(self.cast_settle, self.find_timeout, self.bite_timeout, self.loot_wait) <= 0:
            raise ValueError("Zeitlimits müssen positiv sein.")

    def save(self, path):
        self.validate()
        atomic_json(path, asdict(self))

    @classmethod
    def load(cls, path):
        config = cls(**json.loads(path.read_text(encoding="utf-8"))) if path.exists() else cls()
        config.validate()
        return config
