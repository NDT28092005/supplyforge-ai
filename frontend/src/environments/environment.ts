export const environment = {
  production: false,
  // Local development must use the local backend so the UI and API run the
  // same revision of the ingestion workflow.
  // Keep the browser API origin identical to GOOGLE_OAUTH_REDIRECT_URI in the
  // local environment. Google requires an exact redirect URI match.
  apiUrl: 'http://localhost:8080'
};
