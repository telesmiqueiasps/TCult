# TeleLy 🖥️⛪

**TeleLy** (anteriormente T-Cult) é um sistema desktop **100% offline** desenvolvido em Python e PySide6 (Qt) para projeção em cultos e eventos religiosos (slides de pregação em PDF, leitura bíblica e letras de músicas).

Projetado especificamente para operadores em cabines de som/projeção: interface moderna e limpa (sem emojis que viram retângulos no Windows), suporte nativo a múltiplos monitores (detecção automática de Data Show/projetor) e um avançado **sistema de pilha de camadas** que permite projetar versículos ou letras por cima de um slide em exibição sem perder a posição da pregação.

---

## 🚀 Principais Recursos

- **100% Offline**: Sem qualquer dependência de nuvem ou internet durante o culto.
- **Identidade Visual e Logotipo Dinâmico**:
  - Cabeçalho limpo exibindo **apenas o logotipo** em imagem com altura proporcional (~34 px), sem textos redundantes ou indicativo de versão no topo.
  - Troca instantânea de imagem conforme o tema: `resources/icons/logo.png` no tema claro e `resources/icons/logo_escuro.png` no tema escuro, com fallback automático seguro.
  - Versão do sistema e créditos exibidos exclusivamente no rodapé rolável da aba Configurações.
- **Abas Principais Sempre em Azul Sólido**:
  - As 4 abas (*Apresentações*, *Bíblia*, *Músicas*, *Configurações*) utilizam botões em azul sólido (`#2563eb`) em qualquer tema, garantindo que os ícones brancos fiquem sempre bem visíveis.
  - Aba ativa destacada em azul-marinho (`#172554`) com linha inferior de acento (`#60a5fa`). Efeito hover em tom intermediário (`#1d4ed8`).
- **Barra de Controles de Apresentações Adaptável ao Tema**:
  - Barra inferior de navegação de slides acompanha o tema ativo: fundo branco com borda sutil no tema claro e fundo escuro no tema escuro.
  - Seletor numérico de slides (spinbox) totalmente corrigido: altura adequada, setas integradas visíveis e rótulos legíveis.
  - Botão de projeção destacado em verde (`.btn-live`).
  - Cards de pré-visualização (*Em transmissão agora* e *Próximo*) com bordas e fundos perfeitamente harmonizados nos dois modos.
- **Configurações Travadas com Botão Editar e Proteção de Scroll**:
  - A aba Configurações abre **travada por padrão** (somente leitura legível), evitando alterações involuntárias por rolagem de mouse sobre combos ou sliders.
  - Botão **Editar Configurações** na barra fixa inferior: ao clicar, libera os campos e exibe **Salvar** e **Cancelar**.
  - **Cancelar** descarta edições e restaura exatamente os valores do instantâneo inicial (incluindo tema visual caso tenha sido pré-visualizado).
  - Bloqueio de roda do mouse (*wheelEvent*) em combos e spinboxes quando não possuírem foco ativo, assegurando rolagem suave da página sem alterar dados acidentalmente.
  - Alerta ao tentar trocar de aba ou fechar o sistema com alterações não salvas: opções de *Salvar*, *Descartar* ou *Cancelar*.
  - Botão "Abrir pasta" sempre acessível; seletores de planos de fundo liberados durante o modo de edição.
- **Remoção Completa de Apresentação da Biblioteca**:
  - Botão dedicado **Remover Apresentação** em estilo vermelho de perigo (`.btn-danger`), tecla `Delete` com foco na biblioteca e item no menu de contexto (botão direito).
  - Exclusão completa em cascata: registro e slides no SQLite e imagens renderizadas em cache no disco (`cache/slides/<id>`).
  - Confirmação explícita com aviso de que o arquivo PDF original do usuário **não** será apagado.
  - Limpeza total da tela caso a apresentação removida esteja aberta: zera miniaturas, controles ("de 0") e painéis de pré-visualização.
  - Verificação de segurança: se a apresentação estiver sendo exibida no telão, o sistema solicita confirmação para encerrar a projeção antes da remoção.
  - Seleção automática da apresentação vizinha restante.
- **Ações de Teste Discretas no Canto Superior Direito**:
  - Botões **Janela de Teste** e **Testar Overlay** posicionados discretamente no canto superior direito do cabeçalho em estilo *ghost* (plano/suave), com tooltips informativos e sem poluir as abas.
  - Indicador de status do telão (*Telão: DESATIVADO* / *Telão: AO VIVO*) integrado junto às ações.
- **Migração Segura de Dados (%APPDATA%/T-Cult → %APPDATA%/TeleLy)**:
  - Nova pasta padrão de dados: `%APPDATA%/TeleLy` (ou variável `TELELY_DATA_DIR`).
  - Na primeira inicialização, se a pasta legada `T-Cult` existir e a pasta `TeleLy` não, o sistema copia com segurança banco de dados, cache de imagens, fundos e histórico, valida a integridade e registra marcador sem nunca apagar os arquivos antigos.
- **Importação de Slides em PDF**:
  - Lê páginas via **PyMuPDF (fitz)** com altíssima nitidez (DPI Full HD / 4K configurável).
  - Processamento assíncrono em fila e segundo plano sem travar a interface.
- **Aba Bíblia com Espaço Total, Otimizada para 1366x768 e 1080p**:
  - Atalhos rápidos (`Ctrl+L` e `F6`) para focar busca bíblica de qualquer lugar.
  - Digitação direta abre o Modal de Busca Bíblica Rápida sem perda de foco.
  - Grade dinâmica de capítulos (Salmos 150 cabe sem rolagem vertical).
  - Controles de fonte bíblica (`A-` e `A+`) com auto-repeat e limites estritos.
- **Aba Músicas com Repertório do Dia e Gestão Completa**:
  - Adicionar, editar letra e tom, reordenar por drag-and-drop e excluir com segurança.
  - Tecla `Delete` no repertório remove do dia preservando o catálogo.

---

## ⌨️ Atalhos de Teclado do Operador

| Tecla / Atalho | Contexto / Ação |
| :--- | :--- |
| `Ctrl+L` ou `F6` | **Global**: Alterna para a aba Bíblia, foca a **Referência Rápida** e seleciona o texto. |
| `A-Z` / `1-3` (digitação direta) | **Na aba Bíblia**: Abre o modal de busca rápida bíblica pré-preenchido com a letra/número. |
| `→` / `Espaço` | **Contextual**: <br>• Na aba Slides: avança para o próximo slide.<br>• Na aba Músicas com overlay ativo: avança para a próxima estrofe.<br>• Na aba Bíblia com overlay ativo: avança para o próximo versículo.<br>*Nota: Suspenso enquanto o operador digita em campos de texto.* |
| `←` | **Contextual**: Volta slide, estrofe ou versículo anterior. |
| `PageDown` / `PageUp` | **Global**: Avança e volta **sempre** a apresentação de slides de base. |
| `Home` / `End` | Primeiro / último slide da apresentação base. |
| `B` / `W` | Blackout (preto) e Whiteout (branco) instantâneos (nas abas Slides, Músicas e Configurações). |
| `Ctrl+B` / `Ctrl+W` | **Global**: Blackout e Whiteout funcionais em qualquer aba, inclusive na aba Bíblia. |
| `Delete` | **Na lista de Apresentações**: Abre confirmação para remover a apresentação selecionada.<br>**Na lista do Repertório do Dia**: Remove a música selecionada apenas do dia.<br>**Na lista do Catálogo**: Abre a confirmação para exclusão da música do catálogo. |
| `Esc` | **Consistente**: <br>• No modal de busca: fecha o modal sem encerrar a projeção.<br>• Dentro de campo de busca/texto: limpa o campo digitado.<br>• Com overlay ativo e **sem slides** na base: encerra a projeção por completo.<br>• Com overlay ativo e **apresentação de slides ativa**: fecha o overlay e volta ao slide de base. |

---

## 🧪 Roteiro de Testes Manuais

### 1. Logotipo Dinâmico no Cabeçalho e Créditos
1. Inicie o sistema no tema claro: o cabeçalho superior esquerdo deve mostrar **apenas a imagem do logotipo** (`logo.png`) em altura ~34 px, sem texto ao lado e sem indicação de versão.
2. Vá até a aba **Configurações & Telas**, clique em **Editar Configurações**, troque o tema para **Modo Escuro** e clique em **Salvar**.
3. **Resultado esperado**: o logotipo do cabeçalho alterna imediatamente para a versão com traços claros (`logo_escuro.png`). O rodapé de créditos de Configurações também exibe o logo atualizado e o texto `TeleLy v0.1.0`.

### 2. Abas Principais em Azul Sólido Fixo
1. Observe a barra de abas no tema claro e no tema escuro.
2. **Resultado esperado**: as abas permanecem em azul sólido (`#2563eb`), com texto branco e ícones brancos nítidos. A aba selecionada ganha tom azul-marinho (`#172554`) e detalhe inferior destacado.

### 3. Barra Inferior da Aba Apresentações no Tema Claro e Escuro
1. Abra a aba **Apresentações / Slides** no modo claro.
2. **Resultado esperado**: a barra inferior possui fundo branco e borda suave. O campo numérico *Slide* (spinbox) tem altura confortável de 30 px, setas visíveis e sem bordas soltas. O botão *Iniciar Projeção* permanece em verde.
3. Alterne para o modo escuro: a barra passa a ter fundo escuro harmonizado.

### 4. Configurações Travadas, Edição e Proteção de Rolagem
1. Entre na aba **Configurações & Telas**: todos os campos (tema, monitores, DPI, fundos) iniciam **desabilitados**.
2. Role o mouse sobre os combos: nenhum valor é alterado.
3. O botão **Abrir Pasta de Dados no Explorer** permanece habilitado e funcional.
4. Clique em **Editar Configurações**: os botões da barra inferior mudam para **Salvar** e **Cancelar**, e os campos são liberados.
5. Altere o DPI para 300 e clique em **Cancelar**: o valor volta a 150 e os campos são travados novamente.
6. Clique em **Editar Configurações**, altere o DPI para 200, e tente clicar na aba *Bíblia* ou fechar o app:
7. **Resultado esperado**: uma janela de confirmação pergunta se deseja *Salvar*, *Descartar* ou *Cancelar*. Ao clicar em *Salvar*, as alterações são salvas e a aba muda.

### 5. Remoção Completa de Apresentação
1. Na aba **Apresentações / Slides**, importe um PDF ou selecione uma apresentação existente.
2. Verifique os slides carregados na grade e nos painéis *Em transmissão agora* e *Próximo*.
3. Clique no botão vermelho **Remover Apresentação** (ou pressione a tecla `Delete` com a lista selecionada).
4. **Resultado esperado**: exibe confirmação avisando expressamente que o PDF original não será apagado.
5. Confirme a remoção: a apresentação é excluída do banco SQLite e da pasta `cache/slides`.
6. Se a apresentação excluída estava aberta: a grade de miniaturas esvazia, o contador zera ("de 0") e os painéis de pré-visualização retornam ao estado vazio. Se houver outra apresentação na biblioteca, o vizinho é selecionado.
7. Com a projeção no telão ativa com slides: clique em remover. O sistema pergunta se deseja interromper a projeção e remover.

### 6. Botões de Teste Discretos no Canto Superior Direito
1. Olhe para o canto superior direito do cabeçalho da janela principal.
2. **Resultado esperado**: os botões **Janela de Teste** e **Testar Overlay** encontram-se discretos com estilo plano/ghost e fonte suave, ao lado de **Telão: DESATIVADO / AO VIVO**.
3. Clique em **Janela de Teste**: a janela espelho 16:9 abre normalmente com título `TeleLy - Janela de Teste / Espelho (16:9)`.
4. Clique em **Testar Overlay**: o versículo de teste sobrepõe a tela normalmente.

### 7. Migração de Dados da Pasta T-Cult
1. Para validar a migração de um usuário antigo: feche o app, crie a pasta `%APPDATA%\T-Cult\data` contendo um banco `tcult.db`.
2. Garanta que `%APPDATA%\TeleLy` não exista (ou esteja vazia).
3. Inicie o TeleLy: a pasta `%APPDATA%\TeleLy` é criada com todos os dados copiados e validados, marcada com `.migrated_from_legacy`, enquanto a pasta `%APPDATA%\T-Cult` é preservada intacta.
