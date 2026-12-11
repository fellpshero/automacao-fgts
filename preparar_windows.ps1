Add-Type -AssemblyName PresentationFramework
Add-Type -AssemblyName PresentationCore
Add-Type -AssemblyName WindowsBase

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

[xml]$XAML = @"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Instalador - Automação FGTS"
        Width="520" Height="270"
        WindowStartupLocation="CenterScreen"
        ResizeMode="NoResize"
        Background="#F8FAFC"
        FontFamily="Segoe UI">
    <Grid Margin="22">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <StackPanel Grid.Row="0" Margin="0,0,0,14">
            <TextBlock Text="Automação FGTS" FontSize="20" FontWeight="Bold" Foreground="#0F172A"/>
            <TextBlock Text="Preparando o ambiente do Windows para execução" FontSize="12" Foreground="#64748B" Margin="0,2,0,0"/>
        </StackPanel>

        <TextBlock x:Name="TxtEtapa" Grid.Row="1" Text="Iniciando preparação..." FontSize="13" FontWeight="SemiBold" Foreground="#1E293B" Margin="0,0,0,8"/>

        <ProgressBar x:Name="BarraProgresso" Grid.Row="2" Height="14" Minimum="0" Maximum="100" Value="0" Foreground="#2563EB" Background="#E2E8F0" BorderThickness="0"/>

        <DockPanel Grid.Row="3" Margin="0,8,0,0">
            <TextBlock x:Name="TxtPercentual" Text="0%" FontSize="11" Foreground="#64748B" DockPanel.Dock="Right"/>
            <Button x:Name="BtnDetalhes" Content="Ver detalhes ▾" FontSize="11" Foreground="#2563EB" Background="Transparent" BorderThickness="0" Cursor="Hand" HorizontalAlignment="Left" Padding="0"/>
        </DockPanel>

        <TextBox x:Name="TxtLog" Grid.Row="4" Visibility="Collapsed" Margin="0,10,0,0"
                 IsReadOnly="True" VerticalScrollBarVisibility="Auto" HorizontalScrollBarVisibility="Auto"
                 FontFamily="Consolas" FontSize="11" Background="#0F172A" Foreground="#E2E8F0" Padding="8" TextWrapping="NoWrap"/>

        <StackPanel Grid.Row="5" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,16,0,0">
            <Button x:Name="BtnFechar" Content="Cancelar" Width="95" Height="32" Margin="0,0,8,0"
                    Background="#E2E8F0" Foreground="#1E293B" BorderThickness="0" FontWeight="SemiBold" Cursor="Hand"/>
            <Button x:Name="BtnAbrir" Content="Abrir Automação FGTS" Width="165" Height="32" IsEnabled="False"
                    Background="#2563EB" Foreground="White" BorderThickness="0" FontWeight="SemiBold" Cursor="Hand"/>
        </StackPanel>
    </Grid>
</Window>
"@

$Reader = New-Object System.Xml.XmlNodeReader $XAML
$Window = [Windows.Markup.XamlReader]::Load($Reader)

$TxtEtapa = $Window.FindName("TxtEtapa")
$BarraProgresso = $Window.FindName("BarraProgresso")
$TxtPercentual = $Window.FindName("TxtPercentual")
$BtnDetalhes = $Window.FindName("BtnDetalhes")
$TxtLog = $Window.FindName("TxtLog")
$BtnFechar = $Window.FindName("BtnFechar")
$BtnAbrir = $Window.FindName("BtnAbrir")

$DetalhesVisiveis = $false
$BtnDetalhes.Add_Click({
    $script:DetalhesVisiveis = -not $script:DetalhesVisiveis
    if ($script:DetalhesVisiveis) {
        $TxtLog.Visibility = "Visible"
        $Window.Height = 420
        $BtnDetalhes.Content = "Ocultar detalhes ▴"
    } else {
        $TxtLog.Visibility = "Collapsed"
        $Window.Height = 270
        $BtnDetalhes.Content = "Ver detalhes ▾"
    }
})

$BtnFechar.Add_Click({
    $Window.Close()
})

$BtnAbrir.Add_Click({
    $BatPath = Join-Path $ScriptDir "abrir_automacao_fgts.bat"
    if (Test-Path $BatPath) {
        Start-Process -FilePath $BatPath -WorkingDirectory $ScriptDir
    }
    $Window.Close()
})

$Sync = [hashtable]::Synchronized(@{
    Window = $Window
    TxtEtapa = $TxtEtapa
    BarraProgresso = $BarraProgresso
    TxtPercentual = $TxtPercentual
    TxtLog = $TxtLog
    BtnFechar = $BtnFechar
    BtnAbrir = $BtnAbrir
    ScriptDir = $ScriptDir
})

$Runspace = [runspacefactory]::CreateRunspace()
$Runspace.ApartmentState = "STA"
$Runspace.ThreadOptions = "ReuseThread"
$Runspace.Open()
$Runspace.SessionStateProxy.SetVariable("Sync", $Sync)

$PowerShell = [powershell]::Create()
$PowerShell.Runspace = $Runspace

[void]$PowerShell.AddScript({
    function Atualizar-UI {
        param([string]$Etapa, [int]$Progresso, [string]$LogLinha = "")
        $Sync.Window.Dispatcher.Invoke([action]{
            if ($Etapa) { $Sync.TxtEtapa.Text = $Etapa }
            if ($Progresso -ge 0) {
                $Sync.BarraProgresso.Value = $Progresso
                $Sync.TxtPercentual.Text = "$Progresso%"
            }
            if ($LogLinha) {
                $Sync.TxtLog.AppendText("$LogLinha`r`n")
                $Sync.TxtLog.ScrollToEnd()
            }
        })
    }

    function Falhar-Instalacao {
        param([string]$Mensagem)
        $Sync.Window.Dispatcher.Invoke([action]{
            $Sync.TxtEtapa.Text = "Erro: $Mensagem"
            $Sync.TxtEtapa.Foreground = [System.Windows.Media.Brushes]::Crimson
            $Sync.BarraProgresso.Foreground = [System.Windows.Media.Brushes]::Crimson
            $Sync.BtnFechar.Content = "Fechar"
            $Sync.TxtLog.AppendText("[ERRO] $Mensagem`r`n")
            $Sync.TxtLog.ScrollToEnd()
        })
    }

    function Atualizar-Path {
        $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        $env:Path = "$machinePath;$userPath"
    }

    try {
        Atualizar-UI -Etapa "Verificando Python 3.10+..." -Progresso 10 -LogLinha "Verificando Python Launcher (py)..."
        $temPy = $null -ne (Get-Command py -ErrorAction SilentlyContinue)
        $versaoOk = $false

        if ($temPy) {
            & py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 10))" 2>$null
            if ($LASTEXITCODE -eq 0) { $versaoOk = $true }
        }

        if (-not $versaoOk) {
            Atualizar-UI -Etapa "Instalando Python 3.12 via winget (aguarde)..." -Progresso 20 -LogLinha "Python 3.10+ não encontrado. Iniciando instalação via winget..."
            $winget = Get-Command winget -ErrorAction SilentlyContinue
            if (-not $winget) {
                Falhar-Instalacao "winget não encontrado. Instale o Python 3.10+ manualmente em python.org."
                return
            }

            $procWinget = Start-Process -FilePath "winget" -ArgumentList "install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements" -NoNewWindow -Wait -PassThru
            if ($procWinget.ExitCode -ne 0) {
                Falhar-Instalacao "Falha ao instalar Python via winget (código $($procWinget.ExitCode))."
                return
            }

            Atualizar-Path
            Atualizar-UI -Etapa "Python instalado com sucesso." -Progresso 35 -LogLinha "Python 3.12 instalado e PATH atualizado."
        } else {
            Atualizar-UI -Etapa "Python encontrado." -Progresso 35 -LogLinha "Python 3.10+ já instalado."
        }

        Atualizar-UI -Etapa "Verificando Tkinter e pip..." -Progresso 45 -LogLinha "Verificando módulos tkinter e pip..."
        & py -3 -c "import tkinter" 2>$null
        if ($LASTEXITCODE -ne 0) {
            Falhar-Instalacao "Tkinter não está disponível. Reinstale o Python marcando Tcl/Tk."
            return
        }

        & py -3 -m pip --version 2>$null
        if ($LASTEXITCODE -ne 0) {
            Falhar-Instalacao "pip não encontrado no Python 3."
            return
        }

        Atualizar-UI -Etapa "Criando pasta de downloads..." -Progresso 55 -LogLinha "Verificando pasta Downloads\GuiasFGTS..."
        $pastaGuias = Join-Path $env:USERPROFILE "Downloads\GuiasFGTS"
        if (-not (Test-Path $pastaGuias)) {
            New-Item -ItemType Directory -Path $pastaGuias -Force | Out-Null
            Atualizar-UI -Etapa "" -Progresso 55 -LogLinha "Pasta criada: $pastaGuias"
        }

        Atualizar-UI -Etapa "Instalando dependências (Playwright e Requests)..." -Progresso 65 -LogLinha "Executando: py -3 -m pip install -r requirements.txt"
        $reqPath = Join-Path $Sync.ScriptDir "requirements.txt"
        $pipSaida = & py -3 -m pip install -r $reqPath 2>&1
        foreach ($linha in $pipSaida) {
            Atualizar-UI -Etapa "" -Progresso 80 -LogLinha "$linha"
        }
        if ($LASTEXITCODE -ne 0) {
            Falhar-Instalacao "Erro ao instalar dependências via pip."
            return
        }

        Atualizar-UI -Etapa "Criando atalho na Área de Trabalho..." -Progresso 92 -LogLinha "Criando atalho Automação FGTS.lnk..."
        $desktop = [Environment]::GetFolderPath("Desktop")
        $atalhoPath = Join-Path $desktop "Automação FGTS.lnk"
        $wsh = New-Object -ComObject WScript.Shell
        $atalho = $wsh.CreateShortcut($atalhoPath)
        $atalho.TargetPath = Join-Path $Sync.ScriptDir "abrir_automacao_fgts.bat"
        $atalho.WorkingDirectory = $Sync.ScriptDir
        $atalho.Description = "Abrir Automação FGTS"
        $atalho.Save()

        $Sync.Window.Dispatcher.Invoke([action]{
            $Sync.TxtEtapa.Text = "Preparação concluída com sucesso!"
            $Sync.TxtEtapa.Foreground = [System.Windows.Media.Brushes]::ForestGreen
            $Sync.BarraProgresso.Value = 100
            $Sync.BarraProgresso.Foreground = [System.Windows.Media.Brushes]::ForestGreen
            $Sync.TxtPercentual.Text = "100%"
            $Sync.BtnFechar.Content = "Fechar"
            $Sync.BtnAbrir.IsEnabled = $true
            $Sync.TxtLog.AppendText("Instalação finalizada com sucesso.`r`n")
            $Sync.TxtLog.ScrollToEnd()
        })
    } catch {
        Falhar-Instalacao $_.Exception.Message
    }
})

$Handle = $PowerShell.BeginInvoke()
$Window.ShowDialog() | Out-Null

$PowerShell.Dispose()
$Runspace.Close()
