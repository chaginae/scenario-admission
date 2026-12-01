$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

docker build -f "$root\scenario-admission\docker\toolchain.Dockerfile" -t scenario-admission-toolchain "$root\scenario-admission"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$id = docker create scenario-admission-toolchain
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$dest = Join-Path $root "scenario-admission-deploy\artifacts"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
docker cp "${id}:/artifacts/." $dest
docker rm $id | Out-Null

docker build -f "$root\scenario-admission-deploy\Dockerfile" -t scenario-admission "$root\scenario-admission-deploy"
exit $LASTEXITCODE
