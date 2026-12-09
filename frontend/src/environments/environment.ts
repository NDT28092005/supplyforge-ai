export const environment = {
  production: false,
  // Use the same origin in every browser build. Docker Nginx proxies `/api`
  // to the stack's backend; `proxy.conf.json` provides the equivalent route
  // for `ng serve`. This prevents a deployed UI from calling a hard-coded
  // backend URL from a different environment.
  apiUrl: ''
};
