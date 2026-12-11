import hashlib
import json
import os
import subprocess
import sys
import tkinter as tk
import uuid
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk

import requests


if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"


def _carregar_env_arquivo(caminho: Path = ENV_PATH) -> dict[str, str]:
    """Carrega variáveis simples de um arquivo .env sem depender de bibliotecas externas."""
    variaveis: dict[str, str] = {}
    if not caminho.exists():
        return variaveis
    try:
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            chave, valor = linha.split("=", 1)
            chave = chave.strip()
            valor = valor.strip().strip('"').strip("'")
            if chave:
                variaveis[chave] = valor
    except OSError:
        pass
    return variaveis


_ENV_LOCAL = _carregar_env_arquivo()


def _obter_config(nome: str, padrao: str) -> str:
    return os.environ.get(nome) or _ENV_LOCAL.get(nome) or padrao


# Placeholders de configuração do Supabase (substitua aqui ou defina no arquivo .env)
URL_API = _obter_config(
    "SUPABASE_EDGE_FUNCTION_URL",
    "https://qkqigighqwrtttpqaftu.supabase.co/functions/v1/validar-licenca",
)
ANON_KEY = _obter_config(
    "SUPABASE_ANON_KEY",
    "sb_publishable_Adq3nTP3H4eNo2qeJcxJNA_Ez8OD2FO",
)
TIMEOUT_REQUISICAO = 12


@dataclass
class ResultadoLicenca:
    valida: bool
    mensagem: str
    em_tolerancia: bool = False
    dias_restantes_tolerancia: int | None = None
    data_validade: str | None = None


def obter_caminho_licenca() -> Path:
    """Retorna o caminho seguro em %APPDATA% (ou equivalente) para armazenar a chave local."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    pasta = base / "AutomacaoFGTS"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "licenca.json"


def _coletar_identificador_maquina() -> str:
    """Coleta um identificador persistente de hardware/SO, priorizando métodos do Windows."""
    if os.name == "nt":
        # 1. Registro do Windows: MachineGuid (rápido e presente no Windows 10/11)
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
            ) as chave:
                machine_guid, _ = winreg.QueryValueEx(chave, "MachineGuid")
                if machine_guid and str(machine_guid).strip():
                    return f"win-guid:{str(machine_guid).strip()}"
        except Exception:
            pass

        # 2. WMIC (compatibilidade com sistemas legados)
        try:
            saida = subprocess.check_output(
                ["wmic", "csproduct", "get", "uuid"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=5,
            )
            linhas = [l.strip() for l in saida.splitlines() if l.strip() and "UUID" not in l.upper()]
            if linhas:
                return f"wmic-uuid:{linhas[0]}"
        except Exception:
            pass

        # 3. PowerShell CIM (substituto do WMIC no Windows 11 mais recente)
        try:
            saida = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance -ClassName Win32_ComputerSystemProduct).UUID",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=5,
            ).strip()
            if saida:
                return f"cim-uuid:{saida}"
        except Exception:
            pass
    else:
        machine_id = Path("/etc/machine-id")
        if machine_id.exists():
            conteudo = machine_id.read_text(encoding="utf-8").strip()
            if conteudo:
                return f"linux-id:{conteudo}"

    return f"mac-node:{uuid.getnode()}"


def obter_hwid() -> str:
    """Gera um hash SHA-256 curto (16 caracteres hexadecimais) único para a máquina."""
    identificador = _coletar_identificador_maquina()
    return hashlib.sha256(identificador.encode("utf-8")).hexdigest()[:16].upper()


def carregar_chave_local() -> str | None:
    """Lê a chave de licença salva localmente, se existir."""
    caminho = obter_caminho_licenca()
    if not caminho.exists():
        return None
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        chave = str(dados.get("chave_licenca", "")).strip()
        return chave or None
    except (OSError, ValueError, TypeError):
        return None


def salvar_chave_local(chave_licenca: str) -> None:
    """Persiste a chave de licença localmente."""
    caminho = obter_caminho_licenca()
    payload = {"chave_licenca": chave_licenca.strip()}
    caminho.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def remover_chave_local() -> None:
    """Remove a chave local caso precise ser substituída."""
    caminho = obter_caminho_licenca()
    try:
        if caminho.exists():
            caminho.unlink()
    except OSError:
        pass


def validar_licenca_online(chave_licenca: str, hwid: str) -> ResultadoLicenca:
    """Valida a chave de licença e o HWID contra a Edge Function do Supabase."""
    if "SEU-PROJETO.supabase.co" in URL_API or "SUA_SUPABASE_ANON_KEY" in ANON_KEY:
        return ResultadoLicenca(
            valida=False,
            mensagem=(
                "Configuração do servidor de licenciamento pendente.\n"
                "Defina SUPABASE_EDGE_FUNCTION_URL e SUPABASE_ANON_KEY em licenciamento.py ou no arquivo .env."
            ),
        )

    headers = {
        "Content-Type": "application/json",
        "apikey": ANON_KEY,
        "Authorization": f"Bearer {ANON_KEY}",
    }
    payload = {
        "chave_licenca": chave_licenca.strip(),
        "hwid": hwid.strip(),
    }

    try:
        resposta = requests.post(
            URL_API,
            json=payload,
            headers=headers,
            timeout=TIMEOUT_REQUISICAO,
        )
    except requests.exceptions.Timeout:
        return ResultadoLicenca(
            valida=False,
            mensagem="Tempo esgotado ao conectar ao servidor de licenças. Verifique sua internet e tente novamente.",
        )
    except requests.exceptions.RequestException as erro:
        return ResultadoLicenca(
            valida=False,
            mensagem=f"Não foi possível validar a licença online (sem conexão ou servidor indisponível).\n\nDetalhe: {erro}",
        )

    try:
        dados = resposta.json()
    except ValueError:
        return ResultadoLicenca(
            valida=False,
            mensagem=f"Resposta inválida do servidor de licenciamento (HTTP {resposta.status_code}).",
        )

    valida = bool(dados.get("valida", False))
    mensagem = str(dados.get("mensagem") or dados.get("error") or "Licença inválida ou expirada.")
    em_tolerancia = bool(dados.get("em_tolerancia", False))
    dias_tolerancia = dados.get("dias_restantes_tolerancia")
    data_validade = dados.get("data_validade")

    if resposta.status_code >= 400 and not valida:
        return ResultadoLicenca(valida=False, mensagem=mensagem)

    return ResultadoLicenca(
        valida=valida,
        mensagem=mensagem,
        em_tolerancia=em_tolerancia,
        dias_restantes_tolerancia=dias_tolerancia,
        data_validade=data_validade,
    )


def _solicitar_chave_modal(root: tk.Tk, hwid: str) -> str | None:
    """Abre um diálogo modal exibindo o HWID da máquina e solicitando a chave de licença."""
    resultado: dict[str, str | None] = {"chave": None}

    janela = tk.Toplevel(root)
    janela.title("Ativação de Licença - Automação FGTS")
    janela.resizable(False, False)
    janela.protocol("WM_DELETE_WINDOW", janela.destroy)

    frame = ttk.Frame(janela, padding=18)
    frame.pack(fill="both", expand=True)

    ttk.Label(
        frame,
        text="Ative sua licença mensal para usar a Automação FGTS",
        font=("Segoe UI", 10, "bold"),
    ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

    ttk.Label(
        frame,
        text="Identificador desta máquina (HWID):",
    ).grid(row=1, column=0, columnspan=2, sticky="w")

    hwid_var = tk.StringVar(value=hwid)
    hwid_entry = ttk.Entry(frame, textvariable=hwid_var, state="readonly", width=36)
    hwid_entry.grid(row=2, column=0, sticky="ew", pady=(2, 10))

    def copiar_hwid():
        janela.clipboard_clear()
        janela.clipboard_append(hwid)
        janela.update()

    ttk.Button(frame, text="Copiar HWID", command=copiar_hwid).grid(
        row=2, column=1, padx=(8, 0), pady=(2, 10)
    )

    ttk.Label(frame, text="Chave de licença:").grid(row=3, column=0, columnspan=2, sticky="w")
    chave_var = tk.StringVar()
    chave_entry = ttk.Entry(frame, textvariable=chave_var, width=36)
    chave_entry.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(2, 14))
    chave_entry.focus_set()

    botoes = ttk.Frame(frame)
    botoes.grid(row=5, column=0, columnspan=2, sticky="e")

    def confirmar(_evento=None):
        valor = chave_var.get().strip()
        if not valor:
            messagebox.showwarning("Chave obrigatória", "Informe a chave de licença.", parent=janela)
            return
        resultado["chave"] = valor
        janela.destroy()

    def cancelar():
        resultado["chave"] = None
        janela.destroy()

    ttk.Button(botoes, text="Cancelar", command=cancelar).pack(side="right", padx=(8, 0))
    ttk.Button(botoes, text="Validar e Ativar", command=confirmar).pack(side="right")

    janela.bind("<Return>", confirmar)
    janela.update_idletasks()
    largura = janela.winfo_width()
    altura = janela.winfo_height()
    x = (janela.winfo_screenwidth() - largura) // 2
    y = (janela.winfo_screenheight() - altura) // 2
    janela.geometry(f"+{x}+{y}")

    janela.grab_set()
    root.wait_window(janela)
    return resultado["chave"]


def verificar_licenca_inicial(root: tk.Tk) -> ResultadoLicenca:
    """
    Executa a verificação completa antes de exibir a janela principal do Tkinter.
    Se a validação falhar ou for cancelada, exibe o erro e encerra o processo.
    """
    hwid = obter_hwid()
    chave = carregar_chave_local()
    chave_nova = False

    if not chave:
        chave = _solicitar_chave_modal(root, hwid)
        if not chave:
            messagebox.showerror(
                "Licença necessária",
                "É necessário informar uma chave de licença válida para utilizar o aplicativo.",
                parent=root,
            )
            root.destroy()
            sys.exit(1)
        chave_nova = True

    resultado = validar_licenca_online(chave, hwid)
    if not resultado.valida:
        messagebox.showerror(
            "Acesso Bloqueado",
            f"{resultado.mensagem}\n\nHWID da máquina: {hwid}",
            parent=root,
        )
        root.destroy()
        sys.exit(1)

    if chave_nova:
        salvar_chave_local(chave)

    if resultado.em_tolerancia:
        messagebox.showwarning(
            "Aviso de Assinatura",
            resultado.mensagem,
            parent=root,
        )

    return resultado


def revalidar_licenca_silenciosa(parent: tk.Misc | None = None) -> bool:
    """
    Revalidação silenciosa antes do processamento em lote.
    Não exibe UI em caso de sucesso normal; bloqueia e encerra em caso de falha.
    """
    hwid = obter_hwid()
    chave = carregar_chave_local()
    if not chave:
        messagebox.showerror(
            "Acesso Bloqueado",
            "Nenhuma licença ativa encontrada nesta máquina. O aplicativo será encerrado.",
            parent=parent,
        )
        if parent is not None:
            try:
                parent.winfo_toplevel().destroy()
            except Exception:
                pass
        sys.exit(1)

    resultado = validar_licenca_online(chave, hwid)
    if not resultado.valida:
        messagebox.showerror(
            "Acesso Bloqueado",
            f"Sua licença não é mais válida:\n{resultado.mensagem}\n\nHWID: {hwid}",
            parent=parent,
        )
        if parent is not None:
            try:
                parent.winfo_toplevel().destroy()
            except Exception:
                pass
        sys.exit(1)

    return True
