import pygame
import threading
import time
import queue

# =============================================================================
# CONFIGURAÇÕES GERAIS E CONSTANTES
# =============================================================================

LARGURA_TELA, ALTURA_TELA = 1000, 520
FPS = 60
VELOCIDADE_MOVIMENTO = 6

MAX_CAIXAS = 6
TIPOS_DE_SERVICO = ["Depósito", "Saque", "Pagamento", "Outros"]

FILA_DE_CLIENTES_FIXA = [
    "Depósito", "Saque", "Pagamento", "Outros", "Saque", "Pagamento",
    "Depósito", "Saque", "Pagamento", "Depósito", "Outros", "Pagamento",
    "Depósito", "Saque", "Outros"
]
TOTAL_CLIENTES = len(FILA_DE_CLIENTES_FIXA)

TEMPO_POR_SERVICO = { "Depósito": 6, "Saque": 8, "Pagamento": 10, "Outros": 4 }
CORES_POR_SERVICO = {
    "Depósito": (255, 100, 100), "Saque": (100, 255, 100),
    "Pagamento": (100, 100, 255), "Outros": (255, 200, 50)
}

#Layout da Interface Gráfica
CLIENTE_LARGURA, CLIENTE_ALTURA = 40, 40
ESPACAMENTO_FILA = 10
POS_Y_FILA = ALTURA_TELA - 60
POS_Y_CAIXA = 150

COR_FUNDO = (240, 240, 240)
COR_TEXTO = (50, 50, 50)
COR_TITULO = (50, 50, 150)
COR_BARRA_PROGRESSO = (0, 180, 0)

# =============================================================================
# CLASSES DA SIMULAÇÃO
# =============================================================================

class Cliente:
 
    def __init__(self, id_cliente, tipo_servico, x_inicial):
        self.id = id_cliente
        self.tipo = tipo_servico
        self.cor = CORES_POR_SERVICO[tipo_servico]
        
        # Posição (x, y) e seu destino do cliente
        self.x, self.y = x_inicial, POS_Y_FILA
        self.destino_x, self.destino_y = self.x, self.y
        
        # Variáveis de estado
        self.em_atendimento = False
        self.tempo_total = TEMPO_POR_SERVICO[tipo_servico]
        self.tempo_restante = self.tempo_total

        # Análise de desempenho
        self.tempo_entrada_fila = None
        self.tempo_inicio_atendimento = None
        self.tempo_fim_atendimento = None

    def mover(self):
        #Cálculo da nova posição do cliente em direção ao destino
        dx = self.destino_x - self.x
        dy = self.destino_y - self.y
        # Move o cliente
        if abs(dx) > 0: self.x += min(VELOCIDADE_MOVIMENTO, abs(dx)) * (1 if dx > 0 else -1)
        if abs(dy) > 0: self.y += min(VELOCIDADE_MOVIMENTO, abs(dy)) * (1 if dy > 0 else -1)

    def desenhar(self, tela, fonte):
        #Desenha o cliente na tela
        pygame.draw.rect(tela, self.cor, (self.x, self.y, CLIENTE_LARGURA, CLIENTE_ALTURA))
        letra_surf = fonte.render(self.tipo[0], True, (0, 0, 0))
        tela.blit(letra_surf, (self.x + (CLIENTE_LARGURA - letra_surf.get_width()) / 2, self.y + (CLIENTE_ALTURA - letra_surf.get_height()) / 2))
        
        # Desenha a barra de progresso
        if self.em_atendimento:
            progresso = max(0.0, self.tempo_restante / self.tempo_total)
            largura_progresso = int(progresso * CLIENTE_LARGURA)
            pygame.draw.rect(tela, (0, 0, 0), (self.x, self.y - 10, CLIENTE_LARGURA, 6), 1)
            pygame.draw.rect(tela, COR_BARRA_PROGRESSO, (self.x, self.y - 10, largura_progresso, 6))

class Caixa(threading.Thread):

    def __init__(self, nome, indice, fila_clientes, eventos_ui, stop_event):
        # Chama o construtor da superclasse 
        super().__init__(daemon=True, name=nome)
        
        self.indice = indice
        self.fila_clientes = fila_clientes # Fila compartilhada de onde o cliente pega clientes
        self.eventos_ui = eventos_ui       # Fila para ele se comunicar com a interface
        self.stop_event = stop_event       # Sinal para ele saber quando parar
        self.pos_x = 160 + indice * 120

    def run(self):
    
        while not self.stop_event.is_set():
            
            cliente = self.fila_clientes.get()
            if cliente is None: break
            
            # 1. Coloca na fila de eventos que o atendimento começou
            cliente.tempo_inicio_atendimento = time.time()
            self.eventos_ui.put(("inicio_atendimento", cliente, self.name, self.pos_x))
            
            # 2. Simula o tempo de atendimento
            inicio_servico = time.time()
            while time.time() - inicio_servico < cliente.tempo_total:
                if self.stop_event.is_set(): break
                # Atualiza o tempo restante para a barra de progresso ser desenhada pela UI
                cliente.tempo_restante = max(0, cliente.tempo_total - (time.time() - inicio_servico))
                time.sleep(0.05) 
            
            # 3. Coloca na fila de eventos que o atendimento terminou
            cliente.tempo_fim_atendimento = time.time()
            self.eventos_ui.put(("fim_atendimento", cliente, self.name))
            self.fila_clientes.task_done() # Informa que o item foi processado

# =============================================================================
# CLASSE PRINCIPAL
# =============================================================================

class SimulacaoBanco:

    def __init__(self):
        #Inicializa o Pygame e as variáveis de estado
        pygame.init()
        self.tela = pygame.display.set_mode((LARGURA_TELA, ALTURA_TELA))
        self.clock = pygame.time.Clock()
        self.fonte_cliente = pygame.font.SysFont("Arial", 16, bold=True)
        self.fonte_titulo = pygame.font.SysFont("Times New Roman", 40, bold=True, italic=True)
        self.fonte_painel = pygame.font.SysFont("Arial", 18, bold=True)
        
        # Variáveis de estado
        self.num_caixas = 0
        self.rodando = True
        self.simulacao_iniciada = False
        self.simulacao_concluida = False

        # Listas para gerenciar os objetos
        self.clientes_em_tela = []
        self.threads_caixas = []
        self.placar = {}
        self.resultados_finais = []
        
        # Filas para comunicação entre a thread principal e as threads Caixa
        self.fila_clientes = queue.Queue()  # Clientes a serem atendidos
        self.eventos_ui = queue.Queue()     # Notificações das threads para a UI
        self.stop_event = threading.Event() # Sinalizador para encerrar as threads
               
    def executar(self):
        # Menu inicial para escolher o número de caixas
        self.num_caixas = self._mostrar_tela_menu()
        if self.num_caixas is None: self.rodando = False
        else:
            self._iniciar_componentes_simulacao()
            self.simulacao_iniciada = True
        
        # Loop principal
        while self.rodando:
            self._processar_eventos_input()
            self._atualizar_estado()
            self._renderizar_tela()
            self.clock.tick(FPS)

            # Condição de término da simulação
            if self.simulacao_iniciada and not self.simulacao_concluida and len(self.resultados_finais) >= TOTAL_CLIENTES:
                self.simulacao_concluida = True
                self._gerar_resumo_estatistico()
        
        # Encerramento
        self._encerrar_threads()
        pygame.quit()

    def _iniciar_componentes_simulacao(self):
        #Prepara e inicia todos os objetos necessários para a simulação
        pygame.display.set_caption(f"Simulação Fila de Banco - {self.num_caixas} caixa(s)")
        self.placar = {f"Caixa{i+1}": 0 for i in range(self.num_caixas)}
        
        # Cria os objetos Cliente
        for i, tipo_servico in enumerate(FILA_DE_CLIENTES_FIXA):
            cliente = Cliente(i, tipo_servico, 50 + i * (CLIENTE_LARGURA + ESPACAMENTO_FILA))
            cliente.tempo_entrada_fila = time.time()
            self.clientes_em_tela.append(cliente)
            self.fila_clientes.put(cliente) # Insere clientes na fila

        # Cria e inicia as threads dos Caixas
        for i in range(self.num_caixas):
            caixa = Caixa(f"Caixa{i+1}", i, self.fila_clientes, self.eventos_ui, self.stop_event)
            caixa.start()
            self.threads_caixas.append(caixa)
        
        self.tempo_inicio_simulacao = time.time()

    def _processar_eventos_input(self):
        #Processa eventos do Pygame
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                self.rodando = False
            if self.simulacao_concluida and event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.rodando = False

    def _atualizar_estado(self):
        #Atualiza a lógica da simulação a cada frame

        if not self.simulacao_iniciada or self.simulacao_concluida: return
        
        # Processa todos os eventos vindos das threads Caixa

        while not self.eventos_ui.empty():
            evento = self.eventos_ui.get_nowait()
            tipo_evento, cliente, nome_caixa, *args = evento
            if tipo_evento == "inicio_atendimento":
                cliente.em_atendimento = True
                cliente.destino_x, cliente.destino_y = args[0], POS_Y_CAIXA
                self._redistribuir_fila_visual()
            elif tipo_evento == "fim_atendimento":
                self.placar[nome_caixa] += 1
                self.resultados_finais.append(cliente)
                if cliente in self.clientes_em_tela:
                    self.clientes_em_tela.remove(cliente)
        
        # Move todos os clientes que ainda estão na tela
        for cliente in self.clientes_em_tela: cliente.mover()

    def _renderizar_tela(self):
        #Desenha todos os elementos visuais na tela

        self.tela.fill(COR_FUNDO)
        if not self.simulacao_iniciada: return
        titulo_surf = self.fonte_titulo.render("Banco Confia", True, COR_TITULO)
        self.tela.blit(titulo_surf, (LARGURA_TELA/2 - titulo_surf.get_width()/2, 20))
        for i in range(self.num_caixas): pygame.draw.rect(self.tela, COR_TEXTO, (160 + i * 120, POS_Y_CAIXA, 60, 60), 2)
        for cliente in self.clientes_em_tela: cliente.desenhar(self.tela, self.fonte_cliente)
        self._desenhar_painel_info(time.time() - self.tempo_inicio_simulacao)
        
        # Se a simulação terminou, mostra o resumo por cima de tudo
        if self.simulacao_concluida: self._desenhar_overlay_resumo()
        
        pygame.display.flip()

    def _encerrar_threads(self):

        self.stop_event.set()
        # Insere None na fila para desbloquear qualquer thread que esteja esperando em get()
        for _ in self.threads_caixas: self.fila_clientes.put(None)
        # Espera cada thread terminar sua execução antes de fechar o programa
        for caixa in self.threads_caixas: caixa.join()

    def _mostrar_tela_menu(self):
        #Mostra a tela inicial para o usuário escolher o número de caixas

        caixas = 1
        while True:
            self.tela.fill(COR_FUNDO)
            titulo = self.fonte_titulo.render("Simulação de Banco", True, COR_TITULO)
            self.tela.blit(titulo, (LARGURA_TELA/2 - titulo.get_width()/2, 100))
            instr1 = self.fonte_painel.render(f"Escolha o número de caixas (1 - {MAX_CAIXAS})", True, COR_TEXTO)
            instr2 = self.fonte_painel.render("Use as setas ← → e pressione Enter", True, COR_TEXTO)
            self.tela.blit(instr1, (LARGURA_TELA/2 - instr1.get_width()/2, 200))
            self.tela.blit(instr2, (LARGURA_TELA/2 - instr2.get_width()/2, 230))
            caixas_surf = self.fonte_titulo.render(f"{caixas}", True, (30, 120, 60))
            self.tela.blit(caixas_surf, (LARGURA_TELA/2 - caixas_surf.get_width()/2, 280))
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.QUIT: return None
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_LEFT: caixas = max(1, caixas - 1)
                    if event.key == pygame.K_RIGHT: caixas = min(MAX_CAIXAS, caixas + 1)
                    if event.key == pygame.K_RETURN: return caixas
                    if event.key == pygame.K_ESCAPE: return None
            self.clock.tick(FPS)

    def _redistribuir_fila_visual(self):
        #Realinha as posições de destino dos clientes que ainda estão na fila de espera
        clientes_na_fila = [c for c in self.clientes_em_tela if not c.em_atendimento]
        for i, cliente in enumerate(clientes_na_fila):
            cliente.destino_x = 50 + i * (CLIENTE_LARGURA + ESPACAMENTO_FILA)

    def _desenhar_painel_info(self, tempo_decorrido):
        x0, y0 = 840, 100
        for i, nome in enumerate(self.placar):
            self.tela.blit(self.fonte_painel.render(f"C{i+1}: {self.placar[nome]}", True, COR_TEXTO), (x0, y0 + i * 22))
        restantes = TOTAL_CLIENTES - len(self.resultados_finais)
        self.tela.blit(self.fonte_painel.render(f"Restam: {restantes}", True, COR_TEXTO), (x0, y0 + self.num_caixas * 22 + 10))
        self.tela.blit(self.fonte_painel.render(f"Tempo: {int(tempo_decorrido)}s", True, COR_TEXTO), (x0, y0 + self.num_caixas * 22 + 32))
        y_legenda_inicio = y0 + self.num_caixas * 22 + 60
        for i, tipo in enumerate(TIPOS_DE_SERVICO):
            y_legenda = y_legenda_inicio + 30 + i * 28
            pygame.draw.rect(self.tela, CORES_POR_SERVICO[tipo], (x0, y_legenda, 20, 20))
            self.tela.blit(self.fonte_painel.render(tipo, True, COR_TEXTO), (x0 + 28, y_legenda + 1))

    def _gerar_resumo_estatistico(self):
        if not self.resultados_finais: return
        tempos_de_espera = [(r.tempo_inicio_atendimento - r.tempo_entrada_fila) for r in self.resultados_finais]
        espera_media_geral = sum(tempos_de_espera) / len(tempos_de_espera)
        tempo_total_sim = time.time() - self.tempo_inicio_simulacao
        self.resumo_texto = [f"Caixas: {self.num_caixas} | Tempo Total: {tempo_total_sim:.1f}s", f"Espera média geral: {espera_media_geral:.1f}s", ""]
        self.resumo_texto.extend(("", "Pressione Enter para sair"))

    def _desenhar_overlay_resumo(self):
        #Desenha a tela final com o resumo da simulação
        overlay = pygame.Surface((LARGURA_TELA, ALTURA_TELA), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 210))
        self.tela.blit(overlay, (0, 0))
        titulo_surf = self.fonte_titulo.render("Simulação Concluída", True, (255, 255, 255))
        self.tela.blit(titulo_surf, (LARGURA_TELA/2 - titulo_surf.get_width()/2, 120))
        y_linha = 200
        for linha in self.resumo_texto:
            linha_surf = self.fonte_painel.render(linha, True, (230, 230, 230))
            self.tela.blit(linha_surf, (LARGURA_TELA/2 - linha_surf.get_width()/2, y_linha))
            y_linha += 30

# =============================================================================
# PONTO DE ENTRADA DO PROGRAMA
# =============================================================================

simulacao = SimulacaoBanco()
simulacao.executar()