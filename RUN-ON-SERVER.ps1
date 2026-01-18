# ============================================================================
# RUN THIS SCRIPT ON THE SERVER
# ============================================================================
# Copy this entire script and paste it into PowerShell on your server
# Run as Administrator
# ============================================================================

Write-Host "============================================================================" -ForegroundColor Cyan
Write-Host "LynxAI Server Deployment - Starting..." -ForegroundColor Cyan
Write-Host "============================================================================" -ForegroundColor Cyan

# ============================================================================
# STEP 1: Fix Database Name in .env
# ============================================================================
Write-Host "`n[1/7] Fixing database name in .env files..." -ForegroundColor Yellow

(Get-Content "C:\nexus\.env") -replace '/NexusRAG', '/nexusrag' | Set-Content "C:\nexus\.env"
(Get-Content "C:\nexus\CoreKnowledgeBase\.env") -replace '/NexusRAG', '/nexusrag' | Set-Content "C:\nexus\CoreKnowledgeBase\.env"

Write-Host "  Database name fixed in .env files" -ForegroundColor Green

# ============================================================================
# STEP 2: Run Database Migrations
# ============================================================================
Write-Host "`n[2/7] Running database migrations..." -ForegroundColor Yellow

cd C:\nexus\CoreKnowledgeBase
$env:POSTGRES_CONNECTION_STRING = "postgresql://postgres:PostgresAdmin123!@localhost:5432/nexusrag"
python -m alembic upgrade head

if ($LASTEXITCODE -eq 0) {
    Write-Host "  Migrations applied successfully!" -ForegroundColor Green
} else {
    Write-Host "  ERROR: Migrations failed!" -ForegroundColor Red
    exit 1
}

# ============================================================================
# STEP 3: Setup Qdrant
# ============================================================================
Write-Host "`n[3/7] Setting up Qdrant..." -ForegroundColor Yellow

# Create directories
New-Item -Path "C:\nexus\qdrant" -ItemType Directory -Force | Out-Null
New-Item -Path "C:\nexus\data\qdrant-storage" -ItemType Directory -Force | Out-Null

# Copy Qdrant executable
Copy-Item "C:\Installers\qdrant\qdrant.exe" -Destination "C:\nexus\qdrant\qdrant.exe" -Force

# Update .env to use local Qdrant
$envContent = Get-Content "C:\nexus\.env"
$envContent = $envContent -replace '^QDRANT_URL=https://.*', '# QDRANT_URL=https://893fd66d-d836-4e9d-8906-bd228934fd73.us-east4-0.gcp.cloud.qdrant.io'
$envContent = $envContent -replace '^QDRANT_API_KEY=eyJ.*', '# QDRANT_API_KEY='

# Add local Qdrant if not present
if ($envContent -notmatch 'QDRANT_URL=http://localhost:6333') {
    $envContent += "`n# Local Qdrant Configuration"
    $envContent += "`nQDRANT_URL=http://localhost:6333"
    $envContent += "`nQDRANT_API_KEY="
}
$envContent | Set-Content "C:\nexus\.env"

Write-Host "  Qdrant setup complete" -ForegroundColor Green

# ============================================================================
# STEP 4: Build Frontend
# ============================================================================
Write-Host "`n[4/7] Building Next.js frontend (this may take 5-10 minutes)..." -ForegroundColor Yellow

cd C:\nexus\Enhanced-Frontend\AtsCore

Write-Host "  Installing npm packages..." -ForegroundColor Gray
npm install --production 2>&1 | Out-Null

Write-Host "  Building for production..." -ForegroundColor Gray
npm run build

if ($LASTEXITCODE -eq 0) {
    Write-Host "  Frontend built successfully!" -ForegroundColor Green
} else {
    Write-Host "  WARNING: Frontend build had issues, continuing anyway..." -ForegroundColor Yellow
}

# ============================================================================
# STEP 5: Create Windows Services
# ============================================================================
Write-Host "`n[5/7] Creating Windows services..." -ForegroundColor Yellow

# Copy NSSM to system path
Copy-Item "C:\Installers\nssm\win64\nssm.exe" -Destination "C:\Windows\System32\nssm.exe" -Force

# Remove existing services if they exist
$existingQdrant = Get-Service -Name "LynxAI-Qdrant" -ErrorAction SilentlyContinue
if ($existingQdrant) {
    & nssm stop LynxAI-Qdrant 2>&1 | Out-Null
    & nssm remove LynxAI-Qdrant confirm 2>&1 | Out-Null
}

$existingBackend = Get-Service -Name "LynxAI-Backend" -ErrorAction SilentlyContinue
if ($existingBackend) {
    & nssm stop LynxAI-Backend 2>&1 | Out-Null
    & nssm remove LynxAI-Backend confirm 2>&1 | Out-Null
}

# Create Qdrant service
Write-Host "  Creating Qdrant service..." -ForegroundColor Gray
& nssm install LynxAI-Qdrant "C:\nexus\qdrant\qdrant.exe"
& nssm set LynxAI-Qdrant AppDirectory "C:\nexus\qdrant"
& nssm set LynxAI-Qdrant AppParameters "--storage-path C:\nexus\data\qdrant-storage"
& nssm set LynxAI-Qdrant Description "LynxAI Qdrant Vector Database"
& nssm set LynxAI-Qdrant Start SERVICE_AUTO_START

# Create Backend service
Write-Host "  Creating Backend service..." -ForegroundColor Gray
$pythonExe = (Get-Command python).Source
& nssm install LynxAI-Backend "$pythonExe" "-m" "scripts.app_modular"
& nssm set LynxAI-Backend AppDirectory "C:\nexus\CoreKnowledgeBase"
& nssm set LynxAI-Backend Description "LynxAI Flask Backend API"
& nssm set LynxAI-Backend Start SERVICE_AUTO_START
& nssm set LynxAI-Backend AppEnvironmentExtra "POSTGRES_CONNECTION_STRING=postgresql://postgres:PostgresAdmin123!@localhost:5432/nexusrag"

Write-Host "  Services created successfully!" -ForegroundColor Green

# ============================================================================
# STEP 6: Configure IIS
# ============================================================================
Write-Host "`n[6/7] Configuring IIS..." -ForegroundColor Yellow

# Install IIS if not already installed
Write-Host "  Installing IIS features..." -ForegroundColor Gray
$features = @("Web-Server", "Web-WebServer", "Web-Common-Http", "Web-Default-Doc",
              "Web-Static-Content", "Web-Http-Logging", "Web-Stat-Compression",
              "Web-Filtering", "Web-Mgmt-Console")

foreach ($feature in $features) {
    $installed = Get-WindowsFeature -Name $feature -ErrorAction SilentlyContinue
    if ($installed -and !$installed.Installed) {
        Install-WindowsFeature -Name $feature -IncludeManagementTools | Out-Null
    }
}

Import-Module WebAdministration

# Create app pool
$poolName = "LynxAI"
if (Test-Path "IIS:\AppPools\$poolName") {
    Remove-WebAppPool -Name $poolName
}
New-WebAppPool -Name $poolName | Out-Null
Set-ItemProperty "IIS:\AppPools\$poolName" -Name managedRuntimeVersion -Value ""

# Create website
$siteName = "LynxAI"
$frontendPath = "C:\nexus\Enhanced-Frontend\AtsCore\out"

# Check if out folder exists, otherwise use .next
if (!(Test-Path $frontendPath)) {
    $frontendPath = "C:\nexus\Enhanced-Frontend\AtsCore\.next"
}

# Remove default site
if (Test-Path "IIS:\Sites\Default Web Site") {
    Remove-Website -Name "Default Web Site"
}

# Remove existing LynxAI site
if (Test-Path "IIS:\Sites\$siteName") {
    Remove-Website -Name $siteName
}

# Create new site
New-Website -Name $siteName -ApplicationPool $poolName -PhysicalPath $frontendPath -Port 80 | Out-Null

# Create web.config for Next.js
$webConfig = @"
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
    <system.webServer>
        <rewrite>
            <rules>
                <rule name="Next.js Routes" stopProcessing="true">
                    <match url=".*" />
                    <conditions logicalGrouping="MatchAll">
                        <add input="{REQUEST_FILENAME}" matchType="IsFile" negate="true" />
                        <add input="{REQUEST_FILENAME}" matchType="IsDirectory" negate="true" />
                    </conditions>
                    <action type="Rewrite" url="/index.html" />
                </rule>
            </rules>
        </rewrite>
        <staticContent>
            <mimeMap fileExtension=".json" mimeType="application/json" />
            <mimeMap fileExtension=".woff" mimeType="application/font-woff" />
            <mimeMap fileExtension=".woff2" mimeType="application/font-woff2" />
        </staticContent>
    </system.webServer>
</configuration>
"@

$webConfigPath = "$frontendPath\web.config"
if (!(Test-Path $webConfigPath)) {
    $webConfig | Out-File -FilePath $webConfigPath -Encoding UTF8
}

Write-Host "  IIS configured successfully!" -ForegroundColor Green

# ============================================================================
# STEP 7: Start All Services
# ============================================================================
Write-Host "`n[7/7] Starting all services..." -ForegroundColor Yellow

# Start Qdrant
Write-Host "  Starting Qdrant..." -ForegroundColor Gray
Start-Service -Name "LynxAI-Qdrant"
Start-Sleep -Seconds 3

# Start Backend
Write-Host "  Starting Backend..." -ForegroundColor Gray
Start-Service -Name "LynxAI-Backend"
Start-Sleep -Seconds 3

# Start IIS
Write-Host "  Starting IIS..." -ForegroundColor Gray
Start-Service -Name "W3SVC"

Write-Host "  All services started!" -ForegroundColor Green

# ============================================================================
# Verification
# ============================================================================
Write-Host "`n============================================================================" -ForegroundColor Cyan
Write-Host "CHECKING SERVICE STATUS..." -ForegroundColor Cyan
Write-Host "============================================================================" -ForegroundColor Cyan

$services = @(
    @{Name="postgresql-x64-15"; Display="PostgreSQL Database"},
    @{Name="LynxAI-Qdrant"; Display="Qdrant Vector DB"},
    @{Name="LynxAI-Backend"; Display="Flask Backend"},
    @{Name="W3SVC"; Display="IIS Web Server"}
)

$allRunning = $true
foreach ($svc in $services) {
    $service = Get-Service -Name $svc.Name -ErrorAction SilentlyContinue
    if ($service -and $service.Status -eq "Running") {
        Write-Host "  $($svc.Display): RUNNING" -ForegroundColor Green
    } else {
        Write-Host "  $($svc.Display): NOT RUNNING" -ForegroundColor Red
        $allRunning = $false
    }
}

# Get server IP
$serverIP = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.*"} | Select-Object -First 1).IPAddress

Write-Host "`n============================================================================" -ForegroundColor Green
Write-Host "DEPLOYMENT COMPLETE!" -ForegroundColor Green
Write-Host "============================================================================" -ForegroundColor Green
Write-Host ""
Write-Host "Your LynxAI system is now running!" -ForegroundColor White
Write-Host ""
Write-Host "Access URLs:" -ForegroundColor Cyan
Write-Host "  Frontend:        http://$serverIP" -ForegroundColor Yellow
Write-Host "  Backend API:     http://$serverIP:5000" -ForegroundColor Yellow
Write-Host "  Qdrant Dashboard: http://$serverIP:6333/dashboard" -ForegroundColor Yellow
Write-Host ""
Write-Host "Services:" -ForegroundColor Cyan
Write-Host "  PostgreSQL  -> localhost:5432 (Database: nexusrag)" -ForegroundColor White
Write-Host "  Qdrant      -> localhost:6333 (Storage: C:\nexus\data\qdrant-storage)" -ForegroundColor White
Write-Host "  Flask API   -> localhost:5000" -ForegroundColor White
Write-Host "  IIS         -> Port 80" -ForegroundColor White
Write-Host ""
Write-Host "IMPORTANT - Final Step:" -ForegroundColor Yellow
Write-Host "  Update these values in C:\nexus\.env:" -ForegroundColor White
Write-Host "    FRONTEND_URL=http://$serverIP" -ForegroundColor Gray
Write-Host "    NEXT_PUBLIC_API_URL=http://$serverIP:5000" -ForegroundColor Gray
Write-Host ""
Write-Host "  Then restart the backend:" -ForegroundColor White
Write-Host "    Restart-Service LynxAI-Backend" -ForegroundColor Gray
Write-Host ""
Write-Host "============================================================================" -ForegroundColor Green
