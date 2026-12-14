# One-time setup on Windows. Run from this folder:  . .\setup.ps1
# (dot-source so the environment variables stay set in your terminal.)
# Needs the Google Cloud CLI and: gcloud auth application-default login

if (-not (Get-Command gcloud -ErrorAction SilentlyContinue)) {
    Write-Host "gcloud not found. Install it: https://cloud.google.com/sdk/docs/install  then open a new terminal."
    return
}

$PROJECT_ID = $env:GOOGLE_CLOUD_PROJECT
if (-not $PROJECT_ID) { $PROJECT_ID = (gcloud config get-value project 2>$null) }
if (-not $PROJECT_ID) {
    Write-Host "No project set. Run: gcloud config set project YOUR_PROJECT_ID  then . .\setup.ps1 again."
    return
}

Write-Host "Using project: $PROJECT_ID"
gcloud services enable aiplatform.googleapis.com --project $PROJECT_ID

# Gemini through Vertex AI, using your Application Default Credentials.
$env:GOOGLE_GENAI_USE_VERTEXAI = "TRUE"
$env:GOOGLE_CLOUD_PROJECT = $PROJECT_ID
if (-not $env:GOOGLE_CLOUD_LOCATION) { $env:GOOGLE_CLOUD_LOCATION = "global" }
if (-not $env:CREW_MODEL) { $env:CREW_MODEL = "gemini-3.5-flash-lite" }

# A virtual environment keeps the pinned ADK version separate.
if (-not (Test-Path .venv)) {
    python -m venv .venv
}
. .\.venv\Scripts\Activate.ps1
pip install -q -r requirements.txt

Write-Host ""
$adkVersion = (pip show google-adk | Select-String "^Version").ToString()
Write-Host "Ready. Python: $(python --version)  ADK: $adkVersion"

# Running locally, adk web on 127.0.0.1 needs no extra allowed origins.
function global:crew_web {
    if ($args.Count -eq 0) { adk web --port 8080 . } else { adk web --port 8080 @args }
}

$BILLING = (gcloud billing projects describe $PROJECT_ID --format="value(billingEnabled)" 2>$null)
if ($BILLING -ne "True") {
    Write-Host ""
    Write-Host "WARNING: billing is not enabled on $PROJECT_ID, so Gemini calls will fail."
    Write-Host "Link a billing account: gcloud billing projects link $PROJECT_ID --billing-account=ACCOUNT_ID"
}

Write-Host "Model: $env:CREW_MODEL  Location: $env:GOOGLE_CLOUD_LOCATION"
Write-Host "Next: python tests/smoke_test.py   then   crew_web  (open http://127.0.0.1:8080)"
