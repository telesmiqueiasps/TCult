"""Testes automatizados para:
1. Modal 'Nova Música' com três caminhos (Digitar manualmente, Pesquisar na web, Importar .txt).
2. Parser de arquivos .txt (válido, sem autor, sem título, sem aspas, letra vazia, arquivo vazio,
   aspas internas, várias linhas em branco, Windows/Unix, UTF-8 com BOM, cp1252, aspas curvas).
3. Importação em lote com duplicatas (pular, substituir, manter ambas) e arquivo inválido no meio.
4. Normalização de texto web (\\u2029, \\u00a0, espaços finais, excesso de linhas em branco).
5. Fallback quando WebEngine está indisponível e fluxo 'Usar texto selecionado' abrindo o cadastro preenchido.
"""
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMessageBox

from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.repertoire_repo import RepertoireRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.song_repo import SongRepository
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService
from app.services.song_txt_parser import (
    SAMPLE_SONG_TXT_TEMPLATE,
    import_parsed_songs,
    normalize_captured_lyrics,
    parse_song_txt_content,
    parse_song_txt_file,
)
from app.ui.pages.songs_page import SongDialog, SongsPage
from app.ui.widgets.new_song_choice_dialog import NewSongChoiceDialog
from app.ui.widgets.txt_import_dialogs import TxtImportInstructionsDialog, TxtImportPreviewDialog
from app.ui.widgets.web_song_search_dialog import (
    WebSongSearchDialog,
    build_search_url,
    suggest_song_title,
)


# ==============================================================================
# 1. MODAL "NOVA MÚSICA" COM TRÊS OPÇÕES
# ==============================================================================


def test_new_song_choice_dialog_three_options_and_cancel(qapp):
    """Modal exibe as três opções em cartões e retorna a escolha correta ou None ao cancelar/Esc."""
    # 1. Digitar manualmente
    dlg1 = NewSongChoiceDialog()
    assert "Digitar manualmente" in dlg1.btn_manual.text()
    assert "Pesquisar na web" in dlg1.btn_web.text()
    assert "Importar arquivos .txt" in dlg1.btn_txt.text()
    dlg1.btn_manual.click()
    assert dlg1.result() == QDialog.Accepted
    assert dlg1.selected_choice == NewSongChoiceDialog.CHOICE_MANUAL

    # 2. Pesquisar na web
    dlg2 = NewSongChoiceDialog()
    dlg2.btn_web.click()
    assert dlg2.result() == QDialog.Accepted
    assert dlg2.selected_choice == NewSongChoiceDialog.CHOICE_WEB

    # 3. Importar arquivos .txt
    dlg3 = NewSongChoiceDialog()
    dlg3.btn_txt.click()
    assert dlg3.result() == QDialog.Accepted
    assert dlg3.selected_choice == NewSongChoiceDialog.CHOICE_TXT

    # 4. Cancelar / Esc
    dlg4 = NewSongChoiceDialog()
    dlg4.btn_cancel.click()
    assert dlg4.result() == QDialog.Rejected
    assert dlg4.selected_choice is None

    dlg5 = NewSongChoiceDialog()
    QTest.keyClick(dlg5, Qt.Key_Escape)
    assert dlg5.selected_choice is None


# ==============================================================================
# 2. ANALISADOR (PARSER) DE ARQUIVOS .TXT
# ==============================================================================


def test_parser_valid_file():
    res = parse_song_txt_content(SAMPLE_SONG_TXT_TEMPLATE, "valida.txt")
    assert res.status == "ok"
    assert res.is_valid is True
    assert res.title == "Título da música"
    assert res.author == "Autor"
    assert len(res.stanzas) == 2
    assert res.stanzas[0] == "Primeira estrofe, linha 1\nPrimeira estrofe, linha 2"
    assert res.stanzas[1] == "Segunda estrofe, linha 1\nSegunda estrofe, linha 2"


def test_parser_missing_author_gives_warning_and_imports_empty():
    content = '[Agnus Dei]\n"Aleluia, aleluia\n\nSanto, Santo"'
    res = parse_song_txt_content(content, "sem_autor.txt")
    assert res.status == "warning"
    assert res.is_valid is True
    assert res.title == "Agnus Dei"
    assert res.author is None
    assert len(res.stanzas) == 2


def test_parser_error_cases():
    # Sem título
    r1 = parse_song_txt_content('(Autor)\n"Letra aqui"', "sem_titulo.txt")
    assert r1.status == "error" and "Título" in r1.summary_message

    # Sem aspas
    r2 = parse_song_txt_content("[Titulo]\n(Autor)\nLetra sem aspas", "sem_aspas.txt")
    assert r2.status == "error" and "aspas" in r2.summary_message.lower()

    # Letra vazia
    r3 = parse_song_txt_content('[Titulo]\n(Autor)\n"   \n\n  "', "letra_vazia.txt")
    assert r3.status == "error" and "vazia" in r3.summary_message.lower()

    # Arquivo vazio
    r4 = parse_song_txt_content("   \n  ", "vazio.txt")
    assert r4.status == "error" and "vazio" in r4.summary_message.lower()


def test_parser_internal_quotes_multiple_blank_lines_and_line_endings():
    # Aspas internas + múltiplas linhas em branco + quebras Windows (\r\n)
    content_win = (
        "[Fala Senhor]\r\n"
        "(Ministério Teste)\r\n"
        '"Ele disse "Vinde a mim"\r\n'
        'E eu "descansarei" em paz\r\n'
        "\r\n\r\n\r\n"
        'Segunda estrofe com "citação" interna"\r\n'
    )
    res_win = parse_song_txt_content(content_win, "win.txt")
    assert res_win.status == "ok"
    assert len(res_win.stanzas) == 2
    assert 'Ele disse "Vinde a mim"' in res_win.stanzas[0]
    assert 'Segunda estrofe com "citação" interna' in res_win.stanzas[1]

    # Quebras Unix (\n)
    content_unix = content_win.replace("\r\n", "\n")
    res_unix = parse_song_txt_content(content_unix, "unix.txt")
    assert res_unix.status == "ok"
    assert res_unix.stanzas == res_win.stanzas


def test_parser_curly_quotes():
    content = "[Louvor Curvo]\n(Autor Curvo)\n\u201cPrimeira linha\n\nSegunda estrofe\u201d"
    res = parse_song_txt_content(content, "curvas.txt")
    assert res.status == "ok"
    assert res.title == "Louvor Curvo"
    assert res.author == "Autor Curvo"
    assert res.stanzas == ["Primeira linha", "Segunda estrofe"]


def test_parser_utf8_bom_and_cp1252_files(tmp_path):
    # UTF-8 com BOM
    f_bom = tmp_path / "bom.txt"
    f_bom.write_bytes('\ufeff[Canção da Manhã]\n(João)\n"Bênção e proteção"'.encode("utf-8"))
    res_bom = parse_song_txt_file(f_bom)
    assert res_bom.status == "ok"
    assert res_bom.title == "Canção da Manhã"
    assert res_bom.author == "João"
    assert res_bom.stanzas == ["Bênção e proteção"]

    # cp1252 -> lê com aviso
    f_cp = tmp_path / "cp1252.txt"
    f_cp.write_bytes('[Coração Grato]\n(José)\n"Ações de graças"'.encode("cp1252"))
    res_cp = parse_song_txt_file(f_cp)
    assert res_cp.status == "warning"
    assert res_cp.encoding_used == "cp1252"
    assert "cp1252" in res_cp.summary_message
    assert res_cp.title == "Coração Grato"
    assert res_cp.stanzas == ["Ações de graças"]


# ==============================================================================
# 3. IMPORTAÇÃO EM LOTE COM DUPLICATAS E ARQUIVO INVÁLIDO NO MEIO
# ==============================================================================


def test_batch_import_duplicates_skip_replace_keep_both_and_invalid_in_middle(tmp_path):
    set_custom_db_path(tmp_path / "batch_txt.db")
    run_migrations()

    repo = SongRepository()
    service = SongService(repo=repo, repertoire_repo=RepertoireRepository())

    # Música pré-existente no catálogo
    existing_id = service.create_song("Grandioso És Tu", "Stuart K. Hine", "G", ["Estrofe antiga"])

    dup_item = parse_song_txt_content(
        '[Grandioso És Tu]\n(Stuart K. Hine)\n"Estrofe nova 1\n\nEstrofe nova 2"', "dup.txt"
    )
    bad_item = parse_song_txt_content("sem titulo e sem aspas", "invalida.txt")
    bad_item.selected = True  # mesmo se marcado, erro é contabilizado sem travar o lote
    new_item = parse_song_txt_content('[Música Nova]\n(Autor Novo)\n"Aleluia"', "nova.txt")

    # Caso 1: Pular duplicata + arquivo inválido + música nova
    res_skip = import_parsed_songs(service, [dup_item, bad_item, new_item], duplicate_resolver=lambda i, e: ("skip", False))
    assert res_skip["imported"] == 1
    assert res_skip["skipped"] == 1
    assert res_skip["errors"] == 1
    assert service.get_song(existing_id).estrofes[0].texto == "Estrofe antiga"

    # Caso 2: Substituir duplicata
    res_replace = import_parsed_songs(service, [dup_item], duplicate_resolver=lambda i, e: ("replace", False))
    assert res_replace["replaced"] == 1
    updated = service.get_song(existing_id)
    assert len(updated.estrofes) == 2
    assert updated.estrofes[0].texto == "Estrofe nova 1"

    # Caso 3: Manter ambas
    res_keep = import_parsed_songs(service, [dup_item], duplicate_resolver=lambda i, e: ("keep_both", False))
    assert res_keep["imported"] == 1
    matches = [s for s in service.list_songs("Grandioso És Tu") if s.titulo == "Grandioso És Tu"]
    assert len(matches) == 2


def test_txt_instructions_and_preview_dialogs(qapp):
    """Valida diálogos de instruções (texto exato) e tabela de pré-visualização."""
    instr = TxtImportInstructionsDialog()
    assert "[Título da música]" in instr.txt_example.toPlainText()
    assert "(Autor)" in instr.txt_example.toPlainText()
    instr.close()

    ok_item = parse_song_txt_content(SAMPLE_SONG_TXT_TEMPLATE, "ok.txt")
    err_item = parse_song_txt_content("vazio sem nada", "erro.txt")
    prev = TxtImportPreviewDialog([ok_item, err_item])
    assert prev.table.rowCount() == 2
    assert prev._checkboxes[0].isChecked() is True
    assert prev._checkboxes[1].isEnabled() is False
    prev.close()


# ==============================================================================
# 4. NORMALIZAÇÃO DO TEXTO CAPTURADO DA WEB
# ==============================================================================


def test_normalize_captured_lyrics_web_text():
    raw = "  Primeira linha\u00a0com NBSP   \u2029Segunda linha  \u2029\u2029\u2029\u2029Terceira estrofe\r\nQuarta linha   \n\n\n\nQuinta  "
    norm = normalize_captured_lyrics(raw)
    assert "\u2029" not in norm
    assert "\u00a0" not in norm
    assert "\n\n\n" not in norm
    assert norm == (
        "Primeira linha com NBSP\n"
        "Segunda linha\n\n"
        "Terceira estrofe\n"
        "Quarta linha\n\n"
        "Quinta"
    )


def test_build_search_url_and_title_suggestion():
    assert "duckduckgo.com/?q=letra+grandioso" in build_search_url("grandioso").lower()
    assert build_search_url("https://letras.mus.br/hinario") == "https://letras.mus.br/hinario"
    assert build_search_url("letras.mus.br/teste") == "https://letras.mus.br/teste"
    with pytest.raises(ValueError):
        build_search_url("file:///C:/Windows/win.ini")

    assert suggest_song_title("letra grandioso es tu", "") == "Grandioso Es Tu"
    assert suggest_song_title("https://letras.mus.br/x", "Agnus Dei - LETRAS.MUS.BR") == "Agnus Dei"


# ==============================================================================
# 5. FALLBACK SEM WEBENGINE E FLUXO "USAR TEXTO SELECIONADO"
# ==============================================================================


def test_web_search_fallback_when_webengine_unavailable(qapp):
    """Quando QWebEngine está indisponível, abre em modo fallback com navegador padrão e área de transferência."""
    with patch("app.ui.widgets.web_song_search_dialog.is_webengine_available", return_value=False):
        dlg = WebSongSearchDialog()
        assert dlg.is_fallback_mode is True
        assert dlg.web_view is None
        assert "Colar letra" in dlg.btn_use_clipboard.text()
        assert "direitos autorais" in dlg.lbl_copyright.text().lower()

        # Simula área de transferência com texto contendo \u2029 e \u00a0
        with patch("PySide6.QtGui.QGuiApplication.clipboard") as mock_clip:
            mock_clip.return_value.text.return_value = "Estrofe\u00a01\u2029\u2029\u2029Estrofe 2"
            dlg.txt_address.setText("Porque Ele Vive")
            dlg.btn_use_clipboard.click()

        assert dlg.result() == QDialog.Accepted
        assert dlg.captured_lyrics == "Estrofe 1\n\nEstrofe 2"
        assert dlg.captured_title == "Porque Ele Vive"


def test_web_search_use_selected_text_opens_prefilled_song_dialog(qapp, tmp_path):
    """Simula 'Usar texto selecionado' no diálogo web e valida abertura do SongDialog preenchido."""
    set_custom_db_path(tmp_path / "web_flow.db")
    run_migrations()

    # Cria WebSongSearchDialog sem instanciar Chromium real, injetando web_view simulado
    with patch("app.ui.widgets.web_song_search_dialog.is_webengine_available", return_value=False):
        web_dlg = WebSongSearchDialog()

    fake_page = MagicMock()
    fake_page.selectedText.return_value = "Senhor meu Deus\u2029Quando eu maravilhado\u2029\u2029\u2029Então minh'alma canta"
    fake_page.title.return_value = "Grandioso És Tu - LETRAS.MUS.BR"
    fake_view = MagicMock()
    fake_view.page.return_value = fake_page
    web_dlg.web_view = fake_view

    # Executa captura do texto selecionado
    web_dlg._on_use_selected_text()
    assert web_dlg.result() == QDialog.Accepted
    assert web_dlg.captured_title == "Grandioso És Tu"
    assert web_dlg.captured_lyrics == "Senhor meu Deus\nQuando eu maravilhado\n\nEntão minh'alma canta"

    # Valida que SongDialog abre preenchido com título sugerido, autor em branco e opção de repertório
    song_dlg = SongDialog(
        prefill_title=web_dlg.captured_title,
        prefill_author="",
        prefill_lyrics=web_dlg.captured_lyrics,
        show_add_to_repertoire=True,
    )
    assert song_dlg.txt_title.text() == "Grandioso És Tu"
    assert song_dlg.txt_author.text() == ""
    assert song_dlg.txt_lyrics.toPlainText() == web_dlg.captured_lyrics
    assert not song_dlg.chk_add_to_repertoire.isHidden()

    song_dlg.chk_add_to_repertoire.setChecked(True)
    title, author, tone, stanzas = song_dlg.get_data()
    assert title == "Grandioso És Tu"
    assert author is None
    assert len(stanzas) == 2
    song_dlg.close()
