$ErrorActionPreference = "Stop"
$python = Join-Path (Split-Path (Get-Command python).Source) "pythonw.exe"
$script = Join-Path $PSScriptRoot "helper.py"
$user = "$env:USERDOMAIN\$env:USERNAME"

$task = @{
    TaskName  = "Hololive transfer helper"
    Action    = New-ScheduledTaskAction -Execute $python -Argument "`"$script`""
    Trigger   = New-ScheduledTaskTrigger -AtLogOn -User $user
    Principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
    Settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 10 -RestartInterval (New-TimeSpan -Minutes 1)
}
Register-ScheduledTask @task -Force
Start-ScheduledTask $task.TaskName
