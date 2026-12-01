# TeleLy 🖥️⛪

**TeleLy** (anteriormente T-Cult) é um sistema desktop **100% offline** desenvolvido em Python e PySide6 (Qt) para projeção em cultos e eventos religiosos (slides de pregação em PDF, leitura bíblica e letras de músicas).

Projetado especificamente para operadores em cabines de som/projeção: interface moderna e limpa (sem emojis que viram retângulos no Windows), suporte nativo a múltiplos monitores (detecção automática de Data Show/projetor) e um avançado **sistema de pilha de camadas** que permite projetar versículos ou letras por cima de um slide em exibição sem perder a posição da pregação.

---

## 🚀 Principais Recursos

- **Overlays de Bíblia e Músicas em Tela Cheia (Full-Bleed 100%)**:
  - Eliminação total do formato de "card reduzido": versículos bíblicos e letras de músicas agora preenchem **100% da área da tela de projeção**, sem molduras pretas externas, sem caixas flutuantes e sem cantos arredondados.
  - **Fundo Imersivo**: cores sólidas e imagens preenchem a tela inteira (modo *cover* nas imagens), respeitando o escurecimento configurado.
  - **Área Segura Proporcional (Safe Area de ~5%)**: o texto aproveita o máximo possível da tela, mantendo margens de segurança para evitar cortes em bordas físicas de telões.
  - **Adaptável a Qualquer Formato de Projetor**: suporte nativo a projetores 4:3 (1024x768), 16:10 (1280x800, 1920x1200) e 16:9 (1080p, 4K), sem distorções. Os slides em PDF mantêm o letterbox para preservar a proporção original.
  - **Distribuição Visual Equilibrada**:
    - *Versículos Bíblicos*: texto do versículo em destaque central de grande impacto legível, com a referência (ex: *João 3:16*) e sigla da tradução (*ARA*) em tamanho menor, em posição fixa e discreta no rodapé da área segura.
    - *Slide de Título da Música*: título em destaque no centro da tela com autor logo abaixo de forma elegante.
    - *Estrofes de Música*: nome da música exibido discretamente no topo, e a letra centralizada ocupando toda a área útil restante.
  - **Ajuste Dinâmico de Fonte e Proteção de Estouro**: tamanho configurável (20 a 150 pt, com padrão equilibrado) proporcional à resolução real, com redução automática apenas na exibição atual caso o texto seja muito longo, sem nunca cortar palavras nem alterar o valor salvo.
- **Janela de Teste e Espelho na Proporção Real do Projetor**:
  - A janela de teste/espelho detecta automaticamente a proporção (aspect ratio) do monitor configurado para projeção (ou 16:9 caso haja apenas 1 tela) e abre nas proporções exatas (ex: `4:3`, `16:10` ou `16:9`).
  - Renderização unificada através da mesma função `render_projection_frame`, eliminando código duplicado.
- **Log de Diagnóstico de Projeção (Nível INFO)**:
  - Registro de auditoria no log sempre que o telão for aberto ou um overlay for projetado.
  - Informações gravadas: nome do monitor, geometria física (`geometry`), área disponível (`availableGeometry`), escala do Windows (`devicePixelRatio`), tamanho real da janela em pixels e dimensões do retângulo do overlay.
  - Facilita a depuração direta no computador da igreja acessando `%APPDATA%/TeleLy/logs/tcult.log`.
- **100% Offline**: Sem qualquer dependência de nuvem ou internet durante o culto.
- **Identidade Visual e Logotipo Dinâmico**:
  - Cabeçalho limpo exibindo **apenas o logotipo** em imagem com altura proporcional (~34 px), sem textos redundantes ou indicativo de versão no topo.
  - Troca instantânea de imagem conforme o tema: `resources/icons/logo.png` no tema claro e `resources/icons/logo_escuro.png` no tema escuro, com fallback automático seguro.
  - Versão do sistema e créditos exibidos exclusivamente no rodapé rolável da aba Configurações.
- **Abas Principais com Cores Invertidas e Formato Compacto**:
  - As 4 abas (*Apresentações*, *Bíblia*, *Músicas*, *Configurações*) utilizam esquema de cores invertido para máximo contraste e elegância:
    - **Aba em estado normal**: azul escuro sólido (`#172554`).
    - **Aba selecionada**: azul vivo sólido (`#2563eb`) com linha de destaque inferior (`#60a5fa`).
    - **Hover**: tom intermediário (`#1e40af`).
    - Texto e ícones sempre brancos (`#ffffff`), independentes do tema da aplicação.
  - **Dimensões discretas**: barra de abas rebaixada para ~28-30 px de altura, fonte de 12 px, padding horizontal compacto (12 px) e ícones reduzidos para 16 px, liberando mais espaço útil para os conteúdos das páginas.
- **Separação entre "Fechar Apresentação" e "Excluir do Catálogo"**:
  - **Fechar Apresentação**:
    - Botão em tom amarelo claro (`.btn-warning`), tooltip explicativo e item no menu de contexto.
    - Limpa a área de trabalho: esvazia a grade de miniaturas, zera os controles ("de 0"), reseta os painéis de visualização e desmarca a lista da biblioteca para permitir reabertura imediata.
    - Não apaga nada do banco nem do disco. A apresentação pode ser reaberta por duplo clique, tecla `Enter` ou clique na biblioteca.
    - Na biblioteca, a apresentação atualmente aberta recebe destaque discreto com marcador `▶` e texto em negrito.
    - Se estiver ao vivo sem overlay: encerra a projeção por completo (solicitando confirmação prévia).
    - Se houver overlay ativo: mantém o overlay no telão sem interrupção, remove o slide de base e ajusta a origem para overlay (assim a tecla `Esc` encerra a projeção quando desejado).
  - **Excluir do Catálogo**:
    - Botão vermelho de perigo (`.btn-danger`), tecla `Delete` com foco na lista e opção no menu de contexto.
    - Exclusão em cascata completa do registro e slides no SQLite e imagens em cache no disco (`cache/slides/<id>`).
    - Confirmação explícita com aviso de que o arquivo PDF original do usuário **não** será apagado.
    - Se a apresentação selecionada estiver aberta ou sendo projetada, executa antes o fluxo de fechamento seguro.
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
| `→` / `←` | **Contextual**: <br>• Na aba Slides: avança/volta slide.<br>• Na aba Imagens com imagem projetada: passa para a imagem seguinte/anterior da grade.<br>• Na aba Músicas com overlay ativo: avança/volta estrofe.<br>• Na aba Bíblia com overlay ativo: avança/volta versículo.<br>*Nota: Suspenso enquanto o operador digita em campos de texto.* |
| `Espaço` | **Contextual**: <br>• Na aba Vídeos: alterna **Play / Pause** do vídeo.<br>• Nas demais abas: avança slide, estrofe ou versículo.<br>*Nota: Suspenso enquanto o operador digita em campos de texto.* |
| `PageDown` / `PageUp` | **Global**: Avança e volta **sempre** a apresentação de slides de base. |
| `Home` / `End` | Primeiro / último slide da apresentação base. |
| `B` / `W` | Blackout (preto) e Whiteout (branco) instantâneos (nas abas Slides, Músicas, Imagens, Vídeos e Configurações). Com vídeo tocando, pausa e silencia automaticamente e retoma ao sair. |
| `Ctrl+B` / `Ctrl+W` | **Global**: Blackout e Whiteout funcionais em qualquer aba, inclusive na aba Bíblia. |
| `Enter` / Duplo Clique | **Na lista de Apresentações**: Abre a apresentação selecionada.<br>**Nas abas Imagens e Vídeos**: Projeta a imagem ou vídeo selecionado como overlay em tela cheia. |
| `Delete` | **Na lista de Apresentações**: Abre confirmação para excluir a apresentação do catálogo.<br>**Nas abas Imagens e Vídeos**: Abre confirmação para remover o item da biblioteca (sem apagar o arquivo original).<br>**Na lista do Repertório do Dia**: Remove a música selecionada apenas do dia.<br>**Na lista do Catálogo**: Abre a confirmação para exclusão da música do catálogo. |
| `Esc` | **Consistente**: <br>• No modal de busca: fecha o modal sem encerrar a projeção.<br>• Dentro de campo de busca/texto: limpa o campo digitado.<br>• Com overlay ativo e **sem slides** na base: encerra a projeção por completo.<br>• Com overlay ativo e **apresentação de slides ativa**: fecha o overlay e volta ao slide de base. |

---

## 🧪 Roteiro de Testes Manuais

### 1. Logotipo Dinâmico no Cabeçalho e Créditos
1. Inicie o sistema no tema claro: o cabeçalho superior esquerdo deve mostrar **apenas a imagem do logotipo** (`logo.png`) em altura ~34 px, sem texto ao lado e sem indicação de versão.
2. Vá até a aba **Configurações & Telas**, clique em **Editar Configurações**, troque o tema para **Modo Escuro** e clique em **Salvar**.
3. **Resultado esperado**: o logotipo do cabeçalho alterna imediatamente para a versão com traços claros (`logo_escuro.png`). O rodapé de créditos de Configurações também exibe o logo atualizado e o texto `TeleLy v0.1.0`.

### 2. Abas Principais Invertidas e Mais Discretas
1. Observe a barra de abas no tema claro e no tema escuro.
2. **Resultado esperado**:
   - As abas não selecionadas ficam em azul escuro sólido (`#172554`), com altura discreta de ~28 a 30 px, padding lateral compacto (12 px) e ícones de 16 px alinhados ao texto de 12 px.
   - A aba selecionada destaca-se em azul vivo (`#2563eb`) com linha inferior de acento (`#60a5fa`).
   - Ao passar o mouse sobre abas não selecionadas, exibe tom intermediário (`#1e40af`).
   - O texto e os ícones permanecem 100% brancos e legíveis nos dois temas, liberando espaço vertical para a área útil.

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

### 5. Fechar Apresentação vs. Excluir do Catálogo
1. Na aba **Apresentações / Slides**, selecione uma apresentação existente: ela é aberta, exibindo miniaturas, controles e marcador `▶` em negrito na biblioteca.
2. **Teste de Fechar Apresentação**:
   - Clique no botão amarelo **Fechar Apresentação** (ou botão direito na lista → *Fechar Apresentação*).
   - **Resultado esperado**: a grade de miniaturas é esvaziada, os painéis de visualização ficam em estado vazio, o contador zera ("de 0") e a seleção da biblioteca é desmarcada (sem `▶`).
   - Verifique que a apresentação **continua na biblioteca** e **não foi apagada**.
   - Dê um duplo clique ou pressione `Enter` na apresentação na biblioteca: ela é reaberta imediatamente.
3. **Teste de Fechar com Projeção ao Vivo (Sem Overlay)**:
   - Abra a apresentação e inicie a projeção ao vivo.
   - Clique em **Fechar Apresentação**.
   - O sistema pergunta: *"Esta apresentação está sendo projetada. Fechar e encerrar a projeção?"*.
   - Ao clicar em *Sim*: a projeção é encerrada por completo (telão e espelhos desativados) e a tela é limpa.
4. **Teste de Fechar com Overlay Ativo**:
   - Com a apresentação aberta e ao vivo, vá na aba Bíblia e projete um versículo (ou use *Testar Overlay*).
   - Volte na aba Slides e clique em **Fechar Apresentação**.
   - **Resultado esperado**: o overlay **permanece no telão** sem interrupção; apenas o slide de base é removido. Pressione `Esc`: a projeção encerra por completo (origem overlay).
5. **Teste de Excluir do Catálogo**:
   - Com uma apresentação selecionada na biblioteca, clique no botão vermelho **Excluir do Catálogo** (ou pressione a tecla `Delete`, ou botão direito → *Excluir do Catálogo*).
   - O sistema exibe confirmação avisando expressamente que o arquivo PDF original não será apagado.
   - Ao confirmar: o registro e os slides são excluídos do SQLite e do cache em disco. O arquivo PDF original no computador permanece intacto.

### 6. Botões de Teste Discretos no Canto Superior Direito
1. Olhe para o canto superior direito do cabeçalho da janela principal.
2. **Resultado esperado**: os botões **Janela de Teste** e **Testar Overlay** encontram-se discretos com estilo plano/ghost e fonte suave, ao lado de **Telão: DESATIVADO / AO VIVO**.
3. Clique em **Janela de Teste**: a janela espelho 16:9 abre normalmente com título `TeleLy - Janela de Teste / Espelho (16:9)`.
4. Clique em **Testar Overlay**: o versículo de teste sobrepõe a tela normalmente.

### 7. Migração de Dados da Pasta T-Cult
1. Para validar a migração de um usuário antigo: feche o app, crie a pasta `%APPDATA%\T-Cult\data` contendo um banco `tcult.db`.
2. Garanta que `%APPDATA%\TeleLy` não exista (ou esteja vazia).
3. Inicie o TeleLy: a pasta `%APPDATA%\TeleLy` é criada com todos os dados copiados e validados, marcada com `.migrated_from_legacy`, enquanto a pasta `%APPDATA%\T-Cult` é preservada intacta.

### 8. Conferir Overlay Full-Bleed e Log de Diagnóstico no Computador da Igreja
1. **Verificação no Projetor**:
   - Conecte o computador ao Data Show / Projetor da igreja.
   - Na aba **Configurações & Telas**, selecione o monitor secundário correspondente.
   - Na aba **Bíblia Sagrada**, projete um versículo (ex: *João 3:16*).
   - **Resultado esperado**: o fundo e o texto ocupam **100% da área da projeção**, sem cantos pretos externos e sem aparência de "card reduzido". A referência bíblica e versão aparecem discretas no rodapé e o texto no centro com excelente ocupação e nitidez.
   - Na aba **Músicas**, projete o título da música e depois uma estrofe:
     - Título e autor ocupam o centro da tela em proporção generosa.
     - Estrofes exibem o nome da música discreto no topo e o texto centralizado ocupando toda a tela.
2. **Localização do Log de Diagnóstico**:
   - Abra a pasta de dados do sistema (pelo botão na aba Configurações ou acessando `%APPDATA%\TeleLy\logs\tcult.log`).
   - Procure pelas entradas iniciadas com `[DIAGNÓSTICO PROJEÇÃO - ...]` geradas na inicialização e na projeção do overlay.
   - **Exemplo de saída de diagnóstico**:
     ```text
     [DIAGNÓSTICO PROJEÇÃO - ABERTURA DO TELÃO] Monitor: 'EPSON PJ' | geometry: 1024x768+1920+0 | availableGeometry: 1024x768+1920+0 | devicePixelRatio: 1.00 | Janela projeção: 1024x768 px | Retângulo do overlay: 1024x768+0+0
     [DIAGNÓSTICO PROJEÇÃO - EXIBIÇÃO DE OVERLAY] Monitor: 'EPSON PJ' | geometry: 1024x768+1920+0 | availableGeometry: 1024x768+1920+0 | devicePixelRatio: 1.00 | Janela projeção: 1024x768 px | Retângulo do overlay: 1024x768+0+0
     ```
   - Utilize esses registros para comprovar a resolução física, a escala DPI do Windows e a cobertura de 100% dos pixels no projetor.


### 9. Projeção de Versículos Bíblicos (Sem Aspas Artificiais, Número no Início, Intervalos e Versão Única)
1. **Remoção de Aspas Artificiais e Preservação de Aspas Internas**:
   - Vá até a aba **Bíblia Sagrada**.
   - Selecione um versículo qualquer (ex: *Gênesis 1:1* ou *Salmos 23:1*) e clique em **Projetar Versículo** (ou pressione `Enter` na lista de versículos).
   - Abra a **Janela de Teste** (ou observe o telão de projeção).
   - **Resultado esperado**: o texto do versículo não possui aspas envolventes artificiais (ex.: `1 No princípio criou Deus os céus e a terra.` e não `"No princípio..."`).
   - Se o versículo bíblico possuir citações ou diálogos internos legítimos do texto sagrado, essas aspas internas continuam preservadas.
2. **Número do Versículo no Início com Destaque**:
   - Observe a primeira palavra de cada versículo projetado no telão / janela de teste.
   - **Resultado esperado**: o versículo começa com o seu número seguido de espaço na mesma linha (ex.: `21 Criou, pois, Deus os grandes animais marinhos...`).
   - O número é renderizado em negrito utilizando **exatamente a mesma cor configurada para o texto** (sem azul fixo e sem transparência), acompanhando a referência e a sigla da versão no rodapé.
3. **Projeção de Intervalos de Versículos**:
   - No campo rápido de versículos (ao lado do capítulo), digite um intervalo (ex: `16-18` em *João 3*) e pressione `Enter`:
   - **Resultado esperado**: os versículos 16, 17 e 18 são selecionados juntos e projetados de uma só vez.
   - No telão, cada versículo aparece com seu respectivo número no início de sua linha (16, 17, 18), um abaixo do outro em sequência.
   - Também é possível selecionar múltiplos versículos segurando `Shift` ou `Ctrl` na lista da direita e pressionando `Enter`.
4. **Referência Bíblica com Sigla da Versão Única**:
   - Observe a referência discreta no rodapé da projeção (e na barra de status da aba Bíblia e chips de histórico):
   - **Resultado esperado**: a versão aparece exatamente uma vez (ex.: `Gênesis 1:21 (ARA)` ou `João 3:16-18 (ARA)`), sem duplicações como `(ARA) (ARA)`.

### 10. Inicialização do Programa com Grade e Projeção Vazias
1. Certifique-se de ter ao menos 1 ou 2 apresentações salvas na biblioteca.
2. Feche e abra novamente o **TeleLy**.
3. **Resultado esperado**:
   - A lista da biblioteca exibe todas as apresentações cadastradas, mas **nenhuma** vem selecionada ou marcada com `▶`.
   - A grade de miniaturas está vazia.
   - Os painéis **Em transmissão agora** e **Próximo** estão em estado vazio (`Nenhum slide / Fundo preto` e `—`).
   - Os controles de navegação exibem `de 0` e os botões Anterior/Próximo/Ir/Fechar Apresentação iniciam desabilitados.
   - Trocar de aba (ex.: ir para Bíblia e voltar) ou filtrar/limpar a busca não carrega nenhuma apresentação automaticamente.
4. Clique (ou dê duplo clique / pressione `Enter`) em uma apresentação na biblioteca:
   - **Resultado esperado**: somente agora a apresentação é carregada na grade, nos painéis e na base da projeção.

### 11. Cor Unificada do Texto nos Overlays de Bíblia e Músicas
1. **Bíblia (Modo Automático em Fundo Escuro e Claro)**:
   - Projete um versículo (ex.: *Gênesis 1:21 (ARA)*) com a **Janela de Teste** aberta.
   - Abra **Configurações & Telas → Editar → Fundo da Bíblia...** (ou pelo botão na aba Bíblia).
   - Selecione **Cor Sólida → Preto** com **Cor do Texto → Automática**: na pré-visualização do diálogo e na janela de teste, o número do versículo (`21`), o texto, a referência e a sigla da versão (`Gênesis 1:21 (ARA)`) aparecem todos em **branco puro** (hierarquia apenas por tamanho e negrito, sem azul fixo).
   - Troque para **Cor Sólida → Branco** mantendo **Automática**: tudo muda junto para **texto escuro** de alto contraste, incluindo número do versículo e referência.
2. **Bíblia (Cor Manual)**:
   - Escolha **Cor do Texto → Manual** e selecione uma cor (ex.: amarelo ouro ou vermelho escuro).
   - **Resultado esperado**: número do versículo, corpo, referência e sigla assumem exatamente a mesma cor escolhida, tanto na pré-visualização quanto na projeção/espelho ao salvar.
3. **Músicas (Independente da Bíblia)**:
   - Abra **Fundo das Músicas...** e teste **Fundo Escuro (Automática)**, **Fundo Claro (Automática)** e **Cor Manual**.
   - Projete o slide inicial (título + autor) e um card de estrofe (título no topo + letra).
   - **Resultado esperado**: o título da música no topo das estrofes e o título + autor do slide inicial acompanham exatamente a cor do texto da música (sem transparência). Alterar a cor da Bíblia não altera a das músicas e vice-versa.

### 12. Aba Imagens (Importação, Ajustar/Preencher e Navegação)
1. Confirme a ordem das 6 abas: **Apresentações / Slides**, **Bíblia Sagrada**, **Músicas & Louvores**, **Imagens**, **Vídeos**, **Configurações & Telas**.
2. Na aba **Imagens**, importe arquivos PNG/JPG/JPEG pelo botão **Importar Imagens** ou arrastando-os para a aba.
3. **Resultado esperado**: miniaturas aparecem na grade com o nome abaixo; os arquivos são copiados para `%APPDATA%\TeleLy\media\images` sem alterar os originais.
4. Dê duplo clique ou pressione `Enter` em uma imagem: ela projeta em tela cheia com faixas pretas no modo **Ajustar**. Alterne para **Modo: Preencher** e verifique a cobertura 100% da tela.
5. Com a imagem projetada, pressione `→` e `←`: a projeção acompanha a imagem seguinte/anterior da grade.
6. Pressione `Esc`: fecha a imagem voltando ao slide base (se havia apresentação) ou encerrando a projeção (se origem overlay).
7. Remova uma imagem (botão **Remover**, `Delete` ou clique direito): a cópia interna é removida, mas o arquivo original do usuário permanece intacto.

### 13. Aba Vídeos (Reprodução, Controles, Tela Preta/Branca e Executável)
1. Na aba **Vídeos**, importe um arquivo **MP4 (H.264 + AAC)** ou **MOV** pelo botão **Importar Vídeos** ou arrastando para a aba.
2. Dê duplo clique ou pressione `Enter`: o vídeo projeta em tela cheia com som sem duplicação; os mesmos quadros aparecem no preview compacto do operador e na **Janela de Teste / Espelho**.
3. Teste **Play/Pause** (botão e tecla `Espaço`), arrastar a barra de progresso, controle de **Volume/Mudo**, alternar **Ajustar/Preencher** e as opções de **Ao terminar** (*Manter último quadro*, *Fechar* e *Repetir*).
4. Com o vídeo tocando, pressione `B` (Tela Preta) ou `W` (Tela Branca): o vídeo pausa e silencia automaticamente; ao pressionar `B`/`W` novamente, retoma a reprodução.
5. Mova ou renomeie um vídeo original fora do TeleLy e atualize a lista: o item aparece marcado como `[Arquivo não encontrado]` sem travar; clique com o botão direito → **Localizar...** para reconectar o arquivo.
6. Em **Configurações & Telas → Editar**, verifique o seletor de **Dispositivo de saída de áudio** e a opção **Copiar vídeos para a pasta do TeleLy ao importar** (desligada por padrão).
7. **Verificação no executável empacotado (`.exe`)**: gere o build conforme `build.md`, abra `TeleLy.exe` e reproduza um arquivo **MP4 (H.264 + AAC)** confirmando imagem e áudio funcionando normalmente fora do ambiente Python.

### 14. Modal "Nova Música", Pesquisa na Web e Importação de Arquivos `.txt`
1. **Modal de Escolha**:
   - Na aba **Músicas & Louvores**, clique em **Nova Música**.
   - **Resultado esperado**: abre um modal com três cartões grandes: **Digitar manualmente**, **Pesquisar na web** e **Importar arquivos .txt**. Pressionar `Esc` ou **Cancelar** fecha sem alterações.
2. **Pesquisar na Web (e verificação no `.exe`)**:
   - Escolha **Pesquisar na web**: abre o navegador integrado com barra de busca/endereço, botões voltar/avançar/recarregar e rodapé de direitos autorais.
   - Digite o nome de uma música e pressione `Enter` (busca automática por `"letra <termo>"`), abra a página, selecione a letra com o mouse e clique em **Usar texto selecionado** (ou copie e clique em **Usar texto da área de transferência**).
   - **Resultado esperado**: abre o formulário de cadastro já preenchido com a letra normalizada, título sugerido, autor em branco e opção **Adicionar também ao repertório do dia**. Revise e salve.
   - Desconecte a internet e tente navegar: o navegador exibe mensagem amigável de sem conexão mantendo todo o TeleLy funcional offline.
   - **No executável empacotado (`TeleLy.exe`)**: repita a pesquisa web de uma música para confirmar que `QtWebEngineProcess.exe`, recursos e traduções foram empacotados corretamente.
3. **Importar Arquivos `.txt`**:
   - Escolha **Importar arquivos .txt**: leia o modal de instruções com exemplo monoespaçado e teste **Salvar arquivo de modelo (.txt)**.
   - Formato esperado de cada arquivo `.txt` (UTF-8 recomendado):
     ```text
     [Título da música]
     (Autor)
     "Primeira estrofe, linha 1
     Primeira estrofe, linha 2

     Segunda estrofe, linha 1
     Segunda estrofe, linha 2"
     ```
   - Clique em **Continuar**, selecione múltiplos arquivos `.txt` (ou uma pasta inteira) incluindo um arquivo válido, um sem autor (Aviso) e um inválido (Erro).
   - Na tabela de verificação, desmarque se desejar e clique em **Importar selecionadas**. Se houver música duplicada (mesmo título e autor), teste **Pular**, **Substituir** e **Manter as duas** (incluindo *"Aplicar para todas"*).
   - **Resultado esperado**: exibe resumo final (importadas, substituídas, puladas, com erro) e o catálogo atualiza imediatamente.

---

## Decisões de Arquitetura e Implementação
- **Formatos de Mídia e Limitações de Codec**:
  - **Imagens**: `PNG`, `JPG` e `JPEG`. Leitura assíncrona via `QImageReader` com `setAutoTransform(True)` (orientação EXIF) e redimensionamento direto na decodificação para evitar alto consumo de RAM com fotos de alta resolução (ex.: 20 MP).
  - **Vídeos**: `MP4` e `MOV` via **Qt Multimedia** (backend FFmpeg embutido no PySide6). Recomenda-se **MP4 com vídeo H.264 e áudio AAC** para máxima compatibilidade offline. Alguns arquivos `.mov` com codecs proprietários/profissionais (como Apple ProRes ou variantes não suportadas pelo backend local) podem não reproduzir; nesses casos, o sistema exibe uma mensagem amigável sem travar.
- **Player Único com QVideoSink (Sem Áudio Duplicado)**: Um único `QMediaPlayer` + `QAudioOutput` + `QVideoSink` distribui o quadro atual (`QImage`) via `ProjectionService.video_frame_updated` para a janela de projeção, a janela de teste/espelho e o preview do operador, garantindo áudio único e sincronismo visual.
- **Tela Preta (B) e Tela Branca (W) com Vídeo**: Ao ativar blackout ou whiteout durante a reprodução de vídeo, o controlador pausa e silencia o player automaticamente (evitando tocar áudio "às escuras") e retoma a reprodução ao sair do efeito, preservando o estado de mudo manual do operador.
- **Formatação Rica com QTextDocument no Renderizador de Overlays**: Para exibir o número do versículo em negrito com a exata cor do texto configurada (automática por contraste ou manual) sem quebrar o ajuste dinâmico de tamanho de fonte, utilizou-se `QTextDocument` via `build_bible_overlay_html()` (`<span style="color: {text_hex}; font-weight: bold;">{num}</span>`). Todos os elementos textuais de Bíblia (número, corpo, referência e sigla) e de Músicas (título no topo, estrofe, título e autor do slide inicial) utilizam `effective_text_color` opaco (`alpha = 255`), mantendo a hierarquia visual exclusivamente por tamanho de fonte e negrito.
- **Inicialização Limpa sem Auto-carregamento**: Ao abrir o aplicativo, `SlidesPage` lista o catálogo sem selecionar nem carregar nenhuma apresentação, mantendo a grade, os painéis de pré-visualização, os controles (`de 0`) e a base de projeção vazios até ação explícita do operador.
- **Fonte de Verdade Única para a Referência**: O `BibleService` gera o título formatado completo (`Livro Cap:V (SIGLA)` ou `Livro Cap:V_ini-V_fim (SIGLA)`) e passa `referencia_opcional=None` para o `OverlayContent`. Como salvaguarda defensiva, o `render_helper.py` valida se a sigla já está contida no título antes de anexá-la, eliminando qualquer risco de duplicação.
- **Seleção Estendida e Ativação Rápida de Intervalos**: O `VerseListWidget` suporta `QAbstractItemView.ExtendedSelection`. O campo de busca rápida aceita expressões de intervalo (como `16-18`, `16 a 18` ou `16:18`), selecionando os versículos correspondentes e disparando a projeção diretamente.
