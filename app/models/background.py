"""Modelos para templates e configurações de plano de fundo de projeção."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class BackgroundTemplate:
    """Template de imagem salvo na biblioteca de fundos."""
    id: Optional[int]
    nome: str
    imagem_path: str
    criado_em: str = ""


@dataclass
class OverlayBackgroundConfig:
    """Configuração de plano de fundo para overlays de Bíblia ou Músicas."""
    mode: str = "color"          # "color" | "image"
    color: str = "#0f0f16"       # Cor sólida em hexadecimal (padrão escuro elegante)
    image_path: Optional[str] = None
    image_fit_mode: str = "fill" # "fill" (preencher/cover) | "fit" (ajustar/contain)
    darken_percent: int = 35     # 0 a 80 (porcentagem de camada escura para contraste)
    text_color_mode: str = "auto"# "auto" | "custom"
    text_color: str = "#ffffff"  # Cor manual do texto quando text_color_mode == "custom"

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> OverlayBackgroundConfig:
        if not raw:
            return cls()
        try:
            data = json.loads(raw)
            return cls(**data)
        except Exception:
            return cls()

    def get_effective_text_color(self) -> str:
        """Calcula a cor do texto respeitando o modo automático por contraste ou escolha manual."""
        if self.text_color_mode == "custom" and self.text_color:
            return self.text_color

        if self.mode == "image":
            # Imagem com escurecimento escuro garante excelente leitura em branco
            if self.darken_percent >= 25:
                return "#ffffff"

        hex_c = self.color.lstrip("#")
        if len(hex_c) == 6:
            try:
                r = int(hex_c[0:2], 16)
                g = int(hex_c[2:4], 16)
                b = int(hex_c[4:6], 16)
                luminance = (0.299 * r + 0.587 * g + 0.114 * b)
                return "#14141c" if luminance > 140 else "#ffffff"
            except ValueError:
                pass
        return "#ffffff"
