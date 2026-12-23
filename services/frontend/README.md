# frontend

The web page: plain HTML, CSS and JavaScript modules, served by nginx. There is no framework and no build step.

| File | Role |
|---|---|
| `public/app.js` | The pages and the forms |
| `public/api.js` | Login with Keycloak, and calls to the API |
| `nginx.conf` | Web server and security headers |

## Design

- **Login.** The official library `keycloak-js` uses the authorization code flow with PKCE. The page never sees the password, and keeps the token in memory only.
- **Photos.** An `<img>` cannot send a token, so the page downloads each photo with `fetch`, then shows it.
- **Security.** Texts written by users are never read as HTML, and the Content-Security-Policy allows only the scripts of this site.
- **Permissions.** The page hides the buttons that a user cannot use, but the real check is in the services.

The page needs the gateway and Keycloak: start everything with Docker Compose from the root of the repository.
