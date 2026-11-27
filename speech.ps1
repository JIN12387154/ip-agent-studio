param([Parameter(Mandatory=$true)][string]$Folder)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$payload = Get-Content -LiteralPath (Join-Path $Folder 'speech.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$items = @($payload)
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice = $speaker.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'zh-CN' } | Select-Object -First 1
    if (-not $voice) { throw 'Mandarin speech voice is unavailable' }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(22050, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
    for ($i=0; $i -lt $items.Count; $i++) {
        $path = Join-Path $Folder ("voice-{0:D4}.wav" -f $i)
        $speaker.SetOutputToWaveFile($path,$format)
        $speaker.Speak([string]$items[$i])
        $speaker.SetOutputToNull()
    }
} finally { $speaker.Dispose() }
