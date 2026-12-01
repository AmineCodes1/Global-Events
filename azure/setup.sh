#!/usr/bin/env bash
set -euo pipefail

RESOURCE_GROUP="${AZURE_RESOURCE_GROUP:-rg-nifi-events}"
LOCATION="${AZURE_LOCATION:-}"
LAKE_ACCOUNT="${AZURE_STORAGE_ACCOUNT:-nifievents$RANDOM}"
FUNCTION_ACCOUNT="${AZURE_FUNCTION_STORAGE_ACCOUNT:-nififun$RANDOM}"
FUNCTION_APP="${AZURE_FUNCTION_APP:-nifi-alerts-$RANDOM}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -z "$LOCATION" ]]; then
  az account list-locations --query "[?metadata.regionType=='Physical'].name" --output table
  echo "Set AZURE_LOCATION to a region allowed by your subscription." >&2
  exit 2
fi
[[ "$LAKE_ACCOUNT" =~ ^[a-z0-9]{3,24}$ ]] || { echo "Invalid lake storage account name." >&2; exit 2; }
[[ "$FUNCTION_ACCOUNT" =~ ^[a-z0-9]{3,24}$ ]] || { echo "Invalid Function storage account name." >&2; exit 2; }
[[ "$FUNCTION_APP" =~ ^[a-z0-9-]{2,60}$ ]] || { echo "Invalid Function app name." >&2; exit 2; }
az account show --query id --output tsv >/dev/null

az group create --name "$RESOURCE_GROUP" --location "$LOCATION" --output none
if ! az storage account show --name "$LAKE_ACCOUNT" --resource-group "$RESOURCE_GROUP" --output none 2>/dev/null; then
  az storage account create --name "$LAKE_ACCOUNT" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" --sku Standard_LRS --kind StorageV2 --hns true --min-tls-version TLS1_2 --allow-blob-public-access false --output none
fi
for container in bronze silver gold; do
  az storage fs create --name "$container" --account-name "$LAKE_ACCOUNT" --auth-mode login --output none
done
az storage account management-policy create --account-name "$LAKE_ACCOUNT" --resource-group "$RESOURCE_GROUP" --policy "@$SCRIPT_DIR/lifecycle-policy.json" --output none

if ! az storage account show --name "$FUNCTION_ACCOUNT" --resource-group "$RESOURCE_GROUP" --output none 2>/dev/null; then
  az storage account create --name "$FUNCTION_ACCOUNT" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" --sku Standard_LRS --output none
fi
if ! az functionapp show --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --output none 2>/dev/null; then
  if ! az functionapp create --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --storage-account "$FUNCTION_ACCOUNT" --consumption-plan-location "$LOCATION" --runtime python --runtime-version 3.11 --functions-version 4 --os-type Linux --output none; then
    echo "Consumption plan creation failed; retrying with Flex Consumption." >&2
    if ! az functionapp create --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --storage-account "$FUNCTION_ACCOUNT" --flexconsumption-location "$LOCATION" --runtime python --runtime-version 3.11 --functions-version 4 --output none; then
      echo "Could not create Consumption or Flex Consumption. Use Azure Functions Core Tools locally (see README.md)." >&2
      exit 1
    fi
  fi
fi
az functionapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --settings FUNCTIONS_WORKER_RUNTIME=python FUNCTIONS_EXTENSION_VERSION='~4' SCM_DO_BUILD_DURING_DEPLOYMENT=true ENABLE_ORYX_BUILD=true --output none

STAGE_DIR="$(mktemp -d)"
ZIP_PATH="${STAGE_DIR}.zip"
cleanup() {
  rm -rf "$STAGE_DIR"
  rm -f "$ZIP_PATH"
}
trap cleanup EXIT
cp "$SCRIPT_DIR/function_app/function_app.py" "$STAGE_DIR/"
cp "$SCRIPT_DIR/function_app/host.json" "$STAGE_DIR/"
cp "$SCRIPT_DIR/function_app/requirements.txt" "$STAGE_DIR/"
python3 -c 'import pathlib,sys,zipfile; root=pathlib.Path(sys.argv[1]); archive=zipfile.ZipFile(sys.argv[2],"w",zipfile.ZIP_DEFLATED); [archive.write(path, path.name) for path in root.iterdir()]; archive.close()' "$STAGE_DIR" "$ZIP_PATH"
az functionapp deployment source config-zip --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --src "$ZIP_PATH" --build-remote true --output none

echo "Lake account: $LAKE_ACCOUNT"
echo "Function app: $FUNCTION_APP"
echo "Alert endpoint: https://$FUNCTION_APP.azurewebsites.net/api/alert"
echo "Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the Function app settings before sending alerts."
