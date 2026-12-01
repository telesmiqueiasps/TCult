"""Analisador (parser) de arquivos .txt de músicas, importação em lote e normalização de texto web."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from app.models.song import Song
from app.services.song_service import SongService

logger = logging.getLogger("telely.song_txt_parser")

SAMPLE_SONG_TXT_TEMPLATE = (
    "[Título da música]\n"
    "(Autor)\n"
    '"Primeira estrofe, linha 1\n'
    "Primeira estrofe, linha 2\n"
    "\n"
    "Segunda estrofe, linha 1\n"
    'Segunda estrofe, linha 2"\n'
)

_OPEN_QUOTES = ('"', "\u201c")
_CLOSE_QUOTES = ('"', "\u201d")


def normalize_captured_lyrics(raw: str) -> str:
    """Normaliza texto capturado do QWebEngineView ou da área de transferência.

    - Converte separador de parágrafo (\\u2029), separador de linha (\\u2028) e \\r\\n/\\r em \\n.
    - Converte espaços não separáveis (\\u00a0) em espaço comum.
    - Remove espaços no fim de cada linha.
    - Reduz 3 ou mais quebras de linha seguidas para uma única linha em branco (\\n\\n).
    - Remove espaços extras no início e no fim.
    """
    if not raw:
        return ""
    text = raw.replace("\u2029", "\n").replace("\u2028", "\n")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ")
    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


@dataclass
class ParsedSongResult:
    """Resultado da análise de um arquivo .txt de música."""
    file_path: str
    file_name: str
    status: str  # "ok" | "warning" | "error"
    messages: List[str] = field(default_factory=list)
    title: str = ""
    author: Optional[str] = None
    stanzas: List[str] = field(default_factory=list)
    encoding_used: str = "utf-8"
    selected: bool = True

    @property
    def is_valid(self) -> bool:
        return self.status != "error"

    @property
    def status_label(self) -> str:
        if self.status == "error":
            return "Erro"
        if self.status == "warning":
            return "Aviso"
        return "OK"

    @property
    def summary_message(self) -> str:
        return " | ".join(self.messages) if self.messages else "Pronto para importar"


def parse_song_txt_content(
    content: str,
    file_path: str = "",
    encoding_used: str = "utf-8",
    encoding_warning: Optional[str] = None,
) -> ParsedSongResult:
    """Analisa o conteúdo textual de um arquivo .txt seguindo as regras do TeleLy."""
    file_name = Path(file_path).name if file_path else "arquivo.txt"
    warnings: List[str] = []
    if encoding_warning:
        warnings.append(encoding_warning)

    # Normaliza quebras de linha Windows/Mac/Unix e espaços não separáveis
    text = content.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")

    if not text.strip():
        return ParsedSongResult(
            file_path=file_path,
            file_name=file_name,
            status="error",
            messages=["Arquivo vazio."],
            encoding_used=encoding_used,
            selected=False,
        )

    # 1. Título: primeiro texto entre [ e ] (obrigatório)
    title_match = re.search(r"\[([^\[\]]*)\]", text)
    if not title_match or not title_match.group(1).strip():
        return ParsedSongResult(
            file_path=file_path,
            file_name=file_name,
            status="error",
            messages=["Título não encontrado (coloque o título entre colchetes [ ])."],
            encoding_used=encoding_used,
            selected=False,
        )

    title = title_match.group(1).strip()
    after_title = text[title_match.end():]

    # Localiza primeira aspa de abertura (" ou “) depois do título para delimitar a zona do autor
    first_quote_positions = [after_title.find(q) for q in _OPEN_QUOTES if after_title.find(q) != -1]
    first_quote_pos = min(first_quote_positions) if first_quote_positions else -1

    # 2. Autor: primeiro texto entre ( e ) depois do título e antes da abertura da letra
    author: Optional[str] = None
    author_search_region = after_title[:first_quote_pos] if first_quote_pos >= 0 else after_title
    author_match = re.search(r"\(([^()]*)\)", author_search_region)
    if author_match and author_match.group(1).strip():
        author = author_match.group(1).strip()
        after_author = after_title[author_match.end():]
    else:
        warnings.append("Autor não informado (será importado em branco).")
        after_author = after_title

    # 3. Letra: entre a primeira aspa depois do autor e a última aspa do arquivo
    open_positions = [after_author.find(q) for q in _OPEN_QUOTES if after_author.find(q) != -1]
    close_positions = [after_author.rfind(q) for q in _CLOSE_QUOTES if after_author.rfind(q) != -1]

    if not open_positions or not close_positions:
        return ParsedSongResult(
            file_path=file_path,
            file_name=file_name,
            status="error",
            messages=["Letra não encontrada entre aspas (\" \" ou “ ”)."],
            title=title,
            author=author,
            encoding_used=encoding_used,
            selected=False,
        )

    start_quote = min(open_positions)
    end_quote = max(close_positions)
    if end_quote <= start_quote:
        return ParsedSongResult(
            file_path=file_path,
            file_name=file_name,
            status="error",
            messages=["Aspas de abertura e fechamento da letra inválidas ou incompletas."],
            title=title,
            author=author,
            encoding_used=encoding_used,
            selected=False,
        )

    raw_lyrics = after_author[start_quote + 1 : end_quote]
    # Remove espaços no fim das linhas e separa estrofes por 1+ linhas em branco
    cleaned_lines = [ln.rstrip() for ln in raw_lyrics.split("\n")]
    normalized_lyrics = "\n".join(cleaned_lines).strip()

    if not normalized_lyrics:
        return ParsedSongResult(
            file_path=file_path,
            file_name=file_name,
            status="error",
            messages=["A letra entre aspas está vazia."],
            title=title,
            author=author,
            encoding_used=encoding_used,
            selected=False,
        )

    stanzas = [block.strip() for block in re.split(r"\n\s*\n+", normalized_lyrics) if block.strip()]
    if not stanzas:
        return ParsedSongResult(
            file_path=file_path,
            file_name=file_name,
            status="error",
            messages=["A letra entre aspas está vazia."],
            title=title,
            author=author,
            encoding_used=encoding_used,
            selected=False,
        )

    status = "warning" if warnings else "ok"
    return ParsedSongResult(
        file_path=file_path,
        file_name=file_name,
        status=status,
        messages=warnings,
        title=title,
        author=author,
        stanzas=stanzas,
        encoding_used=encoding_used,
        selected=True,
    )


def parse_song_txt_file(path: str | Path) -> ParsedSongResult:
    """Lê e analisa um arquivo .txt tentando UTF-8 (com ou sem BOM) e fallback cp1252/latin-1."""
    p = Path(path)
    try:
        raw_bytes = p.read_bytes()
    except Exception as e:
        return ParsedSongResult(
            file_path=str(p),
            file_name=p.name,
            status="error",
            messages=[f"Arquivo ilegível: {e}"],
            selected=False,
        )

    if not raw_bytes or not raw_bytes.strip():
        return ParsedSongResult(
            file_path=str(p),
            file_name=p.name,
            status="error",
            messages=["Arquivo vazio."],
            selected=False,
        )

    encoding_used = "utf-8"
    encoding_warning: Optional[str] = None
    try:
        content = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            content = raw_bytes.decode("cp1252")
            encoding_used = "cp1252"
        except UnicodeDecodeError:
            content = raw_bytes.decode("latin-1", errors="replace")
            encoding_used = "latin-1"
        encoding_warning = f"Arquivo não está em UTF-8; lido como {encoding_used} (verifique acentos)."

    return parse_song_txt_content(
        content=content,
        file_path=str(p),
        encoding_used=encoding_used,
        encoding_warning=encoding_warning,
    )


DuplicateResolver = Callable[[ParsedSongResult, Song], Tuple[str, bool]]


def import_parsed_songs(
    song_service: SongService,
    parsed_items: List[ParsedSongResult],
    duplicate_resolver: Optional[DuplicateResolver] = None,
) -> Dict[str, object]:
    """Importa músicas validadas em lote tratando duplicadas e falhas individuais sem interromper o lote.

    duplicate_resolver(item, existing_song) -> (action, apply_to_all)
    onde action ∈ {"skip", "replace", "keep_both"}.
    """
    imported = 0
    replaced = 0
    skipped = 0
    errors = 0
    created_ids: List[int] = []
    error_details: List[str] = []

    global_dup_action: Optional[str] = None

    for item in parsed_items:
        if not item.selected:
            continue
        if not item.is_valid:
            errors += 1
            error_details.append(f"{item.file_name}: {item.summary_message}")
            continue

        try:
            existing = song_service.find_duplicate(item.title, item.author)
            if existing is not None:
                action = global_dup_action
                if action is None:
                    if duplicate_resolver is not None:
                        action, apply_all = duplicate_resolver(item, existing)
                        if apply_all:
                            global_dup_action = action
                    else:
                        action = "skip"

                if action == "skip":
                    skipped += 1
                    continue
                elif action == "replace":
                    song_service.update_song(
                        existing.id,
                        item.title,
                        item.author,
                        existing.tom_opcional,
                        item.stanzas,
                    )
                    replaced += 1
                    if existing.id is not None:
                        created_ids.append(existing.id)
                    continue
                # "keep_both" cai no fluxo de criação abaixo

            new_id = song_service.create_song(
                titulo=item.title,
                autor=item.author,
                tom=None,
                estrofes_texto=item.stanzas,
            )
            imported += 1
            created_ids.append(new_id)
        except Exception as e:
            logger.warning("Erro ao importar '%s': %s", item.file_name, e)
            errors += 1
            error_details.append(f"{item.file_name}: {e}")

    return {
        "imported": imported,
        "replaced": replaced,
        "skipped": skipped,
        "errors": errors,
        "created_ids": created_ids,
        "error_details": error_details,
    }
