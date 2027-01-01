param([switch]$PrebuiltRenderer)
$here = $PSScriptRoot
$fw = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
if (!$PrebuiltRenderer) {
    $ErrorActionPreference = 'Stop'
    & clang -O3 -fno-math-errno -ffreestanding -fno-stack-protector -c "$here\model.c" -o "$here\model.obj"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    & lld-link /dll /noentry /nodefaultlib "/out:$here\model.dll" "$here\model.obj"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
if (!(Test-Path "$here\model.dll")) { throw "Missing model.dll" }
$res = Get-ChildItem "$here\models\*.rig" | ForEach-Object { "/resource:$($_.FullName),$($_.Name)" }
$res += "/resource:$here\characters.txt,characters.txt"
$res += "/resource:$here\quotes.txt,quotes.txt"
$res += "/resource:$here\sprites\LICENSE,sprites.LICENSE"
& "$fw\csc.exe" /nologo /target:winexe /platform:x64 /optimize+ "/out:$here\RetardioPet.exe" "/lib:$fw\WPF" /r:PresentationCore.dll /r:PresentationFramework.dll /r:WindowsBase.dll /r:System.Xaml.dll /r:System.Web.Extensions.dll /r:System.Numerics.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll $res "$here\Market.cs" "$here\Playback.cs" "$here\Preferences.cs" "$here\RetardioPet.cs"
exit $LASTEXITCODE
