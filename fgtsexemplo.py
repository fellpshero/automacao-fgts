from playwright.sync_api import sync_playwright
from datetime import datetime
import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# AUTOMAÇÃO FGTS - Emissão de Guias e Relatórios
# ---------------------------------------------------------------------------
# 
# CONFIGURAÇÕES DISPONÍVEIS (edite conforme necessário):
#
# 1. COMPETENCIA: Mês/Ano a processar (ex: "07/2026")
# 2. VENCIMENTO_DESEJADO: Específica qual data de vencimento baixar
#    - None (padrão) = baixa TODAS as datas disponíveis
#    - "20/09/2026" = baixa APENAS guias com esse vencimento
# 3. BAIXAR_TODOS_VENCIMENTOS: True = ignora VENCIMENTO_DESEJADO e baixa tudo
#
# EXEMPLOS DE USO:
# - Baixar TODAS as guias da competência: deixe BAIXAR_TODOS_VENCIMENTOS = True
# - Baixar APENAS vencimento 20/08/2026: defina VENCIMENTO_DESEJADO = "20/08/2026"
# - Processar competência diferente: altere COMPETENCIA = "08/2026"
#
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# LOG - registra tudo em arquivo alem de mostrar no cmd, pra revisar depois
# ---------------------------------------------------------------------------

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
EMPRESAS_PATH = BASE_DIR / "empresas.json"
CONFIG_PATH = BASE_DIR / "configuracao.json"


def pasta_download_padrao():
    return str(Path.home() / "Downloads" / "GuiasFGTS")


def carregar_empresas(grupo=None):
    """Carrega as empresas editadas pela interface ou pelo arquivo JSON.
    Aceita o formato antigo (lista simples) e o novo (objetos com grupos).
    """
    try:
        with EMPRESAS_PATH.open(encoding="utf-8") as arquivo:
            empresas = json.load(arquivo)
    except FileNotFoundError:
        return {}

    if isinstance(empresas, list):
        dados_para_processar = empresas
    elif isinstance(empresas, dict):
        grupos = empresas.get("grupos", {})
        if isinstance(grupos, dict) and grupos:
            nome_grupo = grupo or empresas.get("grupo_ativo") or next(iter(grupos))
            dados_para_processar = grupos.get(nome_grupo, [])
        elif isinstance(empresas.get("empresas"), list):
            dados_para_processar = empresas["empresas"]
        else:
            raise ValueError(
                f"O arquivo {EMPRESAS_PATH.name} deve conter uma lista de empresas ou um objeto com grupos."
            )
    else:
        raise ValueError(f"O arquivo {EMPRESAS_PATH.name} deve conter uma lista de empresas.")

    resultado = {}
    for item in dados_para_processar:
        if not isinstance(item, dict):
            raise ValueError("Cada empresa deve ter os campos 'cnpj' e 'nome'.")
        cnpj = str(item.get("cnpj", "")).strip()
        nome = str(item.get("nome", "")).strip()
        if not cnpj or not nome:
            raise ValueError("Cada empresa precisa ter CNPJ e nome preenchidos.")
        if cnpj in resultado:
            raise ValueError(f"CNPJ duplicado no arquivo de empresas: {cnpj}")
        resultado[cnpj] = nome
    return resultado


def carregar_configuracao():
    padrao = {
        "competencia": "09/2026",
        "pasta_download": pasta_download_padrao(),
        "vencimento_desejado": "20/10/2026",
        "baixar_todos_vencimentos": False,
    }
    try:
        with CONFIG_PATH.open(encoding="utf-8") as arquivo:
            configuracao = json.load(arquivo)
    except FileNotFoundError:
        return padrao
    if not isinstance(configuracao, dict):
        raise ValueError(f"O arquivo {CONFIG_PATH.name} deve conter um objeto JSON.")
    padrao.update(configuracao)
    return padrao


def registrar(mensagem):
    print(mensagem)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            hora = datetime.now().strftime("%H:%M:%S")
            f.write(f"[{hora}] {mensagem}\n")
    except OSError as erro:
        aviso = f"Não foi possível gravar no arquivo de log: {erro}"
        print(aviso)
        if LOG_CALLBACK:
            LOG_CALLBACK(aviso)
    if LOG_CALLBACK:
        LOG_CALLBACK(mensagem)

# ---------------------------------------------------------------------------
# CONFIGURAÇÕES
# ---------------------------------------------------------------------------

CNPJS_EMPRESAS = {}
COMPETENCIA = "09/2026"
PASTA_DOWNLOAD = pasta_download_padrao()
LOG_PATH = str(Path(PASTA_DOWNLOAD) / "log_execucao.txt")

# OPÇÕES DE FILTRAGEM
VENCIMENTO_DESEJADO = "20/10/2026"  # None = baixa TODAS as guias, ou especifique "18/08/2026" para uma específica
BAIXAR_TODOS_VENCIMENTOS = False  # True = baixa todos os vencimentos disponíveis
LOG_CALLBACK = None


# ---------------------------------------------------------------------------
# FUNÇÕES DE AUTOMAÇÃO
# ---------------------------------------------------------------------------

def desmarcar_rescisorio(page, nome_empresa):
    """Desmarca a checkbox de Rescisório após selecionar competência.
    Retorna True se conseguiu desmarcar, False caso contrário."""
    try:
        checkbox_rescisorio = page.locator("#h-checkbox-2")
        if checkbox_rescisorio.count() > 0:
            if checkbox_rescisorio.is_checked(timeout=1000):
                checkbox_rescisorio.click(force=True)
                page.wait_for_timeout(500)
                registrar(f"  ✓ Rescisório desmarcado")
                return True
        else:
            registrar(f"  ⚠️ Checkbox rescisório não encontrado")
            return False
    except Exception as e:
        registrar(f"  ⚠️ Erro ao desmarcar rescisório: {str(e)}")
        return False


def obter_metricas_rolagem(page):
    return page.evaluate("""() => {
        const elemento = document.scrollingElement || document.documentElement;
        return {
            topo: elemento.scrollTop,
            altura: elemento.scrollHeight,
            viewport: elemento.clientHeight
        };
    }""")


def rolar_pagina(page):
    metricas_antes = obter_metricas_rolagem(page)
    page.evaluate("""() => {
        const elemento = document.scrollingElement || document.documentElement;
        const passo = Math.max(300, Math.floor(elemento.clientHeight * 0.7));
        elemento.scrollTop = Math.min(elemento.scrollTop + passo, elemento.scrollHeight);
    }""")
    page.wait_for_timeout(300)
    metricas_depois = obter_metricas_rolagem(page)
    no_fim = (
        metricas_depois["top"] + metricas_depois["viewport"]
        >= metricas_depois["altura"] - 1
    )
    sem_progresso = (
        metricas_depois["top"] == metricas_antes["top"]
        and metricas_depois["altura"] == metricas_antes["altura"]
    )
    return no_fim and sem_progresso


def criar_localizador_vencimento(page, vencimento):
    padrao = re.compile(
        rf"Vencimento da Guia:\s*{re.escape(vencimento)}(?=\s|$)"
    )
    return page.locator("span.input.align-middle").filter(has_text=padrao)


def listar_vencimentos_disponiveis(page, vencimento_alvo=None):
    """Lista todas as datas de vencimento ÚNICAS disponíveis na página após pesquisar.
    Retorna uma lista com as datas encontradas (ex: ["18/08/2026", "20/08/2026"])."""
    vencimentos_unicos = set()
    fim_sem_progresso = 0
    page.evaluate("""() => {
        const elemento = document.scrollingElement || document.documentElement;
        elemento.scrollTop = 0;
    }""")

    for _ in range(100):
        titulos = page.locator("span.input.align-middle").all_inner_texts()
        for texto in titulos:
            correspondencia = re.search(
                r"Vencimento da Guia:\s*(\d{2}/\d{2}/\d{4})", texto
            )
            if correspondencia:
                vencimentos_unicos.add(correspondencia.group(1))

        if vencimento_alvo and vencimento_alvo in vencimentos_unicos:
            break

        fim_sem_progresso = fim_sem_progresso + 1 if rolar_pagina(page) else 0
        if fim_sem_progresso >= 2:
            break

    vencimentos = sorted(vencimentos_unicos)
    for data in vencimentos:
        registrar(f"  → Vencimento encontrado: {data}")

    return vencimentos


def filtrar_vencimento(vencimentos_disponiveis, vencimento_selecionado):
    """Filtra os vencimentos baseado na seleção do usuário.
    Se BAIXAR_TODOS_VENCIMENTOS=True, retorna todos.
    Se vencimento_selecionado especificado, retorna apenas esse."""
    if BAIXAR_TODOS_VENCIMENTOS:
        return vencimentos_disponiveis
    elif vencimento_selecionado and vencimento_selecionado in vencimentos_disponiveis:
        return [vencimento_selecionado]
    elif vencimento_selecionado:
        registrar(f"  ⚠️ Vencimento {vencimento_selecionado} não encontrado. Nenhuma guia será baixada.")
        return []
    else:
        return vencimentos_disponiveis


def obter_card_guia_por_vencimento(page, vencimento):
    """Localiza o card específico de uma guia pelo seu vencimento.
    Retorna o card (locator) se encontrado, None caso contrário."""
    page.evaluate("""() => {
        const elemento = document.scrollingElement || document.documentElement;
        elemento.scrollTop = 0;
    }""")
    fim_sem_progresso = 0

    for _ in range(100):
        titulo = criar_localizador_vencimento(page, vencimento).first
        if titulo.count() > 0:
            titulo.scroll_into_view_if_needed()
            card = titulo.locator("xpath=..")
            if card.get_by_role("button", name="Emitir guia").count() > 0:
                return card

        fim_sem_progresso = fim_sem_progresso + 1 if rolar_pagina(page) else 0
        if fim_sem_progresso >= 2:
            break

    return None


def obter_botao_relatorio_por_vencimento(card, vencimento):
    if card is None:
        return None

    container = card
    for _ in range(8):
        vencimentos_no_container = set()
        titulos = container.locator("span.input.align-middle").all_inner_texts()
        for texto in titulos:
            vencimentos_no_container.update(
                re.findall(r"Vencimento da Guia:\s*(\d{2}/\d{2}/\d{4})", texto)
            )

        if vencimentos_no_container == {vencimento}:
            botao = container.get_by_role(
                "button", name="Imprimir relatório em PDF", exact=True
            ).first
            if botao.count() > 0:
                return botao

        container = container.locator("xpath=..")

    return None


def abrir_selecionar_procurador(page):
    """Volta para a home (onde 'Trocar Perfil' fica disponivel), abre o modal
    e seleciona a opcao 'Procurador'. Deixa pronto pro CNPJ ser digitado."""
    try:
        page.goto(
            "https://fgtsdigital.sistema.gov.br/portal/servicos",
            wait_until="domcontentloaded",
            timeout=15000,
        )
    except Exception:
        pass  # segue mesmo se a navegacao "travar" - a pagina ja deve ter mudado
    page.wait_for_timeout(1500)
    page.get_by_role("button", name="Trocar Perfil").click()
    page.wait_for_timeout(500)
    page.locator("input[role='combobox']:visible").first.click()
    page.get_by_text("Procurador", exact=True).click()
    page.wait_for_timeout(300)


def tentar_selecionar_cnpj(page, cnpj):
    """Preenche o CNPJ no modal ja aberto e clica em Selecionar.
    Retorna True se o modal fechou (deu certo).
    Retorna False se o modal continuar aberto (ex: sem procuracao para o CNPJ) -
    nesse caso o campo fica pronto pra tentar o proximo CNPJ direto, sem
    precisar reabrir 'Trocar Perfil'."""
    campo_cnpj = page.get_by_placeholder("Informe CNPJ ou CPF")
    campo_cnpj.fill("")
    campo_cnpj.fill(cnpj)
    page.get_by_role("button", name="Selecionar").click()
    page.wait_for_timeout(1500)

    # Se o botao "Selecionar" ainda estiver visivel, o modal nao fechou -
    # sinal de erro (ex: CNPJ sem procuracao configurada)
    modal_ainda_aberto = page.get_by_role("button", name="Selecionar").is_visible()
    return not modal_ainda_aberto


def emitir_guia_e_relatorio(page, nome_empresa, stop_event=None):
    page.get_by_text("Gestão de Guias", exact=True).click()
    page.wait_for_timeout(1000)
    page.get_by_text("Emissão de Guia Rápida", exact=True).click()
    page.wait_for_timeout(1500)

    # 1. Clica para abrir a lista de competências
    page.locator("ng-select").first.click()
    page.wait_for_timeout(500)

    # 2. Localiza a competência desejada
    opcao_competencia = page.locator("div.ng-option").filter(has_text=COMPETENCIA).first

    # CHECAGEM 1: A competência existe no menu suspenso?
    if not opcao_competencia.is_visible(timeout=3000):
        registrar(f"⚠️ AVISO: A competência {COMPETENCIA} não existe para {nome_empresa}. Pulando...")
        page.keyboard.press("Escape")
        return "Ignorada", f"Competência {COMPETENCIA} não disponível."

    opcao_competencia.click(force=True)
    page.wait_for_timeout(1000)

    # DESMARCAR RESCISÓRIO
    desmarcar_rescisorio(page, nome_empresa)

    page.get_by_role("button", name="Pesquisar").click()
    page.wait_for_timeout(2000)

    # CHECAGEM 2: apareceu o alerta "Não há débitos de interesse"?
    alerta_sem_debito = page.locator("#alert-content .title").filter(has_text="Não há débitos de interesse")
    if alerta_sem_debito.is_visible(timeout=2000):
        registrar(f"ℹ️ SEM DÉBITOS DE INTERESSE: {nome_empresa} não possui guia na competência {COMPETENCIA}. Pulando...")
        return "Ignorada", f"Sem débitos de interesse na competência {COMPETENCIA}."

    # LISTAR VENCIMENTOS DISPONÍVEIS
    registrar(f"  📋 Buscando vencimentos disponíveis...")
    vencimento_alvo = (
        None if BAIXAR_TODOS_VENCIMENTOS else VENCIMENTO_DESEJADO
    )
    vencimentos_disponiveis = listar_vencimentos_disponiveis(
        page, vencimento_alvo=vencimento_alvo
    )
    if not vencimentos_disponiveis:
        registrar(f"ℹ️ Nenhuma guia encontrada após pesquisa para {nome_empresa}. Pulando...")
        return "Ignorada", "Nenhuma guia encontrada após a pesquisa."

    vencimentos_para_processar = filtrar_vencimento(vencimentos_disponiveis, VENCIMENTO_DESEJADO)
    if not vencimentos_para_processar:
        return "Ignorada", (
            f"Vencimento {VENCIMENTO_DESEJADO} não disponível; nenhuma guia foi baixada."
        )
    registrar(f"  → Processando {len(vencimentos_para_processar)} vencimento(s): {', '.join(vencimentos_para_processar)}")

    total_guias_processadas = 0
    problemas = []

    # Processar cada vencimento específico encontrado
    for idx, vencimento_data in enumerate(vencimentos_para_processar):
        if stop_event and stop_event.is_set():
            break
        try:
            # Localizar o card específico DESTE vencimento
            card = obter_card_guia_por_vencimento(page, vencimento_data)
            if card is None:
                registrar(f"  ⚠️ Card não encontrado para vencimento {vencimento_data}. Pulando...")
                problemas.append(f"Card não encontrado para {vencimento_data}.")
                continue

            data_vencimento = vencimento_data.replace("/", "-")
            registrar(f"  → Processando guia #{idx + 1} com vencimento: {vencimento_data}")

            # Emissão da guia com tratamento do modal de confirmação, se houver
            btn_emitir_local = card.get_by_role("button", name="Emitir guia").first
            if btn_emitir_local.count() == 0:
                registrar(f"  ⚠️ Botão 'Emitir guia' não encontrado no card de {vencimento_data}. Pulando...")
                problemas.append(f"Botão de emissão não encontrado para {vencimento_data}.")
                continue

            with page.expect_download(timeout=10000) as download_info:
                btn_emitir_local.click()
                page.wait_for_timeout(1000)
                btn_confirmar = page.get_by_role("button", name="Confirmar")
                if btn_confirmar.count() > 0:
                    registrar(f"    → Modal de confirmação detectado, clicando em Confirmar...")
                    btn_confirmar.click()
                    page.wait_for_timeout(1000)

            nome_arquivo_guia = f"{nome_empresa} - Guia FGTS - {data_vencimento}.pdf"
            download_info.value.save_as(f"{PASTA_DOWNLOAD}\\{nome_arquivo_guia}")
            registrar(f"    ✓ Guia baixada: {nome_arquivo_guia}")

            page.wait_for_timeout(2000)

            # Baixar relatório somente no container do vencimento processado.
            try:
                btn_relatorio_local = obter_botao_relatorio_por_vencimento(
                    card, vencimento_data
                )
                if btn_relatorio_local is None:
                    raise RuntimeError(
                        f"Botão de relatório não encontrado no container do vencimento {vencimento_data}."
                    )

                with page.expect_download(timeout=15000) as download_info2:
                    btn_relatorio_local.click(timeout=5000)

                nome_arquivo_relatorio = f"{nome_empresa} - Relatorio FGTS - {data_vencimento}.pdf"
                download_info2.value.save_as(f"{PASTA_DOWNLOAD}\\{nome_arquivo_relatorio}")
                registrar(f"    ✓ Relatório baixado: {nome_arquivo_relatorio}")
            except Exception as erro:
                registrar(f"    ⚠️ AVISO ao baixar relatório para {vencimento_data}: {str(erro)}")
                problemas.append(f"Falha no relatório de {vencimento_data}: {erro}")

            page.wait_for_timeout(1500)
            total_guias_processadas += 1

        except Exception as erro:
            registrar(f"  ❌ ERRO ao processar guia com vencimento {vencimento_data}: {str(erro)}")
            problemas.append(f"Falha na guia de {vencimento_data}: {erro}")
            continue

    if stop_event and stop_event.is_set():
        motivo = "Interrupção solicitada; processamento encerrado entre vencimentos."
        if problemas:
            motivo += " " + " ".join(problemas)
        return "Interrompida", motivo

    if total_guias_processadas > 0:
        if problemas:
            registrar(
                f"Parcial - {nome_empresa}: {total_guias_processadas} guia(s) processada(s), "
                f"com {len(problemas)} problema(s)."
            )
            return "Parcial", " ".join(problemas)
        registrar(f"OK - {nome_empresa}: {total_guias_processadas} guia(s) e relatório(s) concluído(s).")
        return "OK", f"{total_guias_processadas} guia(s) processada(s)."
    else:
        registrar(f"⚠️ AVISO: Nenhuma guia foi processada para {nome_empresa}.")
        return "Falha", " ".join(problemas) or "Nenhuma guia foi processada."

# ---------------------------------------------------------------------------
# EXECUÇÃO PRINCIPAL
# ---------------------------------------------------------------------------

def main(
    empresas=None,
    competencia=None,
    pasta_download=None,
    vencimento=None,
    baixar_todos=None,
    wait_for_start=None,
    on_connected=None,
    log_callback=None,
    result_callback=None,
    stop_event=None,
):
    global CNPJS_EMPRESAS, COMPETENCIA, PASTA_DOWNLOAD, LOG_PATH
    global VENCIMENTO_DESEJADO, BAIXAR_TODOS_VENCIMENTOS, LOG_CALLBACK

    configuracao = carregar_configuracao()
    CNPJS_EMPRESAS = carregar_empresas() if empresas is None else empresas
    COMPETENCIA = competencia or configuracao["competencia"]
    PASTA_DOWNLOAD = pasta_download or configuracao["pasta_download"]
    VENCIMENTO_DESEJADO = (
        vencimento if vencimento is not None else configuracao["vencimento_desejado"]
    )
    BAIXAR_TODOS_VENCIMENTOS = (
        baixar_todos
        if baixar_todos is not None
        else configuracao["baixar_todos_vencimentos"]
    )
    LOG_PATH = str(Path(PASTA_DOWNLOAD) / "log_execucao.txt")
    LOG_CALLBACK = log_callback
    Path(PASTA_DOWNLOAD).mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        print("Conectando ao Chrome aberto na porta 9222...")
        try:
            # Conecta ao navegador que você abriu manualmente pelo CMD
           browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        except Exception as e:
            raise RuntimeError(
                "Não foi possível conectar ao Chrome. Abra o Chrome com "
                "--remote-debugging-port=9222 e tente novamente."
            ) from e

        # Pega o contexto e a aba que já está aberta com o FGTS
        if not browser.contexts or not browser.contexts[0].pages:
            raise RuntimeError(
                "O Chrome conectado não tem nenhuma aba aberta. Abra o FGTS Digital e tente novamente."
            )
        context = browser.contexts[0]
        page = context.pages[0]

        registrar("\n" + "=" * 70)
        registrar("Conectado com sucesso ao seu Chrome!")
        registrar("Certifique-se de que você JÁ FEZ O LOGIN na aba do FGTS Digital.")
        registrar("=" * 70)
        if wait_for_start is None:
            input("\n>>> Aperte ENTER aqui no terminal para começar a automação: ")
        else:
            if on_connected:
                on_connected()
            while not wait_for_start.wait(0.1):
                if stop_event and stop_event.is_set():
                    break

        if stop_event and stop_event.is_set():
            registrar("Interrupção solicitada antes do início do processamento.")
            browser.close()
            return

        registrar(f"\n--- Iniciando execução: {len(CNPJS_EMPRESAS)} empresas ---")

        # Abre o modal e seleciona "Procurador" uma vez, antes do loop
        abrir_selecionar_procurador(page)

        for cnpj, nome_empresa in CNPJS_EMPRESAS.items():
            if stop_event and stop_event.is_set():
                break
            registrar(f"\nProcessando: {nome_empresa} ({cnpj})...")
            try:
                sucesso = tentar_selecionar_cnpj(page, cnpj)

                if not sucesso:
                    # Modal continua aberto (provavelmente sem procuração para
                    # esse CNPJ) - so segue pro proximo CNPJ direto, sem reabrir
                    registrar(f"⚠️ SEM PROCURAÇÃO (ou erro ao selecionar): {nome_empresa} ({cnpj}). Pulando...")
                    if result_callback:
                        result_callback({
                            "status": "Falha",
                            "cnpj": cnpj,
                            "empresa": nome_empresa,
                            "motivo": "Sem procuração ou não foi possível selecionar o CNPJ.",
                        })
                    continue

                # Selecionou com sucesso -> emite guia e relatorio
                status, motivo = emitir_guia_e_relatorio(
                    page, nome_empresa, stop_event=stop_event
                )
                registrar(f"{status} - {nome_empresa}: {motivo}")

                # Reabre o modal pra proxima empresa
                if not (stop_event and stop_event.is_set()):
                    abrir_selecionar_procurador(page)

                if result_callback:
                    result_callback({
                        "status": status,
                        "cnpj": cnpj,
                        "empresa": nome_empresa,
                        "motivo": motivo,
                    })

            except Exception as e:
                registrar(f"ERRO inesperado ao processar {nome_empresa} ({cnpj}): {e}")
                if result_callback:
                    result_callback({
                        "status": "Falha",
                        "cnpj": cnpj,
                        "empresa": nome_empresa,
                        "motivo": str(e),
                    })
                registrar("Tentando se recuperar e continuar com a próxima empresa...")
                if stop_event and stop_event.is_set():
                    break
                try:
                    # Se algo travou no meio do fluxo, tenta reabrir o modal do
                    # zero pra nao perder o resto da lista
                    abrir_selecionar_procurador(page)
                except Exception as e2:
                    registrar(f"Falha ao tentar se recuperar: {e2}. Pulando mesmo assim...")
                continue

        if stop_event and stop_event.is_set():
            registrar("\n--- Execução interrompida pelo usuário. ---")
        else:
            registrar("\n--- Execução concluída! Verifique a pasta de downloads e o log. ---")
        browser.close()


if __name__ == "__main__":
    main()