# Registers the background jobs for VC Tracker from config.json:
#   "VC Tracker - <class>"  one weekly auto-join task per class in config.json -> classes
#   "VC Tracker - sync"     sync VC + course groups every 30 minutes, 07:00-24:00
# and a desktop shortcut. The app re-runs this after you edit classes. Remove all: .\install_tasks.ps1 -Remove
# Packaged app: -Exe <Hamkelasi.exe> -DataDir <data folder>; tasks run the exe and are named "Hamkelasi - *".
param([switch]$Remove, [switch]$NoShortcut, [string]$Exe = '', [string]$DataDir = '')

$here   = if ($DataDir) { $DataDir } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$prefix = if ($Exe) { 'Hamkelasi - ' } else { 'VC Tracker - ' }
$cfg    = Get-Content (Join-Path $here 'config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($Exe) { $python = $Exe } else { $python = (Get-Command pythonw.exe).Source }
$script = Join-Path $here 'vc_join.py'
function JoinArgs($k) { if ($Exe) { "--join $k" } else { "`"$script`" $k" } }
$syncArgs = if ($Exe) { '--sync' } else { "`"$(Join-Path $here 'sync.py')`"" }

# remove ours (and the old "KNTU VC - *" names from earlier versions)
Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -like "$prefix*" -or (-not $Exe -and $_.TaskName -like 'KNTU VC - *') } |
    Unregister-ScheduledTask -Confirm:$false
if ($Remove) { Write-Output "Removed all $prefix tasks."; return }

$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive
if ($cfg.classes) {
    foreach ($p in $cfg.classes.PSObject.Properties) {
        $key = $p.Name; $c = $p.Value
        if (-not $c.days -or -not $c.start) { continue }
        # fire 5 minutes early; the script itself waits until join_early_min before the start
        $at = ([datetime]::ParseExact($c.start, 'HH:mm', $null)).AddMinutes(-5)
        $trigger  = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $c.days -At $at
        $action   = New-ScheduledTaskAction -Execute $python -Argument (JoinArgs $key) -WorkingDirectory $here
        $settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries `
                      -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 3) -MultipleInstances IgnoreNew
        Register-ScheduledTask -TaskName "$prefix$key" -Trigger $trigger -Action $action -Settings $settings `
            -Principal $principal -Description "Auto-join $($c.name)" | Out-Null
        Write-Output ("{0,-15} {1,-28} {2}" -f $key, ($c.days -join ','), $at.ToString('HH:mm'))
    }
}

$trigger  = New-ScheduledTaskTrigger -Daily -At 07:00
$trigger.Repetition = (New-ScheduledTaskTrigger -Once -At 07:00 -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Hours 17)).Repetition
$action   = New-ScheduledTaskAction -Execute $python -Argument $syncArgs -WorkingDirectory $here
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
              -ExecutionTimeLimit (New-TimeSpan -Minutes 20) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "${prefix}sync" -Trigger $trigger -Action $action -Settings $settings `
    -Principal $principal -Description 'Sync VC assignments and course groups' | Out-Null
Write-Output 'sync            every 30 min, 07:00-24:00'

if (-not $NoShortcut) {
    $desk = [Environment]::GetFolderPath('Desktop')
    Remove-Item (Join-Path $desk 'KNTU Tracker.lnk') -ErrorAction SilentlyContinue
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desk 'VC Tracker.lnk'))
    $lnk.TargetPath = $python; $lnk.Arguments = "`"$(Join-Path $here 'app.py')`""; $lnk.WorkingDirectory = $here
    $lnk.IconLocation = "$env:SystemRoot\System32\imageres.dll,109"; $lnk.Save()
    Write-Output 'Desktop shortcut: VC Tracker'
}
