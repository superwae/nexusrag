# LynxAI Deployment Script for Windows Server 2022
# Run this script as Administrator

param(
    [switch]$Setup,
    [switch]$Start,
    [switch]$Stop,
    [switch]$Restart,
    [switch]$Status,
    [switch]$Logs,
    [switch]$Backup,
    [switch]$Update,
    [switch]$Clean,
    [string]$Service = "all"
)

# Configuration
$ProjectPath = "C:\LynxAI"
$ComposeFile = "docker-compose.production.yml"
$VolumePath = "C:\LynxAI\volumes"
$BackupPath = "C:\LynxAI\backups"

# Colors
function Write-Success { Write-Host $args -ForegroundColor Green }
function Write-Info { Write-Host $args -ForegroundColor Cyan }
function Write-Warning { Write-Host $args -ForegroundColor Yellow }
function Write-Error { Write-Host $args -ForegroundColor Red }

# Check if running as Administrator
function Test-Administrator {
    $currentUser = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($currentUser)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not (Test-Administrator)) {
    Write-Error "This script must be run as Administrator!"
    Write-Info "Right-click PowerShell and select 'Run as Administrator'"
    exit 1
}

# Setup function
function Invoke-Setup {
    Write-Info "=== LynxAI Setup for Windows Server 2022 ==="

    # Create project directory
    Write-Info "Creating project directory..."
    if (-not (Test-Path $ProjectPath)) {
        New-Item -Path $ProjectPath -ItemType Directory -Force | Out-Null
        Write-Success "Created $ProjectPath"
    } else {
        Write-Info "$ProjectPath already exists"
    }

    # Create volume directories
    Write-Info "Creating volume directories..."
    $volumes = @(
        "$VolumePath\postgres_data",
        "$VolumePath\qdrant_data",
        "$VolumePath\backend_data",
        "$VolumePath\backend_logs"
    )

    foreach ($volume in $volumes) {
        if (-not (Test-Path $volume)) {
            New-Item -Path $volume -ItemType Directory -Force | Out-Null
            Write-Success "Created $volume"
        } else {
            Write-Info "$volume already exists"
        }
    }

    # Set permissions
    Write-Info "Setting permissions..."
    icacls $VolumePath /grant Everyone:(OI)(CI)F /T | Out-Null
    Write-Success "Permissions set successfully"

    # Create backup directory
    if (-not (Test-Path $BackupPath)) {
        New-Item -Path $BackupPath -ItemType Directory -Force | Out-Null
        Write-Success "Created backup directory"
    }

    # Check for .env file
    if (-not (Test-Path "$ProjectPath\.env")) {
        Write-Warning ".env file not found!"
        if (Test-Path "$ProjectPath\.env.example") {
            Copy-Item "$ProjectPath\.env.example" "$ProjectPath\.env"
            Write-Success "Copied .env.example to .env"
            Write-Warning "IMPORTANT: Edit .env file and add your API keys and configurations!"
            notepad "$ProjectPath\.env"
        } else {
            Write-Error ".env.example not found. Please create .env file manually."
        }
    } else {
        Write-Success ".env file found"
    }

    # Configure Windows Firewall
    Write-Info "Configuring Windows Firewall..."
    $ports = @(
        @{Name="LynxAI-HTTP"; Port=80; Description="Frontend HTTP"},
        @{Name="LynxAI-HTTPS"; Port=443; Description="Frontend HTTPS"},
        @{Name="LynxAI-API"; Port=5000; Description="Backend API"},
        @{Name="LynxAI-PostgreSQL"; Port=5432; Description="PostgreSQL Database"},
        @{Name="LynxAI-Qdrant-REST"; Port=6333; Description="Qdrant REST API"},
        @{Name="LynxAI-Qdrant-gRPC"; Port=6334; Description="Qdrant gRPC API"}
    )

    foreach ($portRule in $ports) {
        $existing = Get-NetFirewallRule -DisplayName $portRule.Name -ErrorAction SilentlyContinue
        if (-not $existing) {
            New-NetFirewallRule -DisplayName $portRule.Name `
                -Direction Inbound `
                -Protocol TCP `
                -LocalPort $portRule.Port `
                -Action Allow `
                -Description $portRule.Description | Out-Null
            Write-Success "Firewall rule created: $($portRule.Description) (Port $($portRule.Port))"
        } else {
            Write-Info "Firewall rule already exists: $($portRule.Name)"
        }
    }

    Write-Success "`n=== Setup Complete! ==="
    Write-Info "Next steps:"
    Write-Info "1. Edit .env file with your configurations"
    Write-Info "2. Run: .\deploy-windows.ps1 -Start"
}

# Start function
function Start-LynxAI {
    Write-Info "=== Starting LynxAI Services ==="
    Set-Location $ProjectPath

    if (-not (Test-Path ".env")) {
        Write-Error ".env file not found! Run setup first: .\deploy-windows.ps1 -Setup"
        exit 1
    }

    if ($Service -eq "all") {
        Write-Info "Building and starting all services..."
        docker-compose -f $ComposeFile up -d --build
    } else {
        Write-Info "Starting service: $Service"
        docker-compose -f $ComposeFile up -d $Service
    }

    if ($LASTEXITCODE -eq 0) {
        Write-Success "Services started successfully!"
        Start-Sleep -Seconds 5
        Get-Status
    } else {
        Write-Error "Failed to start services. Check logs with: .\deploy-windows.ps1 -Logs"
    }
}

# Stop function
function Stop-LynxAI {
    Write-Info "=== Stopping LynxAI Services ==="
    Set-Location $ProjectPath

    if ($Service -eq "all") {
        Write-Info "Stopping all services..."
        docker-compose -f $ComposeFile down
    } else {
        Write-Info "Stopping service: $Service"
        docker-compose -f $ComposeFile stop $Service
    }

    Write-Success "Services stopped successfully!"
}

# Restart function
function Restart-LynxAI {
    Write-Info "=== Restarting LynxAI Services ==="
    Set-Location $ProjectPath

    if ($Service -eq "all") {
        Write-Info "Restarting all services..."
        docker-compose -f $ComposeFile restart
    } else {
        Write-Info "Restarting service: $Service"
        docker-compose -f $ComposeFile restart $Service
    }

    Write-Success "Services restarted successfully!"
}

# Status function
function Get-Status {
    Write-Info "=== LynxAI Services Status ==="
    Set-Location $ProjectPath

    docker-compose -f $ComposeFile ps

    Write-Info "`nHealth Checks:"

    # Backend health
    try {
        $backendHealth = Invoke-WebRequest -Uri "http://localhost:5000/health" -UseBasicParsing -TimeoutSec 5
        Write-Success "Backend API: Healthy (Status: $($backendHealth.StatusCode))"
    } catch {
        Write-Error "Backend API: Unhealthy or not responding"
    }

    # Frontend health
    try {
        $frontendHealth = Invoke-WebRequest -Uri "http://localhost:80" -UseBasicParsing -TimeoutSec 5
        Write-Success "Frontend: Healthy (Status: $($frontendHealth.StatusCode))"
    } catch {
        Write-Error "Frontend: Unhealthy or not responding"
    }

    # Qdrant health
    try {
        $qdrantHealth = Invoke-WebRequest -Uri "http://localhost:6333/" -UseBasicParsing -TimeoutSec 5
        Write-Success "Qdrant: Healthy (Status: $($qdrantHealth.StatusCode))"
    } catch {
        Write-Error "Qdrant: Unhealthy or not responding"
    }

    # Disk usage
    Write-Info "`nVolume Disk Usage:"
    $volumes = Get-ChildItem $VolumePath -Directory
    foreach ($vol in $volumes) {
        $size = (Get-ChildItem $vol.FullName -Recurse -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum / 1GB
        Write-Info "$($vol.Name): $([math]::Round($size, 2)) GB"
    }
}

# Logs function
function Show-Logs {
    Write-Info "=== LynxAI Logs ==="
    Set-Location $ProjectPath

    if ($Service -eq "all") {
        Write-Info "Showing logs for all services (Press Ctrl+C to exit)..."
        docker-compose -f $ComposeFile logs -f
    } else {
        Write-Info "Showing logs for service: $Service (Press Ctrl+C to exit)..."
        docker-compose -f $ComposeFile logs -f $Service
    }
}

# Backup function
function Invoke-Backup {
    Write-Info "=== Creating Backup ==="
    $timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
    $backupDir = "$BackupPath\$timestamp"

    Write-Info "Creating backup directory: $backupDir"
    New-Item -Path $backupDir -ItemType Directory -Force | Out-Null

    # Backup PostgreSQL database
    Write-Info "Backing up PostgreSQL database..."
    docker exec lynxai-postgres pg_dump -U postgres NexusRAG > "$backupDir\database.sql"
    if ($LASTEXITCODE -eq 0) {
        Write-Success "Database backup completed"
    } else {
        Write-Error "Database backup failed"
    }

    # Backup volumes
    Write-Info "Backing up Qdrant data..."
    Copy-Item -Path "$VolumePath\qdrant_data" -Destination "$backupDir\qdrant_data" -Recurse -ErrorAction SilentlyContinue

    Write-Info "Backing up backend data..."
    Copy-Item -Path "$VolumePath\backend_data" -Destination "$backupDir\backend_data" -Recurse -ErrorAction SilentlyContinue

    # Backup .env file
    Write-Info "Backing up configuration..."
    Copy-Item -Path "$ProjectPath\.env" -Destination "$backupDir\.env" -ErrorAction SilentlyContinue

    # Compress backup
    Write-Info "Compressing backup..."
    Compress-Archive -Path "$backupDir\*" -DestinationPath "$backupDir.zip" -Force
    Remove-Item -Path $backupDir -Recurse -Force

    $backupSize = (Get-Item "$backupDir.zip").Length / 1MB
    Write-Success "Backup completed: $backupDir.zip ($([math]::Round($backupSize, 2)) MB)"
}

# Update function
function Update-LynxAI {
    Write-Info "=== Updating LynxAI ==="
    Set-Location $ProjectPath

    # Pull latest code (if Git repo)
    if (Test-Path ".git") {
        Write-Info "Pulling latest code from Git..."
        git pull
    } else {
        Write-Warning "Not a Git repository. Please update files manually."
    }

    # Rebuild images
    Write-Info "Rebuilding Docker images..."
    docker-compose -f $ComposeFile build --no-cache

    # Restart services
    Write-Info "Restarting services with new images..."
    docker-compose -f $ComposeFile up -d --force-recreate

    Write-Success "Update completed!"
}

# Clean function
function Invoke-Clean {
    Write-Warning "=== Cleaning Docker Resources ==="
    Write-Warning "This will remove unused Docker images, containers, and networks."
    Write-Warning "Your data volumes will NOT be affected."

    $confirmation = Read-Host "Continue? (yes/no)"
    if ($confirmation -ne "yes") {
        Write-Info "Cleanup cancelled."
        return
    }

    Write-Info "Removing unused Docker resources..."
    docker system prune -a --volumes -f

    Write-Info "Docker disk usage:"
    docker system df

    Write-Success "Cleanup completed!"
}

# Main script logic
if ($Setup) {
    Invoke-Setup
} elseif ($Start) {
    Start-LynxAI
} elseif ($Stop) {
    Stop-LynxAI
} elseif ($Restart) {
    Restart-LynxAI
} elseif ($Status) {
    Get-Status
} elseif ($Logs) {
    Show-Logs
} elseif ($Backup) {
    Invoke-Backup
} elseif ($Update) {
    Update-LynxAI
} elseif ($Clean) {
    Invoke-Clean
} else {
    Write-Info "LynxAI Deployment Script for Windows Server 2022"
    Write-Info ""
    Write-Info "Usage:"
    Write-Info "  .\deploy-windows.ps1 -Setup              Setup initial environment"
    Write-Info "  .\deploy-windows.ps1 -Start              Start all services"
    Write-Info "  .\deploy-windows.ps1 -Stop               Stop all services"
    Write-Info "  .\deploy-windows.ps1 -Restart            Restart all services"
    Write-Info "  .\deploy-windows.ps1 -Status             Show service status"
    Write-Info "  .\deploy-windows.ps1 -Logs               Show logs (all services)"
    Write-Info "  .\deploy-windows.ps1 -Backup             Create backup"
    Write-Info "  .\deploy-windows.ps1 -Update             Update and rebuild"
    Write-Info "  .\deploy-windows.ps1 -Clean              Clean unused Docker resources"
    Write-Info ""
    Write-Info "Examples:"
    Write-Info "  .\deploy-windows.ps1 -Start -Service backend"
    Write-Info "  .\deploy-windows.ps1 -Logs -Service frontend"
    Write-Info "  .\deploy-windows.ps1 -Restart -Service postgres"
}
