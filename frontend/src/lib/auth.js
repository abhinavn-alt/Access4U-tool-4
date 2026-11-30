const SESSION_KEY = "ra_session_token";
const SESSION_USER_KEY = "ra_session_user";

export const getSessionToken = () => localStorage.getItem(SESSION_KEY) || "";

export const getSessionUser = () => {
  try {
    const raw = localStorage.getItem(SESSION_USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
};

export const setSession = ({ accessToken, user }) => {
  localStorage.setItem(SESSION_KEY, accessToken);
  if (user) {
    localStorage.setItem(SESSION_USER_KEY, JSON.stringify(user));
  }
};

export const clearSession = () => {
  localStorage.removeItem(SESSION_KEY);
  localStorage.removeItem(SESSION_USER_KEY);
};
