# Empacotamento do TeleLy com PyInstaller 📦

Este documento descreve como gerar um executável independente (`.exe`) do **TeleLy** para Windows, permitindo rodar em qualquer computador sem precisar ter o Python instalado.

---

## 1. Pré-requisitos

Instale o PyInstaller no ambiente Python:

```powershell
pip install pyinstaller
```

---

## 2. Geração do Executável

O PyInstaller empacota o código Python, a biblioteca Qt (PySide6) e o motor PyMuPDF.

### Opção A: Diretório Único (One-Folder - Recomendado para inicialização instantânea)

Gera uma pasta contendo o `TeleLy.exe` e as bibliotecas necessárias. É o modo mais rápido para abrir na hora do culto:

```powershell
pyinstaller --noconfirm --onedir --windowed `
  --name "TeleLy" `
  --icon "resources/icons/logo.ico" `
  --collect-all "PySide6" `
  --collect-all "fitz" `
  --hidden-import "PySide6.QtMultimedia" `
  --hidden-import "PySide6.QtMultimediaWidgets" `
  --hidden-import "PySide6.QtWebEngineWidgets" `
  --hidden-import "PySide6.QtWebEngineCore" `
  --hidden-import "PySide6.QtWebChannel" `
  --hidden-import "PySide6.QtPositioning" `
  --add-data "resources/bibles_seed.db;resources" `
  --add-data "resources/icons;resources/icons" `
  --add-data "scripts/generate_sample_pdf.py;scripts" `
  main.py
```

Ou usando o arquivo spec dedicado:
```powershell
pyinstaller --noconfirm TeleLy.spec
```

O executável final ficará em:
`dist/TeleLy/TeleLy.exe`

---

### Opção B: Arquivo Único Portátil (One-File)

Gera um único arquivo `TeleLy.exe` auto-extraível:

```powershell
pyinstaller --noconfirm --onefile --windowed `
  --name "TeleLy" `
  --icon "resources/icons/logo.ico" `
  --collect-all "PySide6" `
  --collect-all "fitz" `
  --hidden-import "PySide6.QtMultimedia" `
  --hidden-import "PySide6.QtMultimediaWidgets" `
  --hidden-import "PySide6.QtWebEngineWidgets" `
  --hidden-import "PySide6.QtWebEngineCore" `
  --hidden-import "PySide6.QtWebChannel" `
  --hidden-import "PySide6.QtPositioning" `
  --add-data "resources/bibles_seed.db;resources" `
  --add-data "resources/icons;resources/icons" `
  main.py
```

O arquivo gerado ficará em:
`dist/TeleLy.exe`

---

## 3. Parâmetros Utilizados e seus Motivos

- `--name "TeleLy"`: Define o nome oficial do executável como `TeleLy.exe`.
- `--noconfirm`: Sobrescreve saídas de compilações anteriores sem perguntar.
- `--windowed` (ou `-w`): Não abre a janela preta do prompt de comando (console) ao iniciar o programa, exibindo apenas a interface gráfica.
- `--collect-all "PySide6"`: Garante a cópia de todos os plugins Qt essenciais (plataforma Windows `qwindows.dll`, decodificadores de imagem `imageformats`, plugins do Qt Multimedia `plugins/multimedia`, backend FFmpeg, processo `QtWebEngineProcess.exe`, recursos `.pak`/`.dat` e traduções do Qt WebEngine).
- `--hidden-import "PySide6.QtMultimedia"` e `--hidden-import "PySide6.QtMultimediaWidgets"`: Garante que os módulos de reprodução de vídeo e seleção de dispositivos de áudio sejam empacotados no `.exe`.
- `--hidden-import "PySide6.QtWebEngineWidgets"` / `"PySide6.QtWebEngineCore"` / `"PySide6.QtWebChannel"` / `"PySide6.QtPositioning"`: Garante que a janela de **Pesquisar música na web** funcione no `.exe` (incluindo `QtWebEngineProcess.exe`, recursos e traduções).
  > **Nota sobre tamanho do pacote**: incluir o **Qt WebEngine** (motor Chromium) aumenta consideravelmente o tamanho final do instalador/pasta empacotada (cerca de 150 a 200 MB adicionais). Recomenda-se usar o modo **One-Folder (`--onedir`)** para inicialização rápida.
- `--collect-all "fitz"`: Inclui os binários C++ e dados do PyMuPDF para renderização offline de PDFs.
- `--add-data "resources/bibles_seed.db;resources"`: Inclui o banco semente com as 4 versões da Bíblia (ARA, ACF, NAA, NVI), normalizadas com 66 livros e FTS5.
- `--add-data "resources/icons;resources/icons"`: Inclui o conjunto de ícones e logotipos em modo claro e escuro (`logo.png`, `logo_escuro.png`).
- `main.py`: Arquivo de entrada principal do projeto.

---

## 4. Testando o Executável Gerado

1. Abra a pasta `dist/TeleLy/` (ou execute `dist/TeleLy.exe`).
2. Dê dois cliques em `TeleLy.exe`.
3. Verifique:
   - Abertura da janela do operador com título **TeleLy** e ícone na barra de tarefas.
   - Migração automática da pasta `%APPDATA%\T-Cult` para `%APPDATA%\TeleLy` caso exista dados antigos.
   - Importação de um PDF de teste.
   - Importação e projeção de uma imagem PNG/JPG na aba **Imagens**.
   - **Verificação de vídeo no `.exe`**: abra a aba **Vídeos**, importe e reproduza um arquivo **MP4 (H.264 + AAC)**, confirmando imagem na pré-visualização, na janela de teste/espelho e áudio sem duplicação.
   - **Verificação da pesquisa web de música no `.exe`**: na aba **Músicas & Louvores**, clique em **Nova Música → Pesquisar na web**, pesquise uma música, selecione a letra e clique em **Usar texto selecionado**, confirmando abertura do formulário preenchido e salvamento no catálogo.
   - Abertura do telão com o botão **Iniciar Projeção** (ou janela de teste no cabeçalho).
   - Fechamento limpo do executável.

---

## 5. Distribuição para a Igreja

Para distribuir o sistema para a máquina de projeção da igreja:
1. Compacte a pasta `dist/TeleLy` em um arquivo `.zip`.
2. Extraia no computador de projeção (ex: em `C:\Program Files\TeleLy` ou na Área de Trabalho).
3. Crie um atalho na Área de Trabalho para `TeleLy.exe`.
4. Os dados e apresentações salvos ficarão automaticamente armazenados em `%APPDATA%\TeleLy`, preservando tudo mesmo se o executável for atualizado futuramente. Se houver uma instalação anterior do T-Cult, a migração ocorre de forma 100% segura e transparente na primeira inicialização.
