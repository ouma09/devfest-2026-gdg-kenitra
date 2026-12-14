#!/usr/bin/env bash
# One-time setup in Cloud Shell. Run from this folder:  source setup.sh
# ("source" so the environment variables stay set in your terminal.)

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
if [ -z "$PROJECT_ID" ]; then
  echo "No project set. Run: gcloud config set project YOUR_PROJECT_ID  then source setup.sh again."
  return 1 2>/dev/null || exit 1
fi

echo "Using project: $PROJECT_ID"
gcloud services enable aiplatform.googleapis.com --project "$PROJECT_ID"

# Gemini through Vertex AI, using Cloud Shell's own Google Cloud login.
export GOOGLE_GENAI_USE_VERTEXAI=TRUE
export GOOGLE_CLOUD_PROJECT="$PROJECT_ID"
export GOOGLE_CLOUD_LOCATION="${GOOGLE_CLOUD_LOCATION:-global}"
export CREW_MODEL="${CREW_MODEL:-gemini-3.5-flash-lite}"

# A virtual environment keeps the pinned ADK version separate.
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt

echo
echo "Ready. Python: $(python --version)  ADK: $(pip show google-adk | grep Version)"
# adk web only trusts 127.0.0.1; Cloud Shell's Web Preview uses another address.
crew_web() {
  if [ -n "$WEB_HOST" ]; then
    adk web --port 8080 --allow_origins "https://8080-$WEB_HOST" "${@:-.}"
  else
    adk web --port 8080 --allow_origins "regex:https://.*\.cloudshell\.dev" "${@:-.}"
  fi
}

BILLING=$(gcloud billing projects describe "$PROJECT_ID" --format="value(billingEnabled)" 2>/dev/null)
if [ "$BILLING" != "True" ]; then
  echo
  echo "WARNING: billing is not enabled on $PROJECT_ID, so Gemini calls will fail."
  echo "Link a billing account: gcloud billing projects link $PROJECT_ID --billing-account=ACCOUNT_ID"
fi

echo "Model: $CREW_MODEL  Location: $GOOGLE_CLOUD_LOCATION"
echo "Next: python tests/smoke_test.py   then   crew_web"
