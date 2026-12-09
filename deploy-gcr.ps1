# ==============================================================================
# Airborne Aviation Academy - AI Chatbot & RAG Engine GCR Deployment
# Project: airborne-aviation-505100 | Region: asia-south1
# ==============================================================================

$SERVICE_NAME = "airborne-chatbot"
$PROJECT_ID = "airborne-aviation-505100"
$REGION = "asia-south1"
$IMAGE_TAG = "asia-south1-docker.pkg.dev/$PROJECT_ID/airborne-images/$SERVICE_NAME`:latest"
$SERVICE_ACCOUNT = "airborne-run-sa@$PROJECT_ID.iam.gserviceaccount.com"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Building & Pushing $SERVICE_NAME to Google Container Registry ($IMAGE_TAG)..." -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Build and push image to Google Artifact Registry / GCR via Cloud Build
gcloud builds submit `
    --tag $IMAGE_TAG `
    --project $PROJECT_ID `
    --timeout 900s

if ($LASTEXITCODE -ne 0) {
    Write-Host "`n Cloud Build failed. Exiting." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "`n Successfully pushed $IMAGE_TAG to GCR/Artifact Registry!" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Deploying $SERVICE_NAME to Google Cloud Run ($REGION)..." -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 2. Deploy to Cloud Run using the pushed image
gcloud run deploy $SERVICE_NAME `
    --image $IMAGE_TAG `
    --project $PROJECT_ID `
    --region $REGION `
    --platform managed `
    --allow-unauthenticated `
    --service-account $SERVICE_ACCOUNT `
    --set-secrets "GEMINI_API_KEY=GEMINI_API_KEY:latest" `
    --set-env-vars "GEMINI_MODEL=gemini-3.1-flash-lite" `
    --min-instances 0 `
    --max-instances 5 `
    --memory 1Gi `
    --cpu 1 `
    --timeout 300

if ($LASTEXITCODE -eq 0) {
    Write-Host "`n Migrating 100% traffic to latest revision..." -ForegroundColor Cyan
    gcloud run services update-traffic $SERVICE_NAME `
        --to-latest `
        --platform managed `
        --region $REGION `
        --project $PROJECT_ID

    $SERVICE_URL = (gcloud run services describe $SERVICE_NAME --platform managed --region $REGION --project $PROJECT_ID --format 'value(status.url)')
    $LATEST_REV = (gcloud run services describe $SERVICE_NAME --platform managed --region $REGION --project $PROJECT_ID --format 'value(status.latestReadyRevisionName)')

    Write-Host "`n Cloud Run deployment completed successfully!" -ForegroundColor Green
    Write-Host "Live Service URL: $SERVICE_URL" -ForegroundColor Yellow
    Write-Host "Active Revision:  $LATEST_REV" -ForegroundColor Green
} else {
    Write-Host "`n Cloud Run deploy failed." -ForegroundColor Red
    exit $LASTEXITCODE
}
