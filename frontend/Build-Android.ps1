param([switch]$SignOnly)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$project = Split-Path $PSScriptRoot
$local = Join-Path $project '.tmp\android-build'
if (!$env:JAVA_HOME -and (Test-Path "$local\jdk")) {
    $env:JAVA_HOME=(Get-ChildItem "$local\jdk" -Directory | Select-Object -First 1).FullName
}
if (!$env:ANDROID_HOME) {
    $env:ANDROID_HOME=if(Test-Path "$local\sdk"){"$local\sdk"}else{"$env:LOCALAPPDATA\Android\Sdk"}
}
$tools=Join-Path $env:ANDROID_HOME 'build-tools\35.0.0'
$env:Path="$env:JAVA_HOME\bin;$env:Path"
if (!$SignOnly) {
    npm.cmd run build
    if ($LASTEXITCODE) {throw 'Vite failed'}
    & .\node_modules\.bin\cap.cmd sync android
    if ($LASTEXITCODE) {throw 'Sync failed'}
    Push-Location android
    try {
        if(Test-Path "$local\gradle\gradle-8.11.1\bin\gradle.bat"){
            $env:GRADLE_USER_HOME="$local\cache"
            & "$local\gradle\gradle-8.11.1\bin\gradle.bat" --max-workers=3 :app:assembleRelease
        } else {& .\gradlew.bat --max-workers=3 :app:assembleRelease}
        if ($LASTEXITCODE) {throw 'Gradle failed'}
    } finally {Pop-Location}
}
$unsigned='android\app\build\outputs\apk\release\app-release-unsigned.apk'
if (!(Test-Path $unsigned)) {throw 'Missing release APK'}
$parent=Split-Path $project
$private=Join-Path $parent '.empathia-signing'
$store=Join-Path $private 'release.p12'
$pass=Join-Path $private 'release.pass'
if (!(Test-Path $private)) {
    New-Item -ItemType Directory -Path $private | Out-Null
    $bytes=New-Object byte[] 32
    $rng=[Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    [IO.File]::WriteAllText($pass,[Convert]::ToBase64String($bytes))
    & keytool.exe -genkeypair -storetype PKCS12 -keystore $store -storepass:file $pass -alias empathia -keyalg RSA -keysize 3072 -validity 10000 -dname 'CN=Empathia Android'
    if($LASTEXITCODE){throw 'Signing key generation failed'}
}
if (!(Test-Path $store) -or !(Test-Path $pass)) {throw 'Restore original signing material before updating'}
$gradle=Get-Content (Join-Path $PSScriptRoot 'android\app\build.gradle') -Raw
$version=[regex]::Match($gradle,'versionName\s+"([^"]+)"')
if(!$version.Success){throw 'Missing versionName in android/app/build.gradle'}
$out=Join-Path $parent ('Empathia-'+$version.Groups[1].Value+'.apk')
& "$tools\apksigner.bat" sign --ks $store --ks-pass "file:$pass" --out $out $unsigned
if($LASTEXITCODE){throw 'Signing failed'}
& "$tools\apksigner.bat" verify --verbose $out
if($LASTEXITCODE){throw 'Verification failed'}
Get-FileHash $out
