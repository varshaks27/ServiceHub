export function startWithPublicRoute({
  renderRoute,
  authenticate,
  onAuthenticated,
  onAuthenticationError,
}) {
  renderRoute();
  return Promise.resolve()
    .then(authenticate)
    .then(onAuthenticated)
    .catch(onAuthenticationError);
}
