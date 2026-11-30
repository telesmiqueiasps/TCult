# T-Cult 🖥️⛪

**T-Cult** é um sistema desktop **100% offline** desenvolvido em Python e PySide6 (Qt) para projeção em cultos e eventos religiosos (slides de pregação em PDF, leitura bíblica e letras de músicas).

Projetado especificamente para operadores em cabines de som/projeção: interface escura e limpa (sem emojis que viram retângulos no Windows), suporte nativo a múltiplos monitores (detecção automática de Data Show/projetor) e um avançado **sistema de pilha de camadas** que permite projetar versículos ou letras por cima de um slide em exibição sem perder a posição da pregação.

---

## 🚀 Principais Recursos

- **100% Offline**: Sem qualquer dependência de nuvem ou internet durante o culto.
- **Importação de Slides em PDF**:
  - Lê todas as páginas com **PyMuPDF (fitz)** com altíssima nitidez (Full HD / 4K configurável).
  - Não depende de Poppler nem de binários externos instalados no Windows.
  - Processamento assíncrono em segundo plano (não trava a interface).
- **Projeção em Segunda Tela e Modo Teste/Espelho**:
  - Janela em tela cheia sem bordas (*frameless*) aberta automaticamente no monitor secundário.
  - **Auto-abertura**: ao projetar um versículo ou música com a projeção fechada, ela é aberta automaticamente.
  - **Janela de Teste / Espelho 16:9**: botão dedicado na barra superior que abre uma janela espelho flutuante redimensionável (16:9) refletindo exatamente o telão, útil para operadores com monitor único ou para conferência em dois monitores.
  - Configuração opcional: *"Sempre abrir janela de teste junto com a projeção"*.
- **Painel Duplo de Pré-visualização (`LivePreviewPanel`) na Aba Slides**:
  - **Em transmissão agora**: exibe o que está no projetor neste instante (overlay ativo, slide base, ou tela preta/branca).
  - **Próximo slide**: pré-visualização do próximo slide da apresentação base com proporção preservada.
- **Aba Bíblia com Espaço Total, Otimizada para 1366x768 e 1080p**:
  - **Atalhos Rápidos (`Ctrl+L` e `F6`)**: alternam imediatamente para a aba Bíblia e focam o campo de busca de livro com o texto selecionado, a partir de qualquer ponto do aplicativo.
  - **Digitação Direta na Aba Bíblia**: ao pressionar qualquer letra (incluindo B e W) ou número ("1", "2") enquanto navega na aba Bíblia, abre-se instantaneamente o **Modal de Busca Bíblica Rápida** em destaque, permitindo selecionar Livro → Capítulo → Versículo só com teclado.
  - **Regras Inteligentes de Avanço de Livro**:
    - Nunca avança com menos de 2 caracteres.
    - Avança imediatamente ao identificar um único livro candidato (ex: `ap`, `tg`).
    - Ao digitar uma sigla exata com múltiplos candidatos (ex: `jo`), aguarda ~600 ms sem digitar, ou avança imediatamente com espaço, dígito, Enter ou Tab.
  - **Fluxo com Teclado Sem Perda de Foco**: Enter no versículo no modal fecha e pré-seleciona na lista; um novo Enter na lista projeta no telão. A tecla `Esc` no modal apenas o fecha, sem interromper nem fechar a projeção ativa.
  - **Capítulos Visíveis Sem Rolagem (inclusive Salmos 150)**: grade dinâmica que calcula colunas e tamanhos (10 colunas e botões compactos para mais de 60 capítulos), garantindo visibilidade total sem rolagem vertical em telas de 1366x768.
  - **Lista de Versículos com Word-Wrap e Sem Rolagem Horizontal**: quebra automática de linha sem nenhuma barra de rolagem horizontal.
  - **Persistência de Splitter**: lembra as proporções das colunas ajustadas pelo usuário (`bible_splitter_state`).
  - **Controles de Fonte Bíblica (`A-` e `A+`)**: botões com largura mínima de 44px, contraste nítido, auto-repeat ao segurar pressionado e limites estritos de 20 pt a 150 pt (passo de 4 pt), além do botão `Padrão` (42 pt).
- **Aba Músicas com Espaço Maximizado, Repertório do Dia e Gerenciamento Completo**:
  - Catálogo geral, repertório do dia ("Músicas do dia") e faixa de estrofes/cards.
  - **Tecla `Delete` no Repertório**: remove a música selecionada apenas do repertório do dia (sem apagar do catálogo), renormaliza a ordem e seleciona automaticamente o item vizinho.
  - **Editar e Excluir do Catálogo**:
    - Botões dedicados e menus de contexto (botão direito) no Catálogo ("Editar música", "Excluir do catálogo", "Adicionar ao dia") e no Repertório ("Editar música", "Remover do dia").
    - **Editar**: abre o diálogo preenchido com título, autor, tom e letra, reprocessando as estrofes por linha em branco (`\n\n`) e atualizando a projeção caso seja a música no ar.
    - **Excluir com Segurança**: informa em quantos repertórios a música está inserida antes de remover em cascata; bloqueia a exclusão se a música estiver em projeção ativa no momento.
  - **Cores Semânticas dos Botões**:
    - *Adicionar ao dia*: Verde (`.btn-success`).
    - *Excluir*: Vermelho (`.btn-danger`).
    - *Limpar*: Amarelo claro com texto escuro (`.btn-warning`).
    - *Editar*: Azul (`.btn-edit`).
  - **Arrastar para Reordenar (Drag & Drop)**: permite reordenar as músicas do repertório arrastando com o mouse, atualizando `repertorio_itens.ordem` sem interromper a música projetada.
  - **Cards de projeção maiores** com texto limpo: sem rótulos de "Estrofe 1", "Refrão" ou "Ponte".
  - Primeiro slide de título destacado com autor; estrofes limpas nos slides seguintes.
  - Controles de fonte de música com botões `A-`, `A+` e `Padrão`.
- **Modo Claro Moderno (Light Theme) por Padrão e Alternância de Temas**:
  - Sistema com fundo claro e limpo por padrão (foco no branco `#ffffff` e tons suaves), garantindo alto contraste e legibilidade.
  - Seletor em **Configurações & Telas** para alternar entre *Modo Claro (Padrão)* e *Modo Escuro*, aplicando instantaneamente e salvando a preferência no banco de dados (`theme_mode`).
- **Identidade Visual, Ícones e Logo**:
  - Ícone oficial do sistema `logo.ico` na barra de tarefas do Windows (com `AppUserModelID`), na janela principal e nas janelas de projeção/teste.
  - Logo oficial `logo.png` exibido com destaque no cabeçalho superior ao lado do título.
  - Ícones padronizados de 22 px em todas as abas (`slide.png`, `biblia.png`, `musicas.png`, `config.png`) e botões de ação (`importar.png`, `buscar.png`), com tolerância total a arquivos ausentes.
- **Créditos do Sistema**:
  - Seção discreta no final da aba Configurações com logo e os créditos:
    `Sistema desenvolvido por Miquéias Teles, 2026.`
    `Todos os direitos reservados.`
    `T-Cult v0.1.0`
- **Aba de Configurações Totalmente Rolável**:
  - Envolvida em `QScrollArea` vertical para que todas as seções (Aparência/Tema, Monitores, Resolução, Fundos, Armazenamento, Bíblias e Créditos) fiquem acessíveis confortavelmente em telas menores (1366x768).
  - Botão *"Salvar Configurações"* fixo na barra de rodapé fora do scroll.
- **Eliminação de Emojis e Símbolos Quebrados**:
  - Remoção de emojis Unicode substituídos por texto limpo ou rótulos padronizados, evitando quadrados vazios no Windows.
  - Barra de rolagem escura estilizada eliminando o padrão stippled/quadriculado do Windows.
- **Resolução de Conflito de Efeitos (`B` e `W`)**:
  - Na aba Bíblia, `B` e `W` iniciam a busca rápida de livros.
  - Para blackout e whiteout na aba Bíblia ou globalmente, use `Ctrl+B` e `Ctrl+W` ou os botões de ação da barra superior.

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
| `Delete` | **Na lista do Repertório do Dia**: Remove a música selecionada apenas do dia (não apaga do catálogo).<br>**Na lista do Catálogo**: Abre a confirmação para exclusão da música do catálogo. |
| `Esc` | **Consistente**: <br>• No modal de busca: fecha o modal sem encerrar a projeção.<br>• Dentro de campo de busca/texto: limpa o campo digitado.<br>• Com overlay ativo e **sem slides** na base: encerra a projeção por completo.<br>• Com overlay ativo e **apresentação de slides ativa**: fecha o overlay e volta ao slide de base. |

---

## 📋 Decisões Técnicas

1. **Janela Principal Aberta Maximizada**:
   - Inicializada com `showMaximized()` (não tela cheia), respeitando a barra de tarefas do Windows e a resolução nativa do monitor do operador, sem depender de dimensões estáticas.
2. **Atalhos e Resolução do Conflito B/W na Aba Bíblia**:
   - Para permitir digitação direta e busca sem necessidade de clicar no campo primeiro, as teclas `B` e `W` simples abrem a busca por livro na aba Bíblia, enquanto `Ctrl+B` e `Ctrl+W` fornecem acesso global sem ambiguidade à tela preta e tela branca.
3. **Avanço Inteligente de Livro por Timer**:
   - O avanço para o campo de capítulo ocorre imediatamente com único candidato (>= 2 caracteres). Quando o texto digitado bate exatamente com uma sigla válida que possui outros candidatos (ex: "jo" -> João, Joel, Jonas, Josué, Jó), um timer de 600 ms sem digitação (ou pressão de Enter, Tab, espaço ou dígito) avança automaticamente para o livro correspondente à sigla.
4. **Layout de Salmos 150 em 1366x768**:
   - Livros com mais de 60 capítulos (como Salmos 150) utilizam 10 colunas e botões compactos de 28x23 px, ocupando menos de 400 px de altura e cabendo integralmente na tela sem qualquer rolagem vertical.
5. **Estilização de Barras de Rolagem e Modo Claro por Padrão**:
   - Sistema padronizado em **Modo Claro** moderno com foco no branco e tons neutros, sem estilos inline escuros forçados. Para cultos com baixa luminosidade, o operador pode alternar para o **Modo Escuro** na aba Configurações.
6. **Segurança contra Exclusão de Músicas no Ar**:
   - Músicas que estejam ativamente projetadas na tela não podem ser excluídas acidentalmente; o sistema bloqueia a ação e instrui o operador a encerrar a projeção antes de excluir do catálogo.

---

## 🧪 Roteiro de Testes Manuais

### 1. Tecla Delete no Repertório do Dia
1. Abra a aba **Músicas & Louvores**.
2. Adicione 2 ou 3 músicas ao repertório de hoje clicando no botão verde **Adicionar ao Dia** ou dando duplo clique no catálogo.
3. Clique em uma música no repertório e pressione a tecla `Delete`.
4. **Resultado esperado**: a música sai apenas da lista do dia; o catálogo permanece intacto; a ordem numérica dos itens restantes é renormalizada (1, 2...) e o item vizinho é selecionado automaticamente.

### 2. Editar Música do Catálogo
1. Clique com o botão direito em uma música do catálogo e selecione **Editar música** (ou selecione e clique no botão azul **Editar**).
2. O diálogo abre preenchido com Título, Autor, Tom e Estrofes.
3. Modifique uma estrofe ou adicione um novo parágrafo separado por linha em branco com `[Refrão]`.
4. Salve as alterações.
5. **Resultado esperado**: o catálogo e a lista de estrofes/cards atualizam imediatamente. Se a música estiver no telão, o slide projetado é atualizado na hora.

### 3. Excluir Música do Catálogo
1. Clique com o botão direito em uma música presente em algum repertório e selecione **Excluir do catálogo** (ou pressione `Delete` com o catálogo focado).
2. **Resultado esperado**: uma caixa de confirmação pergunta se deseja excluir permanentemente e informa em quantos repertórios ela está inserida.
3. Se a música estiver sendo projetada no momento, o sistema exibe aviso e bloqueia a exclusão até que a projeção seja encerrada.

### 4. Arrastar para Reordenar no Repertório (Drag and Drop)
1. Com várias músicas no repertório do dia, clique e arraste um item para cima ou para baixo.
2. Solte a música na nova posição.
3. **Resultado esperado**: a numeração (1, 2, 3...) é atualizada instantaneamente e a nova ordem é salva no banco SQLite. Se houver uma música projetada, a projeção continua ininterrupta.

### 5. Modo Claro (Padrão) vs Modo Escuro
1. Inicie o sistema: ele deve abrir no **Modo Claro** com fundo branco e contraste nítido.
2. Vá para a aba **Configurações & Telas**.
3. Na seção *Aparência do Sistema (Tema)*, troque para **Modo Escuro**.
4. **Resultado esperado**: todas as abas e janelas mudam instantaneamente para o tema escuro.
5. Ao fechar e reabrir o programa, o tema escolhido é lembrado.

### 6. Identidade Visual e Créditos
1. Verifique o ícone do aplicativo no canto da janela e na barra de tarefas do Windows (`logo.ico`).
2. Verifique o logotipo no cabeçalho superior ao lado de **T-CULT** (`logo.png`).
3. Verifique os ícones das 4 abas (`slide.png`, `biblia.png`, `musicas.png`, `config.png`).
4. Na aba **Configurações & Telas**, role até o final do conteúdo: verifique o logo pequeno e os créditos:
   `Sistema desenvolvido por Miquéias Teles, 2026. Todos os direitos reservados. T-Cult v0.1.0`.
