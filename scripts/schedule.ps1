param([switch]$UploadPrivate, [switch]$SyncQueue)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root '.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Run setup.ps1 first' }
$runner = Join-Path $root 'scripts\run-daily.ps1'
$arg = '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "' + $runner + '"'
if ($UploadPrivate) { $arg += ' -UploadPrivate' }
if ($SyncQueue) { $arg += ' -SyncQueue' }
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $root
# Daily retry windows, local Windows timezone must be India.
$triggers = @(
  (New-ScheduledTaskTrigger -Daily -At 12:30pm),
  (New-ScheduledTaskTrigger -Daily -At 2:30pm),
  (New-ScheduledTaskTrigger -Daily -At 6:30pm)
)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6)
Register-ScheduledTask -TaskName 'TorqueLabDaily' -Action $action -Trigger $triggers -Settings $settings -Description 'Render daily TorqueLab batch; private-only uploads when explicitly enabled' -Force
