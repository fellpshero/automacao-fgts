import csv
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import licenciamento


if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
EMPRESAS_PATH = BASE_DIR / "empresas.json"
CONFIG_PATH = BASE_DIR / "configuracao.json"
FGTS_URL = "https://fgtsdigital.sistema.gov.br/portal/servicos"


def pasta_download_padrao():
    return str(Path.home() / "Downloads" / "GuiasFGTS")


def chrome_padrao():
    if os.name == "nt":
        return r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    return (
        shutil.which("google-chrome")
        or shutil.which("google-chrome-stable")
        or shutil.which("chromium")
        or ""
    )


class InterfaceAutomacao:
    def __init__(self, root):
        self.root = root
        self.root.title("Automação FGTS")
        self.root.geometry("1020x740")
        self.root.minsize(860, 730)
        self.eventos = queue.Queue()
        self.continuar_evento = None
        self.parar_evento = None
        self.empresas = []
        self.resultados_execucao = []

        self._criar_variaveis()
        self._configurar_estilo()
        self._criar_interface()
        self._carregar_arquivos()
        self.root.after(150, self._processar_eventos)

    def _criar_variaveis(self):
        self.chrome_var = tk.StringVar(value=chrome_padrao())
        self.competencia_var = tk.StringVar(value="09/2026")
        self.pasta_var = tk.StringVar(value=pasta_download_padrao())
        self.vencimento_var = tk.StringVar(value="20/10/2026")
        self.todos_var = tk.BooleanVar(value=False)
        self.grupo_ativo_var = tk.StringVar(value="Geral")
        self.novo_grupo_var = tk.StringVar()
        self.cnpj_var = tk.StringVar()
        self.nome_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Pronto. Configure as empresas e abra o Chrome.")

    def _configurar_estilo(self):
        self.cores = {
            "fundo": "#edf3f0",
            "superficie": "#ffffff",
            "texto": "#20332d",
            "secundario": "#687a73",
            "borda": "#d5e1dc",
            "acento": "#14745f",
            "acento_hover": "#105f4e",
            "perigo": "#a84038",
            "selecionado": "#dcefe8",
        }
        self.root.configure(background=self.cores["fundo"])
        estilo = ttk.Style(self.root)
        if "clam" in estilo.theme_names():
            estilo.theme_use("clam")

        estilo.configure(".", font=("Segoe UI", 10), foreground=self.cores["texto"])
        estilo.configure("TFrame", background=self.cores["fundo"])
        estilo.configure("Surface.TFrame", background=self.cores["superficie"])
        estilo.configure(
            "Header.TFrame", background="#173f36", padding=(18, 12)
        )
        estilo.configure(
            "HeaderTitle.TLabel",
            background="#173f36",
            foreground="#ffffff",
            font=("Segoe UI", 18, "bold"),
        )
        estilo.configure(
            "HeaderSubtitle.TLabel",
            background="#173f36",
            foreground="#c6ddd4",
            font=("Segoe UI", 9),
        )
        estilo.configure(
            "TLabel", background=self.cores["fundo"], foreground=self.cores["texto"]
        )
        estilo.configure(
            "Muted.TLabel",
            background=self.cores["fundo"],
            foreground=self.cores["secundario"],
        )
        estilo.configure(
            "TLabelframe",
            background=self.cores["superficie"],
            bordercolor=self.cores["borda"],
            relief="solid",
        )
        estilo.configure(
            "TLabelframe.Label",
            background=self.cores["fundo"],
            foreground=self.cores["secundario"],
            font=("Segoe UI", 9, "bold"),
        )
        estilo.configure(
            "TEntry", padding=(7, 6), fieldbackground=self.cores["superficie"]
        )
        estilo.configure("TCombobox", padding=(7, 5))
        estilo.configure("TButton", padding=(10, 7), font=("Segoe UI", 9, "bold"))
        estilo.configure(
            "Primary.TButton",
            background=self.cores["acento"],
            foreground="#ffffff",
        )
        estilo.map(
            "Primary.TButton",
            background=[("active", self.cores["acento_hover"]), ("disabled", "#a9bdb5")],
            foreground=[("disabled", "#f4f7f5")],
        )
        estilo.configure(
            "Danger.TButton", background=self.cores["perigo"], foreground="#ffffff"
        )
        estilo.map(
            "Danger.TButton",
            background=[("active", "#89332d"), ("disabled", "#cbb8b5")],
        )
        estilo.configure(
            "TNotebook", background=self.cores["fundo"], borderwidth=0
        )
        estilo.configure(
            "TNotebook.Tab",
            padding=(16, 8),
            background="#dfe9e4",
            foreground=self.cores["secundario"],
            font=("Segoe UI", 9, "bold"),
        )
        estilo.map(
            "TNotebook.Tab",
            background=[("selected", self.cores["superficie"])],
            foreground=[("selected", self.cores["acento"])],
        )
        estilo.configure(
            "Treeview",
            background=self.cores["superficie"],
            fieldbackground=self.cores["superficie"],
            foreground=self.cores["texto"],
            rowheight=27,
            bordercolor=self.cores["borda"],
            font=("Segoe UI", 9),
        )
        estilo.configure(
            "Treeview.Heading",
            background="#e8f0ec",
            foreground=self.cores["secundario"],
            font=("Segoe UI", 9, "bold"),
            relief="flat",
        )
        estilo.map(
            "Treeview",
            background=[("selected", self.cores["selecionado"])],
            foreground=[("selected", self.cores["texto"])],
        )

    def _criar_interface(self):
        principal = ttk.Frame(self.root, padding=12)
        principal.pack(fill="both", expand=True)
        principal.columnconfigure(0, weight=1)
        principal.rowconfigure(1, weight=1)

        cabecalho = ttk.Frame(principal, style="Header.TFrame")
        cabecalho.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(
            cabecalho, text="Automação FGTS", style="HeaderTitle.TLabel"
        ).pack(anchor="w")
        ttk.Label(
            cabecalho,
            text="Emissão de guias e relatórios por grupo de empresas",
            style="HeaderSubtitle.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        abas = ttk.Notebook(principal)
        abas.grid(row=1, column=0, sticky="nsew")
        execucao = ttk.Frame(abas, padding=12)
        empresas = ttk.Frame(abas, padding=12)
        abas.add(execucao, text="Execução")
        abas.add(empresas, text="Empresas e grupos")

        execucao.columnconfigure(0, weight=1)
        execucao.rowconfigure(4, weight=2)
        execucao.rowconfigure(5, weight=1)

        seletor = ttk.Frame(execucao)
        seletor.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(seletor, text="Grupo que será processado").pack(side="left")
        self.grupo_execucao_combo = ttk.Combobox(
            seletor,
            textvariable=self.grupo_ativo_var,
            state="readonly",
            width=32,
        )
        self.grupo_execucao_combo.pack(side="left", padx=(12, 8))
        self.grupo_execucao_combo.bind("<<ComboboxSelected>>", self._selecionar_grupo)
        ttk.Button(
            seletor,
            text="Gerenciar grupos e empresas",
            command=lambda: abas.select(empresas),
        ).pack(side="left")

        navegador = ttk.LabelFrame(execucao, text="Acesso ao FGTS Digital", padding=10)
        navegador.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        navegador.columnconfigure(1, weight=1)
        ttk.Label(navegador, text="Chrome").grid(row=0, column=0, sticky="w")
        ttk.Entry(navegador, textvariable=self.chrome_var).grid(
            row=0, column=1, sticky="ew", padx=8
        )
        ttk.Button(
            navegador, text="Localizar...", command=self._localizar_chrome
        ).grid(row=0, column=2)
        ttk.Button(
            navegador,
            text="Abrir Chrome",
            command=self._abrir_chrome,
            style="Primary.TButton",
        ).grid(row=0, column=3, padx=(8, 0))
        ttk.Label(
            navegador,
            text="Feche as janelas abertas do Chrome antes de iniciar pelo botão.",
            style="Muted.TLabel",
        ).grid(row=1, column=1, columnspan=3, sticky="w", padx=8, pady=(5, 0))

        configuracao = ttk.LabelFrame(
            execucao, text="Parâmetros da execução", padding=10
        )
        configuracao.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        configuracao.columnconfigure(1, weight=1)
        configuracao.columnconfigure(3, weight=1)
        ttk.Label(configuracao, text="Competência").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Entry(
            configuracao, textvariable=self.competencia_var, width=12
        ).grid(row=0, column=1, sticky="ew", padx=(8, 16))
        ttk.Label(configuracao, text="Vencimento").grid(
            row=0, column=2, sticky="w"
        )
        ttk.Entry(
            configuracao, textvariable=self.vencimento_var, width=14
        ).grid(row=0, column=3, sticky="ew", padx=8)
        ttk.Checkbutton(
            configuracao,
            text="Baixar todos os vencimentos",
            variable=self.todos_var,
        ).grid(row=0, column=4, sticky="w", padx=(8, 0))
        ttk.Label(configuracao, text="Pasta de destino").grid(
            row=1, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Entry(configuracao, textvariable=self.pasta_var).grid(
            row=1, column=1, columnspan=3, sticky="ew", padx=8, pady=(8, 0)
        )
        ttk.Button(
            configuracao, text="Escolher...", command=self._localizar_pasta
        ).grid(row=1, column=4, sticky="e", pady=(8, 0))
        ttk.Button(
            configuracao,
            text="Salvar configurações",
            command=self._salvar_configuracao,
        ).grid(row=1, column=5, sticky="e", padx=(8, 0), pady=(8, 0))

        controles = ttk.Frame(execucao)
        controles.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self.conectar_botao = ttk.Button(
            controles,
            text="Conectar e aguardar certificado",
            command=self._iniciar_conexao,
            style="Primary.TButton",
        )
        self.conectar_botao.pack(side="left")
        self.iniciar_botao = ttk.Button(
            controles,
            text="Continuar automação",
            command=self._continuar_automacao,
            state="disabled",
        )
        self.iniciar_botao.pack(side="left", padx=8)
        self.parar_botao = ttk.Button(
            controles,
            text="Interromper",
            command=self._interromper_automacao,
            state="disabled",
            style="Danger.TButton",
        )
        self.parar_botao.pack(side="left")
        ttk.Label(
            controles, textvariable=self.status_var, style="Muted.TLabel"
        ).pack(side="left", padx=12)

        resumo_frame = ttk.LabelFrame(
            execucao, text="Resumo por empresa", padding=8
        )
        resumo_frame.grid(row=4, column=0, sticky="nsew", pady=(0, 8))
        resumo_frame.columnconfigure(0, weight=1)
        resumo_frame.rowconfigure(0, weight=1)
        self.resumo = ttk.Treeview(
            resumo_frame,
            columns=("status", "empresa", "cnpj", "motivo"),
            show="headings",
            height=3,
        )
        for coluna, titulo in (
            ("status", "Resultado"),
            ("empresa", "Empresa"),
            ("cnpj", "CNPJ"),
            ("motivo", "Motivo"),
        ):
            self.resumo.heading(coluna, text=titulo)
        self.resumo.column("status", width=95, anchor="w", stretch=False)
        self.resumo.column("empresa", width=180, anchor="w")
        self.resumo.column("cnpj", width=140, anchor="w", stretch=False)
        self.resumo.column("motivo", width=440, anchor="w")
        self.resumo.tag_configure("OK", foreground=self.cores["acento"])
        self.resumo.tag_configure("Falha", foreground=self.cores["perigo"])
        self.resumo.tag_configure("Parcial", foreground="#98651b")
        self.resumo.grid(row=0, column=0, sticky="nsew")
        resumo_barra = ttk.Scrollbar(
            resumo_frame, orient="vertical", command=self.resumo.yview
        )
        resumo_barra.grid(row=0, column=1, sticky="ns")
        self.resumo.configure(yscrollcommand=resumo_barra.set)

        log_frame = ttk.LabelFrame(execucao, text="Andamento detalhado", padding=8)
        log_frame.grid(row=5, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log = tk.Text(
            log_frame,
            height=3,
            wrap="word",
            state="disabled",
            background="#f8fbf9",
            foreground=self.cores["texto"],
            insertbackground=self.cores["texto"],
            font=("Consolas", 9),
            relief="flat",
            padx=8,
            pady=6,
        )
        self.log.grid(row=0, column=0, sticky="nsew")
        log_barra = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        log_barra.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=log_barra.set)

        empresas.columnconfigure(0, weight=1)
        empresas.rowconfigure(1, weight=1)
        grupo_frame = ttk.LabelFrame(empresas, text="Grupos de gestores", padding=10)
        grupo_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        grupo_frame.columnconfigure(1, weight=1)
        ttk.Label(grupo_frame, text="Grupo selecionado").grid(
            row=0, column=0, sticky="w"
        )
        self.grupo_combo = ttk.Combobox(
            grupo_frame,
            textvariable=self.grupo_ativo_var,
            state="readonly",
            width=28,
        )
        self.grupo_combo.grid(row=0, column=1, sticky="ew", padx=8)
        self.grupo_combo.bind("<<ComboboxSelected>>", self._selecionar_grupo)
        ttk.Entry(grupo_frame, textvariable=self.novo_grupo_var, width=24).grid(
            row=0, column=2, sticky="ew", padx=(8, 6)
        )
        ttk.Button(
            grupo_frame,
            text="Criar grupo",
            command=self._criar_grupo,
            style="Primary.TButton",
        ).grid(row=0, column=3)
        ttk.Button(
            grupo_frame,
            text="Remover grupo",
            command=self._remover_grupo,
            style="Danger.TButton",
        ).grid(row=0, column=4, padx=(8, 0))

        lista_frame = ttk.LabelFrame(
            empresas, text="Empresas do grupo selecionado", padding=8
        )
        lista_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        lista_frame.columnconfigure(0, weight=1)
        lista_frame.rowconfigure(0, weight=1)
        self.tabela = ttk.Treeview(
            lista_frame, columns=("cnpj", "nome"), show="headings", height=10
        )
        self.tabela.heading("cnpj", text="CNPJ")
        self.tabela.heading("nome", text="Nome da empresa")
        self.tabela.column("cnpj", width=190, anchor="w", stretch=False)
        self.tabela.column("nome", width=600, anchor="w")
        self.tabela.grid(row=0, column=0, sticky="nsew")
        self.tabela.bind("<<TreeviewSelect>>", self._selecionar_empresa)
        barra = ttk.Scrollbar(lista_frame, orient="vertical", command=self.tabela.yview)
        barra.grid(row=0, column=1, sticky="ns")
        self.tabela.configure(yscrollcommand=barra.set)

        cadastro = ttk.LabelFrame(empresas, text="Cadastro da empresa", padding=10)
        cadastro.grid(row=2, column=0, sticky="ew")
        cadastro.columnconfigure(1, weight=1)
        ttk.Label(cadastro, text="CNPJ").grid(row=0, column=0, sticky="w")
        ttk.Entry(cadastro, textvariable=self.cnpj_var, width=24).grid(
            row=1, column=0, sticky="ew", padx=(0, 10)
        )
        ttk.Label(cadastro, text="Nome da empresa").grid(
            row=0, column=1, sticky="w"
        )
        ttk.Entry(cadastro, textvariable=self.nome_var).grid(
            row=1, column=1, sticky="ew", padx=(0, 10)
        )
        botoes_cadastro = ttk.Frame(cadastro)
        botoes_cadastro.grid(row=1, column=2, sticky="e")
        ttk.Button(
            botoes_cadastro,
            text="Adicionar",
            command=self._adicionar_empresa,
            style="Primary.TButton",
        ).pack(side="left")
        ttk.Button(
            botoes_cadastro,
            text="Atualizar",
            command=self._atualizar_empresa,
        ).pack(side="left", padx=6)
        ttk.Button(
            botoes_cadastro,
            text="Remover",
            command=self._remover_empresa,
            style="Danger.TButton",
        ).pack(side="left")
        ttk.Button(
            botoes_cadastro,
            text="Importar CSV",
            command=self._importar_csv,
        ).pack(side="left", padx=(6, 0))

    def _carregar_arquivos(self):
        if CONFIG_PATH.exists():
            try:
                with CONFIG_PATH.open(encoding="utf-8") as arquivo:
                    config = json.load(arquivo)
                self.competencia_var.set(config.get("competencia", self.competencia_var.get()))
                pasta = config.get("pasta_download") or pasta_download_padrao()
                self.pasta_var.set(pasta)
                self.vencimento_var.set(
                    config.get("vencimento_desejado", self.vencimento_var.get()) or ""
                )
                self.todos_var.set(config.get("baixar_todos_vencimentos", False))
                self.chrome_var.set(config.get("chrome_executable", self.chrome_var.get()))
                if isinstance(config.get("grupo_ativo"), str):
                    self.grupo_ativo_var.set(config["grupo_ativo"])
            except (OSError, json.JSONDecodeError, AttributeError) as erro:
                messagebox.showerror("Configuração inválida", f"Não foi possível ler a configuração:\n{erro}")

        if EMPRESAS_PATH.exists():
            try:
                with EMPRESAS_PATH.open(encoding="utf-8") as arquivo:
                    dados = json.load(arquivo)
                self.grupos, self.grupo_atual = self._normalizar_grupos(dados)
                if self.grupo_ativo_var.get() in self.grupos:
                    self.grupo_atual = self.grupo_ativo_var.get()
                elif not self.grupo_atual:
                    self.grupo_atual = "Geral"
                self.grupo_ativo_var.set(self.grupo_atual)
                self.empresas = list(self.grupos.get(self.grupo_atual, []))
                self._atualizar_grupos_combo()
                self._atualizar_tabela()
            except (OSError, json.JSONDecodeError, ValueError) as erro:
                messagebox.showerror("Empresas inválidas", f"Não foi possível ler empresas.json:\n{erro}")
        else:
            self.grupos = {"Geral": []}
            self.grupo_atual = "Geral"
            self.grupo_ativo_var.set(self.grupo_atual)
            self.empresas = []
            self._atualizar_grupos_combo()
            self._atualizar_tabela()

    def _normalizar_grupos(self, dados):
        if isinstance(dados, list):
            empresas = []
            vistos = set()
            for item in dados:
                if not isinstance(item, dict) or not item.get("cnpj") or not item.get("nome"):
                    raise ValueError("Cada item precisa ter os campos 'cnpj' e 'nome'.")
                cnpj = str(item["cnpj"]).strip()
                nome = str(item["nome"]).strip()
                if cnpj in vistos:
                    raise ValueError(f"CNPJ duplicado no grupo 'Geral': {cnpj}")
                vistos.add(cnpj)
                empresas.append({"cnpj": cnpj, "nome": nome})
            return {"Geral": empresas}, "Geral"

        if not isinstance(dados, dict):
            raise ValueError("O arquivo deve conter uma lista de empresas ou um objeto com grupos.")

        grupos_raw = dados.get("grupos", {})
        if not isinstance(grupos_raw, dict) or not grupos_raw:
            if isinstance(dados.get("empresas"), list):
                grupos_raw = {"Geral": dados["empresas"]}
            else:
                grupos_raw = {"Geral": []}

        grupos = {}
        for nome, itens in grupos_raw.items():
            nome_grupo = str(nome).strip()
            if not nome_grupo:
                continue
            if not isinstance(itens, list):
                raise ValueError(f"O grupo '{nome_grupo}' deve conter uma lista de empresas.")
            empresas = []
            vistos = set()
            for item in itens:
                if not isinstance(item, dict) or not item.get("cnpj") or not item.get("nome"):
                    raise ValueError("Cada item precisa ter os campos 'cnpj' e 'nome'.")
                cnpj = str(item["cnpj"]).strip()
                nome_empresa = str(item["nome"]).strip()
                if cnpj in vistos:
                    raise ValueError(f"CNPJ duplicado no grupo '{nome_grupo}': {cnpj}")
                vistos.add(cnpj)
                empresas.append({"cnpj": cnpj, "nome": nome_empresa})
            grupos[nome_grupo] = empresas

        if not grupos:
            grupos = {"Geral": []}

        grupo_ativo = str(dados.get("grupo_ativo") or next(iter(grupos))).strip()
        if grupo_ativo not in grupos:
            grupo_ativo = next(iter(grupos))
        return grupos, grupo_ativo

    def _atualizar_grupos_combo(self):
        nomes = list(self.grupos.keys())
        if self.grupo_atual not in nomes:
            self.grupo_atual = nomes[0] if nomes else "Geral"
        self.grupo_combo["values"] = nomes
        self.grupo_execucao_combo["values"] = nomes
        self.grupo_ativo_var.set(self.grupo_atual)

    def _salvar_empresas(self):
        try:
            payload = {"grupo_ativo": self.grupo_atual, "grupos": self.grupos}
            with EMPRESAS_PATH.open("w", encoding="utf-8") as arquivo:
                json.dump(payload, arquivo, ensure_ascii=False, indent=2)
        except OSError as erro:
            messagebox.showerror("Erro ao salvar", f"Não foi possível salvar empresas.json:\n{erro}")
            return False
        return True

    def _selecionar_grupo(self, _evento=None):
        nome = self.grupo_ativo_var.get().strip()
        if not nome or nome not in self.grupos:
            return
        self.grupo_atual = nome
        self.empresas = list(self.grupos.get(nome, []))
        self._atualizar_tabela()
        self.cnpj_var.set("")
        self.nome_var.set("")
        self.status_var.set(f"Grupo ativo: {nome}")

    def _criar_grupo(self):
        nome = self.novo_grupo_var.get().strip()
        if not nome:
            messagebox.showinfo("Nome do grupo", "Informe um nome para o novo grupo.")
            return
        nome = re.sub(r"\s+", " ", nome)
        if nome in self.grupos:
            messagebox.showerror("Grupo duplicado", f"O grupo '{nome}' já existe.")
            return
        self.grupos[nome] = []
        self.grupo_atual = nome
        self.empresas = []
        self.grupo_ativo_var.set(nome)
        self.novo_grupo_var.set("")
        self._atualizar_grupos_combo()
        self._atualizar_tabela()
        self._salvar_empresas()
        self.status_var.set(f"Grupo '{nome}' criado.")

    def _remover_grupo(self):
        nome = self.grupo_ativo_var.get().strip()
        if not nome or nome == "Geral":
            messagebox.showinfo("Grupo protegido", "O grupo 'Geral' não pode ser removido.")
            return
        if len(self.grupos) <= 1:
            messagebox.showinfo("Último grupo", "Crie outro grupo antes de remover este.")
            return
        if not messagebox.askyesno("Remover grupo", f"Deseja remover o grupo '{nome}' e todas as empresas dele?"):
            return
        del self.grupos[nome]
        self.grupo_atual = next(iter(self.grupos))
        self.grupo_ativo_var.set(self.grupo_atual)
        self.empresas = list(self.grupos.get(self.grupo_atual, []))
        self._atualizar_grupos_combo()
        self._atualizar_tabela()
        self._salvar_empresas()
        self.status_var.set(f"Grupo '{nome}' removido.")

    def _atualizar_tabela(self):
        self.tabela.delete(*self.tabela.get_children())
        for indice, empresa in enumerate(self.empresas):
            self.tabela.insert(
                "", "end", iid=str(indice), values=(empresa["cnpj"], empresa["nome"])
            )

    def _dados_empresa(self):
        cnpj = self.cnpj_var.get().strip()
        nome = self.nome_var.get().strip()
        if len(re.sub(r"\D", "", cnpj)) not in (11, 14):
            messagebox.showerror("CPF/CNPJ inválido", "Informe um CPF (11 dígitos) ou CNPJ (14 dígitos).")
            return None
        if not nome:
            messagebox.showerror("Nome inválido", "Informe o nome da empresa.")
            return None
        return {"cnpj": cnpj, "nome": nome}

    def _adicionar_empresa(self):
        empresa = self._dados_empresa()
        if empresa is None:
            return
        if any(item["cnpj"] == empresa["cnpj"] for item in self.empresas):
            messagebox.showerror("CNPJ duplicado", "Esse CNPJ já está cadastrado no grupo atual.")
            return
        self.empresas.append(empresa)
        self.grupos[self.grupo_atual] = list(self.empresas)
        if self._salvar_empresas():
            self._atualizar_tabela()
            self.cnpj_var.set("")
            self.nome_var.set("")

    def _importar_csv(self):
        caminho = filedialog.askopenfilename(
            title="Importar empresas (CSV)",
            filetypes=[("Arquivos CSV", "*.csv"), ("Todos os arquivos", "*.*")],
        )
        if not caminho:
            return

        conteudo = None
        for encoding in ("utf-8-sig", "latin-1"):
            try:
                conteudo = Path(caminho).read_text(encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
        if conteudo is None:
            messagebox.showerror("Erro ao ler CSV", "Não foi possível decodificar o arquivo CSV.")
            return

        linhas = [linha for linha in conteudo.splitlines() if linha.strip()]
        if not linhas:
            messagebox.showwarning("CSV vazio", "O arquivo selecionado não possui dados.")
            return

        delimitador = ";" if ";" in linhas[0] else ","
        cnpjs_existentes = {item["cnpj"] for item in self.empresas}
        importadas = 0
        ignoradas = 0

        for idx, linha in enumerate(csv.reader(linhas, delimiter=delimitador)):
            if len(linha) < 2:
                ignoradas += 1
                continue
            cnpj = re.sub(r"\D", "", linha[0].strip())
            nome = linha[1].strip()
            if idx == 0 and len(cnpj) not in (11, 14):
                # Pula cabeçalho (ex: CNPJ;Nome) sem contar como erro
                continue
            if len(cnpj) not in (11, 14) or not nome or cnpj in cnpjs_existentes:
                ignoradas += 1
                continue
            self.empresas.append({"cnpj": cnpj, "nome": nome})
            cnpjs_existentes.add(cnpj)
            importadas += 1

        if importadas > 0:
            self.grupos[self.grupo_atual] = list(self.empresas)
            if self._salvar_empresas():
                self._atualizar_tabela()
                self.status_var.set(f"{importadas} empresa(s) importada(s) do CSV.")

        messagebox.showinfo(
            "Importação concluída",
            f"Empresas importadas: {importadas}\nIgnoradas (duplicadas ou inválidas): {ignoradas}",
        )

    def _atualizar_empresa(self):
        selecionados = self.tabela.selection()
        empresa = self._dados_empresa()
        if empresa is None:
            return
        if not selecionados:
            messagebox.showinfo("Selecione uma empresa", "Selecione na lista a empresa que deseja atualizar.")
            return
        indice = int(selecionados[0])
        if any(i != indice and item["cnpj"] == empresa["cnpj"] for i, item in enumerate(self.empresas)):
            messagebox.showerror("CNPJ duplicado", "Esse CNPJ já está cadastrado no grupo atual.")
            return
        self.empresas[indice] = empresa
        self.grupos[self.grupo_atual] = list(self.empresas)
        if self._salvar_empresas():
            self._atualizar_tabela()
            self.cnpj_var.set("")
            self.nome_var.set("")

    def _remover_empresa(self):
        selecionados = self.tabela.selection()
        if not selecionados:
            messagebox.showinfo("Selecione uma empresa", "Selecione na lista a empresa que deseja remover.")
            return
        del self.empresas[int(selecionados[0])]
        self.grupos[self.grupo_atual] = list(self.empresas)
        if self._salvar_empresas():
            self._atualizar_tabela()
            self.cnpj_var.set("")
            self.nome_var.set("")

    def _selecionar_empresa(self, _evento):
        selecionados = self.tabela.selection()
        if selecionados:
            empresa = self.empresas[int(selecionados[0])]
            self.cnpj_var.set(empresa["cnpj"])
            self.nome_var.set(empresa["nome"])

    def _localizar_chrome(self):
        caminho = filedialog.askopenfilename(
            title="Selecione o Google Chrome",
            filetypes=(("Executável", "*.exe"), ("Todos os arquivos", "*")),
        )
        if caminho:
            self.chrome_var.set(caminho)

    def _localizar_pasta(self):
        caminho = filedialog.askdirectory(title="Selecione a pasta de downloads")
        if caminho:
            self.pasta_var.set(caminho)

    def _abrir_chrome(self):
        executavel = self.chrome_var.get().strip()
        if not executavel:
            messagebox.showerror("Chrome não encontrado", "Informe o caminho do executável do Chrome.")
            return

        debug_dir = r"C:\ChromeDebug"
        try:
            os.makedirs(debug_dir, exist_ok=True)
            subprocess.Popen(
                [
                    executavel,
                    "--remote-debugging-port=9222",
                    "--remote-allow-origins=*",
                    f"--user-data-dir={debug_dir}",
                    FGTS_URL,
                ]
            )
        except OSError as erro:
            messagebox.showerror("Não foi possível abrir o Chrome", str(erro))
            return
        self.status_var.set("Chrome aberto em modo debug. Faça login e selecione o certificado digital.")

    def _iniciar_conexao(self):
        licenciamento.revalidar_licenca_silenciosa(self.root)
        if not self.empresas:
            messagebox.showerror("Sem empresas", f"Cadastre pelo menos uma empresa no grupo '{self.grupo_atual}' antes de iniciar.")
            return
        if not self._salvar_configuracao():
            return
        self._exec_empresas = [dict(empresa) for empresa in self.empresas]
        self.resultados_execucao = []
        self.resumo.delete(*self.resumo.get_children())
        self._exec_config = {
            "competencia": self.competencia_var.get().strip(),
            "pasta_download": self.pasta_var.get().strip(),
            "vencimento": self.vencimento_var.get().strip() or None,
            "baixar_todos": self.todos_var.get(),
        }
        self.conectar_botao.configure(state="disabled")
        self.iniciar_botao.configure(state="disabled")
        self.status_var.set("Conectando ao Chrome...")
        self._escrever_log("Conectando ao Chrome na porta 9222...")
        self.continuar_evento = threading.Event()
        self.parar_evento = threading.Event()
        self.parar_botao.configure(state="normal")
        threading.Thread(target=self._executar_automacao, daemon=True).start()

    def _salvar_configuracao(self):
        competencia = self.competencia_var.get().strip()
        if not re.fullmatch(r"\d{2}/\d{4}", competencia):
            messagebox.showerror("Competência inválida", "Use o formato MM/AAAA.")
            return False
        pasta = self.pasta_var.get().strip()
        if not pasta:
            messagebox.showerror("Pasta inválida", "Informe a pasta onde os arquivos serão salvos.")
            return False
        config = {
            "competencia": competencia,
            "pasta_download": pasta,
            "vencimento_desejado": self.vencimento_var.get().strip() or None,
            "baixar_todos_vencimentos": self.todos_var.get(),
            "chrome_executable": self.chrome_var.get().strip(),
            "grupo_ativo": self.grupo_atual,
        }
        try:
            with CONFIG_PATH.open("w", encoding="utf-8") as arquivo:
                json.dump(config, arquivo, ensure_ascii=False, indent=2)
        except OSError as erro:
            messagebox.showerror("Erro ao salvar", f"Não foi possível salvar a configuração:\n{erro}")
            return False
        self.status_var.set("Configurações salvas.")
        return True

    def _executar_automacao(self):
        try:
            import fgtsexemplo

            fgtsexemplo.main(
                empresas={
                    empresa["cnpj"]: empresa["nome"] for empresa in self._exec_empresas
                },
                competencia=self._exec_config["competencia"],
                pasta_download=self._exec_config["pasta_download"],
                vencimento=self._exec_config["vencimento"],
                baixar_todos=self._exec_config["baixar_todos"],
                wait_for_start=self.continuar_evento,
                on_connected=lambda: self.eventos.put(("conectado", None)),
                log_callback=lambda mensagem: self.eventos.put(("log", mensagem)),
                result_callback=lambda resultado: self.eventos.put(("resultado", resultado)),
                stop_event=self.parar_evento,
            )
        except Exception as erro:
            self.eventos.put(("erro", str(erro)))
        else:
            self.eventos.put(("concluido", None))

    def _continuar_automacao(self):
        if self.continuar_evento:
            licenciamento.revalidar_licenca_silenciosa(self.root)
            self.iniciar_botao.configure(state="disabled")
            self.status_var.set("Automação em execução...")
            self.continuar_evento.set()

    def _interromper_automacao(self):
        if self.parar_evento and not self.parar_evento.is_set():
            self.parar_evento.set()
            if self.continuar_evento:
                self.continuar_evento.set()
            self.parar_botao.configure(state="disabled")
            self.iniciar_botao.configure(state="disabled")
            self.status_var.set(
                "Interrupção solicitada. A operação atual será finalizada primeiro."
            )

    def _adicionar_resultado(self, resultado):
        self.resultados_execucao.append(resultado)
        self.resumo.insert(
            "",
            "end",
            values=(
                resultado["status"],
                resultado["empresa"],
                resultado["cnpj"],
                resultado["motivo"],
            ),
        )

    def _escrever_log(self, mensagem):
        self.log.configure(state="normal")
        self.log.insert("end", mensagem + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _processar_eventos(self):
        while True:
            try:
                tipo, mensagem = self.eventos.get_nowait()
            except queue.Empty:
                break
            if tipo == "log":
                self._escrever_log(mensagem)
            elif tipo == "resultado":
                self._adicionar_resultado(mensagem)
            elif tipo == "conectado":
                if self.parar_evento and self.parar_evento.is_set():
                    self.status_var.set("Interrupção solicitada. Encerrando conexão...")
                else:
                    self.status_var.set(
                        "Conectado. Instale/selecione o certificado no Chrome e clique em Continuar."
                    )
                    self._escrever_log(
                        "Chrome conectado. Faça a etapa manual do certificado e clique em Continuar automação."
                    )
                    self.iniciar_botao.configure(state="normal")
            elif tipo == "erro":
                self.status_var.set("Não foi possível iniciar ou concluir a automação.")
                self._escrever_log(f"ERRO: {mensagem}")
                messagebox.showerror("Erro na automação", mensagem)
                self.conectar_botao.configure(state="normal")
                self.parar_botao.configure(state="disabled")
            elif tipo == "concluido":
                interrompida = self.parar_evento and self.parar_evento.is_set()
                if interrompida:
                    self.status_var.set("Execução interrompida.")
                    self._escrever_log("Execução interrompida pelo usuário.")
                else:
                    self.status_var.set("Execução concluída.")
                    self._escrever_log("Execução concluída.")
                self.conectar_botao.configure(state="normal")
                self.parar_botao.configure(state="disabled")
        self.root.after(150, self._processar_eventos)


def main():
    root = tk.Tk()
    root.withdraw()
    resultado_licenca = licenciamento.verificar_licenca_inicial(root)
    root.deiconify()
    app = InterfaceAutomacao(root)
    if resultado_licenca.em_tolerancia:
        app.status_var.set(f"Aviso de assinatura: {resultado_licenca.mensagem}")
    root.mainloop()


if __name__ == "__main__":
    main()
