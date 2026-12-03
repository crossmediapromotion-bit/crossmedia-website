const KEY = "cm_post_login_next";

// Remembers where to land after sign-in (survives Google sign-in and signup redirects).
export const rememberNext = (path) => {
  if (typeof path === "string" && path.startsWith("/") && !path.startsWith("//")) localStorage.setItem(KEY, path);
};

export const takeNext = (role) => {
  const p = localStorage.getItem(KEY);
  localStorage.removeItem(KEY);
  return p && role && p.startsWith(`/${role}`) ? p : null;
};
