from dataclasses import dataclass, field


@dataclass
class Song:
    name: str
    url: str = ""
    weight: float = 1.0
    """True: веб — встраиваемый YouTube; десктоп — открыть ссылку в браузере."""
    use_embed: bool = False

    def display_name(self, max_len: int = 20) -> str:
        return self.name if len(self.name) <= max_len else self.name[: max_len - 1] + "…"
