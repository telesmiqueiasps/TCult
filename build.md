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
- `--collect-all "PySide6"`: Garante a cópia de todos os plugins Qt essenciais (plataforma Windows `qwindows.dll`, decodificadores de imagem, estilos e fontes).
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
   - Abertura do telão com o botão **Iniciar Projeção** (ou janela de teste no cabeçalho).
   - Fechamento limpo do executável.

---

## 5. Distribuição para a Igreja

Para distribuir o sistema para a máquina de projeção da igreja:
1. Compacte a pasta `dist/TeleLy` em um arquivo `.zip`.
2. Extraia no computador de projeção (ex: em `C:\Program Files\TeleLy` ou na Área de Trabalho).
3. Crie um atalho na Área de Trabalho para `TeleLy.exe`.
4. Os dados e apresentações salvos ficarão automaticamente armazenados em `%APPDATA%\TeleLy`, preservando tudo mesmo se o executável for atualizado futuramente. Se houver uma instalação anterior do T-Cult, a migração ocorre de forma 100% segura e transparente na primeira inicialização.
