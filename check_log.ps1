# PowerShell script to monitor scraper log in real-time
Write-Host "Monitoring scraper.log (Press Ctrl+C to stop)..." -ForegroundColor Green
Write-Host ""

Get-Content scraper.log -Wait -Tail 10

