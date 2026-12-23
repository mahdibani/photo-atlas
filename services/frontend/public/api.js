// Login with Keycloak, and calls to the API with the token of the user.
import Keycloak from "./vendor/keycloak.js";

const keycloak = new Keycloak({ url: "/auth", realm: "photo-atlas", clientId: "photo-atlas-web" });
const HOME = `${location.origin}/`;

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

/** Return true if the user is already logged in. The token stays in memory only. */
export function start() {
  return keycloak.init({
    onLoad: "check-sso",
    silentCheckSsoRedirectUri: `${HOME}silent-login.html`,
    checkLoginIframe: false,
    pkceMethod: "S256",
  });
}

export const login = () => keycloak.login({ redirectUri: HOME });
export const register = () => keycloak.register({ redirectUri: HOME });
export const logout = () => keycloak.logout({ redirectUri: HOME });

async function call(path, options = {}) {
  try {
    await keycloak.updateToken(30); // a new token if this one expires in 30 seconds
  } catch {
    await login(); // the session is over
  }
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { ...options.headers, Authorization: `Bearer ${keycloak.token}` },
  });
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
  return response;
}

// The services answer {"detail": ...} and analytics answers {"error": {"message": ...}}.
async function errorMessage(response) {
  if (response.status === 413) return "The image is larger than 10 MB"; // from the service or the gateway
  const body = await response.json().catch(() => ({}));
  if (Array.isArray(body.detail)) {
    return body.detail.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join(", ");
  }
  return body.detail || body.error?.message || `The server answered ${response.status}`;
}

const json = async (path, options) => (await call(path, options)).json();
const send = (method, path, body) =>
  call(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const e = encodeURIComponent;
const page = (offset, limit) => `?offset=${offset}&limit=${limit}`;

export const api = {
  /** The profile of the user, or null if there is none yet. */
  async me() {
    try {
      return await json("/photographers/me");
    } catch (error) {
      if (error.status === 404) return null;
      throw error;
    }
  },
  createProfile: (profile) => send("POST", "/photographers", profile),
  photographers: (offset, limit) => json(`/photographers${page(offset, limit)}`),
  photos: (name, offset, limit) => json(`/gallery/${e(name)}${page(offset, limit)}`),
  attributes: (name, id) => json(`/photo/${e(name)}/${id}/attributes`),
  image: async (name, id) => (await call(`/photo/${e(name)}/${id}`)).blob(),
  describe: (name, id, description) => send("PUT", `/photo/${e(name)}/${id}/attributes`, description),
  remove: (name, id) => call(`/photo/${e(name)}/${id}`, { method: "DELETE" }),
  async upload(name, file) {
    const body = new FormData();
    body.append("file", file);
    return (await call(`/gallery/${e(name)}`, { method: "POST", body })).json();
  },
  places: (name, level) =>
    json(`/v1/${name ? `photographers/${e(name)}/` : ""}locations/statistics?limit=100&group_by=${level}`),
  similar: (name) => json(`/v1/photographers/${e(name)}/semantic-groups?limit=100`),
};
