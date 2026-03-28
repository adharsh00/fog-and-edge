# =============================================================================
# Smart Irrigation Management – AWS Deployment Script
# =============================================================================
# Prerequisites:
#   1. AWS CLI installed   (winget install Amazon.AWSCLI)
#   2. AWS SAM CLI installed (winget install Amazon.SAM-CLI)
#   3. Python 3.11+ installed
#
# Run from the project root folder:
#   cd f:\adharsh_fog
#   .\deploy.ps1
# =============================================================================

$ErrorActionPreference = "Stop"

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
$AWS_REGION     = "eu-west-1"
$AWS_ACCOUNT_ID = "843302972668"
$STACK_NAME     = "smart-irrigation-stack"
$SAM_BUCKET     = "sam-deploy-irrigation-$AWS_ACCOUNT_ID"

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Smart Irrigation Management - AWS Deployment"             -ForegroundColor Cyan
Write-Host "  Region  : $AWS_REGION"                                    -ForegroundColor Cyan
Write-Host "  Account : $AWS_ACCOUNT_ID"                                -ForegroundColor Cyan
Write-Host "  Stack   : $STACK_NAME"                                    -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# ---------------------------------------------------------------------------
# Step 1 – Configure AWS credentials
# ---------------------------------------------------------------------------
Write-Host "[1/6] Configuring AWS credentials..." -ForegroundColor Yellow
aws configure set aws_access_key_id     YOUR_AWS_ACCESS_KEY_ID
aws configure set aws_secret_access_key "YOUR_AWS_SECRET_ACCESS_KEY"
aws configure set region                $AWS_REGION
aws configure set output                json
Write-Host "      Credentials set." -ForegroundColor Green

# ---------------------------------------------------------------------------
# Step 2 – Create S3 bucket for SAM deployment artifacts (if not exists)
# ---------------------------------------------------------------------------
Write-Host "[2/6] Ensuring SAM deployment S3 bucket exists..." -ForegroundColor Yellow
$bucketExists = $false
try {
    $null = aws s3 ls "s3://$SAM_BUCKET" 2>&1
    if ($LASTEXITCODE -eq 0) { $bucketExists = $true }
} catch { $bucketExists = $false }

if (-not $bucketExists) {
    aws s3 mb "s3://$SAM_BUCKET" --region $AWS_REGION
    if ($LASTEXITCODE -ne 0) { throw "Failed to create S3 bucket: $SAM_BUCKET" }
    Write-Host "      Bucket created: $SAM_BUCKET" -ForegroundColor Green
} else {
    Write-Host "      Bucket already exists: $SAM_BUCKET" -ForegroundColor Green
}

# ---------------------------------------------------------------------------
# Step 3 – Package Lambda code (zip & upload to S3, resolve template refs)
# ---------------------------------------------------------------------------
Write-Host "[3/6] Packaging Lambda functions..." -ForegroundColor Yellow
aws cloudformation package `
  --template-file   template.yaml `
  --s3-bucket       $SAM_BUCKET `
  --output-template-file packaged.yaml `
  --region          $AWS_REGION

if ($LASTEXITCODE -ne 0) { throw "CloudFormation package failed." }
Write-Host "      Package complete." -ForegroundColor Green

# ---------------------------------------------------------------------------
# Step 4 – Deploy via CloudFormation (supports SAM Transform natively)
# ---------------------------------------------------------------------------
Write-Host "[4/6] Deploying stack to AWS CloudFormation..." -ForegroundColor Yellow
aws cloudformation deploy `
  --template-file packaged.yaml `
  --stack-name    $STACK_NAME `
  --capabilities  CAPABILITY_IAM CAPABILITY_AUTO_EXPAND `
  --region        $AWS_REGION `
  --no-fail-on-empty-changeset

if ($LASTEXITCODE -ne 0) { throw "CloudFormation deploy failed." }
Write-Host "      Stack deployed." -ForegroundColor Green

# ---------------------------------------------------------------------------
# Step 5 – Retrieve stack outputs
# ---------------------------------------------------------------------------
Write-Host "[5/6] Retrieving stack outputs..." -ForegroundColor Yellow

function Get-StackOutput([string]$Key) {
    $val = aws cloudformation describe-stacks `
        --stack-name $STACK_NAME `
        --region     $AWS_REGION `
        --query      "Stacks[0].Outputs[?OutputKey=='$Key'].OutputValue" `
        --output     text
    return $val.Trim()
}

$API_ENDPOINT     = Get-StackOutput "ApiEndpoint"
$DASHBOARD_BUCKET = Get-StackOutput "DashboardBucketName"
$DASHBOARD_URL    = Get-StackOutput "DashboardUrl"

Write-Host "      API Endpoint     : $API_ENDPOINT"    -ForegroundColor Cyan
Write-Host "      Dashboard Bucket : $DASHBOARD_BUCKET" -ForegroundColor Cyan
Write-Host "      Dashboard URL    : $DASHBOARD_URL"    -ForegroundColor Cyan

# ---------------------------------------------------------------------------
# Step 6 – Inject API endpoint into files and upload dashboard to S3
# ---------------------------------------------------------------------------
Write-Host "[6/6] Uploading dashboard and updating simulator config..." -ForegroundColor Yellow

# Patch dashboard HTML with real API endpoint
$dashboardHtml = Get-Content "dashboard\index.html" -Raw
$dashboardHtml = $dashboardHtml -replace "REPLACE_WITH_API_ENDPOINT", $API_ENDPOINT
$dashboardHtml | Set-Content "dashboard\index.html" -Encoding UTF8

# Patch fog node simulator with real API endpoint
$simPy = Get-Content "fog_node_simulator.py" -Raw
$simPy = $simPy -replace "REPLACE_WITH_API_ENDPOINT", $API_ENDPOINT
$simPy | Set-Content "fog_node_simulator.py" -Encoding UTF8

# Upload dashboard to S3
aws s3 cp "dashboard\index.html" "s3://$DASHBOARD_BUCKET/index.html" `
    --content-type "text/html; charset=utf-8" `
    --cache-control "no-cache"

if ($LASTEXITCODE -ne 0) { throw "S3 upload failed." }
Write-Host "      Dashboard uploaded." -ForegroundColor Green

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  DEPLOYMENT COMPLETE"                                        -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  API Endpoint   : $API_ENDPOINT"    -ForegroundColor White
Write-Host "  Dashboard URL  : $DASHBOARD_URL"    -ForegroundColor White
Write-Host ""
Write-Host "  To start the fog node simulator, run:"     -ForegroundColor Yellow
Write-Host "    pip install -r requirements.txt"          -ForegroundColor White
Write-Host "    python fog_node_simulator.py"             -ForegroundColor White
Write-Host ""
Write-Host "  To test the ingest endpoint manually:"     -ForegroundColor Yellow
Write-Host @"
    Invoke-RestMethod -Method POST ``
      -Uri "$API_ENDPOINT/sensor" ``
      -ContentType "application/json" ``
      -Body '{"sensor_type":"TEMPERATURE","value":28.5,"unit":"Celsius","timestamp":"$(Get-Date -Format 'yyyy-MM-ddTHH:mm:ssZ')","fog_node_id":"fog-node-1"}'
"@ -ForegroundColor White
Write-Host ""
