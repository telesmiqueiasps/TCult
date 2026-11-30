"""Script utilitário para gerar um PDF de apresentação de culto para testes."""
from pathlib import Path
import fitz  # PyMuPDF


def generate_sample_sermon_pdf(output_path: str = "amostra_culto.pdf") -> Path:
    out = Path(output_path).resolve()
    doc = fitz.open()

    slides_content = [
        ("T-CULT - SISTEMA DE PROJEÇÃO", "Culto de Celebração e Adoração", (24, 24, 34), (61, 90, 254)),
        ("LEITURA BÍBLICA INICIAL", "Salmos 100:1-5\nCelebrai com júbilo ao SENHOR, todas as terras.", (18, 22, 38), (76, 175, 80)),
        ("MOMENTO DE LOUVOR", "Graças e louvores rendemos ao Rei dos reis.", (32, 20, 28), (255, 152, 0)),
        ("MENSAGEM PASTORAL", "Tema: Vivendo pela Fé e Esperança\nTexto Base: Hebreus 11:1", (20, 28, 36), (33, 150, 243)),
        ("AVISOS DA SEMANA", "1. Reunião de Oração: Quarta 19:30\n2. Ensaio do Louvor: Sábado 16:00\n3. Escola Bíblica: Domingo 09:00", (26, 26, 32), (156, 39, 176)),
        ("BÊNÇÃO APOSTÓLICA", "A graça do Senhor Jesus Cristo, e o amor de Deus, e a comunhão do Espírito Santo sejam com todos vós. Amém.", (15, 25, 20), (0, 150, 136)),
    ]

    for title, subtitle, bg_rgb, accent_rgb in slides_content:
        # Página 16:9 em alta resolução (1920x1080)
        page = doc.new_page(width=1920, height=1080)

        # Fundo
        bg_col = (bg_rgb[0] / 255.0, bg_rgb[1] / 255.0, bg_rgb[2] / 255.0)
        page.draw_rect(fitz.Rect(0, 0, 1920, 1080), color=None, fill=bg_col)

        # Barra decorativa de destaque
        accent_col = (accent_rgb[0] / 255.0, accent_rgb[1] / 255.0, accent_rgb[2] / 255.0)
        page.draw_rect(fitz.Rect(120, 180, 1800, 190), color=None, fill=accent_col)

        # Título
        page.insert_text(
            (120, 150),
            title,
            fontsize=52,
            fontname="helv",
            color=(1, 1, 1),
        )

        # Subtítulo / Conteúdo
        page.insert_textbox(
            fitz.Rect(120, 260, 1800, 920),
            subtitle,
            fontsize=40,
            fontname="helv",
            color=(0.9, 0.9, 0.95),
            align=fitz.TEXT_ALIGN_LEFT,
        )

    doc.save(str(out))
    doc.close()
    print(f"PDF de teste gerado com sucesso em: {out}")
    return out


if __name__ == "__main__":
    generate_sample_sermon_pdf()
