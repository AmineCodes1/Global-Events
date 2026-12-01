param(
  [string]$SubscriptionId,
  [string]$Location = $env:AZURE_LOCATION,
  [string]$ResourceGroup = $(if ($env:AZURE_RESOURCE_GROUP) { $env:AZURE_RESOURCE_GROUP } else { "rg-nifi-events" }),
  [string]$LakeAccount = $env:AZURE_STORAGE_ACCOUNT,
  [string]$FunctionAccount = $env:AZURE_FUNCTION_STORAGE_ACCOUNT,
  [string]$FunctionApp = $env:AZURE_FUNCTION_APP
)
$ErrorActionPreference = "Stop"

function Invoke-Az {
  param([Parameter(ValueFromRemainingArguments = $true)][string[]]$AzArgs)
  & az @AzArgs
  if ($LASTEXITCODE -ne 0) {
    throw "Azure CLI command failed: az $($AzArgs -join ' ')"
  }
}

if ($SubscriptionId) { Invoke-Az account set --subscription $SubscriptionId }
Invoke-Az account show --query id --output tsv | Out-Null
if (-not $Location) {
  az account list-locations --query "[?metadata.regionType=='Physical'].name" --output table
  throw "Set AZURE_LOCATION to a region allowed by your subscription."
}
if (-not $LakeAccount) { $LakeAccount = "nifievents$(Get-Random -Minimum 10000 -Maximum 99999)" }
if (-not $FunctionAccount) { $FunctionAccount = "nififun$(Get-Random -Minimum 10000 -Maximum 99999)" }
if (-not $FunctionApp) { $FunctionApp = "nifi-alerts-$([guid]::NewGuid().ToString('N').Substring(0,8))" }
if ($LakeAccount -notmatch '^[a-z0-9]{3,24}$') { throw "Lake account name must be 3-24 lowercase letters or digits." }
if ($FunctionAccount -notmatch '^[a-z0-9]{3,24}$') { throw "Function storage name must be 3-24 lowercase letters or digits." }
if ($FunctionApp -notmatch '^[a-z0-9-]{2,60}$') { throw "Function app name must be 2-60 lowercase letters, digits, or hyphens." }

Invoke-Az group create --name $ResourceGroup --location $Location --output none
Invoke-Az storage account create --name $LakeAccount --resource-group $ResourceGroup --location $Location --sku Standard_LRS --kind StorageV2 --hns true --min-tls-version TLS1_2 --allow-blob-public-access false --output none
foreach ($container in @("bronze", "silver", "gold")) {
  Invoke-Az storage fs create --name $container --account-name $LakeAccount --auth-mode login --output none
}
Invoke-Az storage account management-policy create --account-name $LakeAccount --resource-group $ResourceGroup --policy "@$PSScriptRoot/lifecycle-policy.json" --output none

Invoke-Az storage account create --name $FunctionAccount --resource-group $ResourceGroup --location $Location --sku Standard_LRS --output none
$functionExists = $false
try {
  & az functionapp show --resource-group $ResourceGroup --name $FunctionApp --output none 2>$null
  $functionExists = $LASTEXITCODE -eq 0
}
catch {
  $functionExists = $false
}
if (-not $functionExists) {
  try {
    Invoke-Az functionapp create --resource-group $ResourceGroup --name $FunctionApp --storage-account $FunctionAccount --consumption-plan-location $Location --runtime python --runtime-version 3.11 --functions-version 4 --os-type Linux --output none
  }
  catch {
    Write-Warning "Consumption plan creation failed; retrying with Flex Consumption."
    try {
      Invoke-Az functionapp create --resource-group $ResourceGroup --name $FunctionApp --storage-account $FunctionAccount --flexconsumption-location $Location --runtime python --runtime-version 3.11 --functions-version 4 --output none
    }
    catch {
      throw "Could not create Consumption or Flex Consumption Function app. Use Azure Functions Core Tools locally as described in README.md."
    }
  }
}
Invoke-Az functionapp config appsettings set --resource-group $ResourceGroup --name $FunctionApp --settings FUNCTIONS_WORKER_RUNTIME=python FUNCTIONS_EXTENSION_VERSION=~4 SCM_DO_BUILD_DURING_DEPLOYMENT=true ENABLE_ORYX_BUILD=true --output none

$stage = Join-Path $env:TEMP "nifi-alert-function-$PID"
$zip = "$stage.zip"
try {
  New-Item -ItemType Directory -Path $stage -Force | Out-Null
  Copy-Item (Join-Path $PSScriptRoot "function_app\function_app.py") $stage
  Copy-Item (Join-Path $PSScriptRoot "function_app\host.json") $stage
  Copy-Item (Join-Path $PSScriptRoot "function_app\requirements.txt") $stage
  Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -Force
  Invoke-Az functionapp deployment source config-zip --resource-group $ResourceGroup --name $FunctionApp --src $zip --build-remote true --output none
}
finally {
  if (Test-Path $zip) { Remove-Item -Path $zip -Force }
  if (Test-Path $stage) { Remove-Item -Path $stage -Recurse -Force }
}

Write-Host "Lake account: $LakeAccount"
Write-Host "Function app: $FunctionApp"
Write-Host "Alert endpoint: https://$FunctionApp.azurewebsites.net/api/alert"
Write-Host "Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the Function app settings before sending alerts."
