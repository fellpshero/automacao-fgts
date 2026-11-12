# Automacao FGTS

Aplicativo Windows com interface Tkinter e automacao via Playwright para o FGTS Digital.

## Requisitos

- Windows 10 ou 11
- Python 3.10 ou mais recente, instalado com o Python Launcher e Tcl/Tk
- Google Chrome

## Preparar e abrir

1. Baixe ou clone este repositorio no computador.
2. Execute `preparar_windows.bat` uma vez. Ele cria o ambiente virtual local `.venv` e instala as dependencias de `requirements.txt`.
3. Execute `abrir_automacao_fgts.bat` para abrir o aplicativo. Esse arquivo tambem pode ser usado como atalho clicavel dentro da pasta.

O Playwright se conecta ao Chrome aberto pelo aplicativo; nao e necessario instalar outro navegador para o Playwright.

## Dados locais

`empresas.json` e `configuracao.json` contem dados especificos de cada computador e estao no `.gitignore`. Cadastre novamente as empresas no outro computador; nao envie dados de empresas ao GitHub.

O `.gitignore` nao deixa de acompanhar arquivos que ja eram rastreados pelo Git. Se `empresas.json` ja estiver no repositorio, antes de cadastrar dados reais execute `git rm --cached empresas.json` e envie essa remocao ao GitHub. O arquivo local sera preservado.
