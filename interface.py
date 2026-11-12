import json
import os
import queue
import re
import shutil
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


BASE_DIR = Path(__file__).resolve().parent
EMPRESAS_PATH = BASE_DIR / "empresas.json"
CONFIG_PATH = BASE_DIR / "configuracao.json"
FGTS_URL = "https://fgtsdigital.sistema.gov.br/portal/servicos"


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
        self.root.geometry("850x720")
        self.root.minsize(720, 600)
        self.eventos = queue.Queue()
        self.continuar_evento = None
        self.empresas = []

        self._criar_variaveis()
        self._criar_interface()
        self._carregar_arquivos()
        self.root.after(150, self._processar_eventos)

    def _criar_variaveis(self):
        self.chrome_var = tk.StringVar(value=chrome_padrao())
        self.competencia_var = tk.StringVar(value="09/2026")
        self.pasta_var = tk.StringVar(value=str(Path.home() / "Downloads" / "GuiasFGTS"))
        self.vencimento_var = tk.StringVar(value="20/10/2026")
        self.todos_var = tk.BooleanVar(value=False)
        self.cnpj_var = tk.StringVar()
        self.nome_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Pronto. Configure as empresas e abra o Chrome.")

    def _criar_interface(self):
        principal = ttk.Frame(self.root, padding=14)
        principal.pack(fill="both", expand=True)
        principal.columnconfigure(0, weight=1)
        principal.rowconfigure(2, weight=1)
        principal.rowconfigure(4, weight=1)

        navegador = ttk.LabelFrame(principal, text="Chrome e acesso ao FGTS Digital", padding=10)
        navegador.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        navegador.columnconfigure(1, weight=1)
        ttk.Label(navegador, text="Executável do Chrome:").grid(row=0, column=0, sticky="w")
        ttk.Entry(navegador, textvariable=self.chrome_var).grid(
            row=0, column=1, sticky="ew", padx=8
        )
        ttk.Button(navegador, text="Localizar...", command=self._localizar_chrome).grid(
            row=0, column=2
        )
        ttk.Button(navegador, text="Abrir Chrome", command=self._abrir_chrome).grid(
            row=1, column=1, sticky="w", pady=(8, 0)
        )
        ttk.Label(
            navegador,
            text="Feche todas as janelas do Chrome antes de abrir pelo botão.",
        ).grid(row=1, column=2, sticky="w", padx=8, pady=(8, 0))

        configuracao = ttk.LabelFrame(principal, text="Configurações da execução", padding=10)
        configuracao.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        configuracao.columnconfigure(1, weight=1)
        ttk.Label(configuracao, text="Competência (MM/AAAA):").grid(row=0, column=0, sticky="w")
        ttk.Entry(configuracao, textvariable=self.competencia_var, width=14).grid(
            row=0, column=1, sticky="w", padx=8, pady=3
        )
        ttk.Label(configuracao, text="Vencimento específico (DD/MM/AAAA):").grid(
            row=0, column=2, sticky="w"
        )
        ttk.Entry(configuracao, textvariable=self.vencimento_var, width=16).grid(
            row=0, column=3, sticky="w", padx=8, pady=3
        )
        ttk.Checkbutton(
            configuracao,
            text="Baixar todos os vencimentos disponíveis",
            variable=self.todos_var,
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=3)
        ttk.Label(configuracao, text="Pasta para salvar guias e relatórios:").grid(
            row=2, column=0, sticky="w"
        )
        ttk.Entry(configuracao, textvariable=self.pasta_var).grid(
            row=2, column=1, columnspan=2, sticky="ew", padx=8, pady=3
        )
        ttk.Button(configuracao, text="Localizar...", command=self._localizar_pasta).grid(
            row=2, column=3
        )
        ttk.Button(
            configuracao, text="Salvar configurações", command=self._salvar_configuracao
        ).grid(row=3, column=1, sticky="w", padx=8, pady=(6, 0))

        empresas_frame = ttk.LabelFrame(principal, text="Empresas", padding=10)
        empresas_frame.grid(row=2, column=0, sticky="nsew", pady=(0, 10))
        empresas_frame.columnconfigure(0, weight=1)
        empresas_frame.rowconfigure(0, weight=1)
        self.tabela = ttk.Treeview(
            empresas_frame, columns=("cnpj", "nome"), show="headings", height=7
        )
        self.tabela.heading("cnpj", text="CNPJ")
        self.tabela.heading("nome", text="Nome da empresa")
        self.tabela.column("cnpj", width=190, anchor="w")
        self.tabela.column("nome", width=400, anchor="w")
        self.tabela.grid(row=0, column=0, columnspan=4, sticky="nsew")
        self.tabela.bind("<<TreeviewSelect>>", self._selecionar_empresa)
        barra = ttk.Scrollbar(empresas_frame, orient="vertical", command=self.tabela.yview)
        barra.grid(row=0, column=4, sticky="ns")
        self.tabela.configure(yscrollcommand=barra.set)

        ttk.Label(empresas_frame, text="CNPJ:").grid(row=1, column=0, sticky="w", pady=(8, 2))
        ttk.Entry(empresas_frame, textvariable=self.cnpj_var, width=24).grid(
            row=2, column=0, sticky="ew", padx=(0, 8)
        )
        ttk.Label(empresas_frame, text="Nome:").grid(row=1, column=1, sticky="w", pady=(8, 2))
        ttk.Entry(empresas_frame, textvariable=self.nome_var).grid(
            row=2, column=1, columnspan=3, sticky="ew"
        )
        ttk.Button(empresas_frame, text="Adicionar", command=self._adicionar_empresa).grid(
            row=3, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Button(empresas_frame, text="Atualizar selecionada", command=self._atualizar_empresa).grid(
            row=3, column=1, sticky="w", pady=(8, 0)
        )
        ttk.Button(empresas_frame, text="Remover selecionada", command=self._remover_empresa).grid(
            row=3, column=2, sticky="w", pady=(8, 0)
        )

        controles = ttk.Frame(principal)
        controles.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self.conectar_botao = ttk.Button(
            controles,
            text="Conectar e aguardar certificado",
            command=self._iniciar_conexao,
        )
        self.conectar_botao.pack(side="left")
        self.iniciar_botao = ttk.Button(
            controles,
            text="Continuar automação",
            command=self._continuar_automacao,
            state="disabled",
        )
        self.iniciar_botao.pack(side="left", padx=8)
        ttk.Label(controles, textvariable=self.status_var).pack(side="left", padx=8)

        log_frame = ttk.LabelFrame(principal, text="Andamento", padding=8)
        log_frame.grid(row=4, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log = tk.Text(log_frame, height=9, wrap="word", state="disabled")
        self.log.grid(row=0, column=0, sticky="nsew")
        log_barra = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        log_barra.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=log_barra.set)

    def _carregar_arquivos(self):
        if CONFIG_PATH.exists():
            try:
                with CONFIG_PATH.open(encoding="utf-8") as arquivo:
                    config = json.load(arquivo)
                self.competencia_var.set(config.get("competencia", self.competencia_var.get()))
                self.pasta_var.set(config.get("pasta_download", self.pasta_var.get()))
                self.vencimento_var.set(
                    config.get("vencimento_desejado", self.vencimento_var.get()) or ""
                )
                self.todos_var.set(config.get("baixar_todos_vencimentos", False))
                self.chrome_var.set(config.get("chrome_executable", self.chrome_var.get()))
            except (OSError, json.JSONDecodeError, AttributeError) as erro:
                messagebox.showerror("Configuração inválida", f"Não foi possível ler a configuração:\n{erro}")

        if EMPRESAS_PATH.exists():
            try:
                with EMPRESAS_PATH.open(encoding="utf-8") as arquivo:
                    dados = json.load(arquivo)
                if not isinstance(dados, list):
                    raise ValueError("O arquivo deve conter uma lista de empresas.")
                for empresa in dados:
                    if not isinstance(empresa, dict) or not empresa.get("cnpj") or not empresa.get("nome"):
                        raise ValueError("Cada item precisa ter os campos 'cnpj' e 'nome'.")
                self.empresas = [
                    {"cnpj": str(item["cnpj"]), "nome": str(item["nome"])} for item in dados
                ]
                self._atualizar_tabela()
            except (OSError, json.JSONDecodeError, ValueError) as erro:
                messagebox.showerror("Empresas inválidas", f"Não foi possível ler empresas.json:\n{erro}")

    def _salvar_empresas(self):
        try:
            with EMPRESAS_PATH.open("w", encoding="utf-8") as arquivo:
                json.dump(self.empresas, arquivo, ensure_ascii=False, indent=2)
        except OSError as erro:
            messagebox.showerror("Erro ao salvar", f"Não foi possível salvar empresas.json:\n{erro}")
            return False
        return True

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
        }
        try:
            with CONFIG_PATH.open("w", encoding="utf-8") as arquivo:
                json.dump(config, arquivo, ensure_ascii=False, indent=2)
        except OSError as erro:
            messagebox.showerror("Erro ao salvar", f"Não foi possível salvar a configuração:\n{erro}")
            return False
        self.status_var.set("Configurações salvas.")
        return True

    def _atualizar_tabela(self):
        self.tabela.delete(*self.tabela.get_children())
        for indice, empresa in enumerate(self.empresas):
            self.tabela.insert(
                "", "end", iid=str(indice), values=(empresa["cnpj"], empresa["nome"])
            )

    def _dados_empresa(self):
        cnpj = self.cnpj_var.get().strip()
        nome = self.nome_var.get().strip()
        if len(re.sub(r"\D", "", cnpj)) != 14:
            messagebox.showerror("CNPJ inválido", "Informe um CNPJ com 14 dígitos.")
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
            messagebox.showerror("CNPJ duplicado", "Esse CNPJ já está cadastrado.")
            return
        self.empresas.append(empresa)
        if self._salvar_empresas():
            self._atualizar_tabela()
            self.cnpj_var.set("")
            self.nome_var.set("")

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
            messagebox.showerror("CNPJ duplicado", "Esse CNPJ já está cadastrado.")
            return
        self.empresas[indice] = empresa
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
        try:
            subprocess.Popen(
                [executavel, "--remote-debugging-port=9222", FGTS_URL]
            )
        except OSError as erro:
            messagebox.showerror("Não foi possível abrir o Chrome", str(erro))
            return
        self.status_var.set("Chrome aberto. Faça login e selecione o certificado digital.")

    def _iniciar_conexao(self):
        if not self.empresas:
            messagebox.showerror("Sem empresas", "Cadastre pelo menos uma empresa antes de iniciar.")
            return
        if not self._salvar_configuracao():
            return
        self._exec_empresas = [dict(empresa) for empresa in self.empresas]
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
        threading.Thread(target=self._executar_automacao, daemon=True).start()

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
            )
        except Exception as erro:
            self.eventos.put(("erro", str(erro)))
        else:
            self.eventos.put(("concluido", None))

    def _continuar_automacao(self):
        if self.continuar_evento:
            self.iniciar_botao.configure(state="disabled")
            self.status_var.set("Automação em execução...")
            self.continuar_evento.set()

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
            elif tipo == "conectado":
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
            elif tipo == "concluido":
                self.status_var.set("Execução concluída.")
                self._escrever_log("Execução concluída.")
                self.conectar_botao.configure(state="normal")
        self.root.after(150, self._processar_eventos)


def main():
    root = tk.Tk()
    InterfaceAutomacao(root)
    root.mainloop()


if __name__ == "__main__":
    main()
