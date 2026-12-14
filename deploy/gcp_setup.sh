#!/usr/bin/env bash
# BIST VaR raporunu Google Cloud'da her iş günü otomatik çalıştırır.
#   Cloud Run Job  -> main.py'yi container olarak çalıştırır
#   Cloud Scheduler -> Pzt-Cum 19:10 (İstanbul) tetikler
#   Secret Manager -> SMTP şifresi
#   Cloud Storage  -> Excel arşivi
#
# Ön koşul: gcloud kurulu, `gcloud auth login` yapılmış, faturalandırması açık bir proje var.
# Kullanım: PROJECT_ID=... MAIL_TO=a@x.com,b@x.com SMTP_USER=... ./deploy/gcp_setup.sh
set -euo pipefail

: "${PROJECT_ID:?PROJECT_ID gerekli}"
: "${MAIL_TO:?MAIL_TO gerekli}"
: "${SMTP_USER:?SMTP_USER gerekli}"
REGION="${REGION:-europe-west1}"
SMTP_HOST="${SMTP_HOST:-smtp.office365.com}"
SMTP_PORT="${SMTP_PORT:-587}"
JOB=bist-var
BUCKET="${BUCKET:-${PROJECT_ID}-bist-var}"
SA="bist-var-runner@${PROJECT_ID}.iam.gserviceaccount.com"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/bist-var/bist-var:latest"

gcloud config set project "$PROJECT_ID"

echo ">> API'ler açılıyor"
gcloud services enable run.googleapis.com cloudscheduler.googleapis.com \
  artifactregistry.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com \
  storage.googleapis.com

echo ">> Servis hesabı"
gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create bist-var-runner --display-name "BIST VaR runner"

echo ">> Arşiv bucket'ı"
gcloud storage buckets describe "gs://$BUCKET" >/dev/null 2>&1 || \
  gcloud storage buckets create "gs://$BUCKET" --location "$REGION" --uniform-bucket-level-access
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member "serviceAccount:$SA" --role roles/storage.objectCreator >/dev/null

echo ">> SMTP şifresi (Secret Manager)"
if ! gcloud secrets describe smtp-password >/dev/null 2>&1; then
  read -rsp "SMTP şifresi: " PW; echo
  printf '%s' "$PW" | gcloud secrets create smtp-password --data-file=-
fi
gcloud secrets add-iam-policy-binding smtp-password \
  --member "serviceAccount:$SA" --role roles/secretmanager.secretAccessor >/dev/null

echo ">> Container imajı"
gcloud artifacts repositories describe bist-var --location "$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create bist-var --repository-format docker --location "$REGION"
gcloud builds submit --tag "$IMAGE" .

echo ">> Cloud Run Job"
gcloud run jobs deploy "$JOB" --image "$IMAGE" --region "$REGION" \
  --service-account "$SA" --memory 2Gi --cpu 1 --task-timeout 30m --max-retries 1 \
  --set-env-vars "MAIL_TO=$MAIL_TO,SMTP_USER=$SMTP_USER,SMTP_HOST=$SMTP_HOST,SMTP_PORT=$SMTP_PORT,GCS_BUCKET=$BUCKET" \
  --set-secrets "SMTP_PASSWORD=smtp-password:latest"

echo ">> Zamanlama: Pzt-Cum 19:10 İstanbul"
gcloud run jobs add-iam-policy-binding "$JOB" --region "$REGION" \
  --member "serviceAccount:$SA" --role roles/run.invoker >/dev/null
URI="https://run.googleapis.com/v2/projects/${PROJECT_ID}/locations/${REGION}/jobs/${JOB}:run"
if gcloud scheduler jobs describe bist-var-daily --location "$REGION" >/dev/null 2>&1; then
  gcloud scheduler jobs update http bist-var-daily --location "$REGION" \
    --schedule "10 19 * * 1-5" --time-zone "Europe/Istanbul" --uri "$URI" --http-method POST \
    --oauth-service-account-email "$SA"
else
  gcloud scheduler jobs create http bist-var-daily --location "$REGION" \
    --schedule "10 19 * * 1-5" --time-zone "Europe/Istanbul" --uri "$URI" --http-method POST \
    --oauth-service-account-email "$SA"
fi

echo ">> Hazır. İlk çalıştırma için: gcloud run jobs execute $JOB --region $REGION"
